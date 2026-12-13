"""ERR-01 for every G1Error subclass, validation errors and framework errors (LLD 1.12, 3.4)."""

from uuid import UUID

import httpx
import pytest
from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict
from starlette.exceptions import HTTPException as StarletteHTTPException

from g1crm.api.error_handlers import (
    MESSAGES,
    VALIDATION_CODES,
    message_for,
    validation_code,
    validation_details,
)
from g1crm.shared import errors
from g1crm.shared.errors import ErrorDetail, G1Error
from tests.api.support import assert_err01, client_for, make_app

SECRET_TEXT = "jane.doe@example.com +91 98765 43210 SELECT * FROM users /srv/app/x.py"


def all_g1_errors() -> list[type[G1Error]]:
    found: list[type[G1Error]] = []
    pending: list[type[G1Error]] = [G1Error]
    while pending:
        cls = pending.pop()
        for sub in cls.__subclasses__():
            if sub.__module__ == errors.__name__ and sub not in found:
                found.append(sub)
                pending.append(sub)
    return sorted(found, key=lambda c: c.__name__)


G1_ERRORS = all_g1_errors()


def test_every_g1_error_code_has_a_fixed_message() -> None:
    assert len(G1_ERRORS) >= 36  # 1.12.1 (15) plus the R-12 codes (21)
    missing = [cls.__name__ for cls in G1_ERRORS if cls.code not in MESSAGES]
    assert missing == []
    assert message_for("internal_error") == MESSAGES["internal_error"]
    for code in ("not_found", "method_not_allowed", "payload_too_large", "unsupported_media_type"):
        assert code in MESSAGES


@pytest.mark.asyncio
@pytest.mark.parametrize("error_class", G1_ERRORS, ids=lambda c: c.__name__)
async def test_each_g1_error_maps_to_its_status_and_err01(error_class: type[G1Error]) -> None:
    def routes(app: FastAPI) -> None:
        @app.get("/_test/raise")
        async def raise_it() -> None:
            raise error_class(SECRET_TEXT)

    async with client_for(make_app(routes)) as client:
        response = await client.get("/_test/raise")

    error = assert_err01(response, error_class.http_status, error_class.code)
    assert error["message"] == MESSAGES[error_class.code]
    assert error["details"] == []
    assert SECRET_TEXT not in response.text
    assert "jane.doe" not in response.text


@pytest.mark.asyncio
async def test_g1_error_details_are_passed_on_as_field_code_message() -> None:
    def routes(app: FastAPI) -> None:
        @app.get("/_test/details")
        async def raise_it() -> None:
            raise errors.ValidationFailed(
                SECRET_TEXT,
                details=[
                    ErrorDetail("body.email", "email_or_phone_required", "Enter an email or phone.")
                ],
            )

    async with client_for(make_app(routes)) as client:
        response = await client.get("/_test/details")

    error = assert_err01(response, 422, "validation_failed")
    assert error["details"] == [
        {
            "field": "body.email",
            "code": "email_or_phone_required",
            "message": "Enter an email or phone.",
        }
    ]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    count: int


def validation_routes(app: FastAPI) -> None:
    @app.post("/_test/items")
    async def create(body: Body) -> dict[str, str]:
        return {"name": body.name}

    @app.get("/_test/items")
    async def listing(page: int = 1) -> dict[str, int]:
        return {"page": page}

    @app.get("/_test/items/{item_id}")
    async def one(item_id: UUID) -> dict[str, str]:
        return {"id": str(item_id)}


@pytest.mark.asyncio
async def test_validation_errors_use_field_paths_and_never_echo_values() -> None:
    async with client_for(make_app(validation_routes)) as client:
        response = await client.post(
            "/_test/items", json={"count": SECRET_TEXT, "owner": "x", "secret": SECRET_TEXT}
        )

    error = assert_err01(response, 422, "validation_failed")
    details = {d["field"]: d for d in error["details"]}
    assert details["body.name"]["code"] == "required"
    assert details["body.name"]["message"] == "This field is required."
    assert details["body.count"]["code"] == "invalid_type"
    assert details["body.owner"]["code"] == "unknown_field"
    assert all(d["code"] in VALIDATION_CODES for d in error["details"])
    assert SECRET_TEXT not in response.text
    assert "jane.doe" not in response.text


@pytest.mark.asyncio
async def test_query_validation_names_the_query_field() -> None:
    async with client_for(make_app(validation_routes)) as client:
        response = await client.get("/_test/items", params={"page": "jane@example.com"})

    error = assert_err01(response, 422, "validation_failed")
    assert [d["field"] for d in error["details"]] == ["query.page"]
    assert "jane@example.com" not in response.text


@pytest.mark.asyncio
async def test_malformed_json_is_a_validation_error() -> None:
    async with client_for(make_app(validation_routes)) as client:
        response = await client.post(
            "/_test/items",
            content=b'{"name": "jane@example.com",',
            headers={"content-type": "application/json"},
        )

    error = assert_err01(response, 422, "validation_failed")
    assert [d["code"] for d in error["details"]] == ["invalid_json"]
    assert "jane@example.com" not in response.text


@pytest.mark.asyncio
async def test_a_malformed_path_id_is_not_found_like_a_hidden_one() -> None:
    async with client_for(make_app(validation_routes)) as client:
        malformed = await client.get("/_test/items/not-a-uuid")

    error = assert_err01(malformed, 404, "not_found")
    assert error["details"] == []
    assert "not-a-uuid" not in malformed.text


def test_validation_details_drop_input_and_validator_text() -> None:
    details = validation_details(
        [
            {
                "type": "string_too_long",
                "loc": ("body", "name"),
                "msg": SECRET_TEXT,
                "input": SECRET_TEXT,
            }
        ]
    )
    assert details == [
        {"field": "body.name", "code": "too_long", "message": "This value is too long."}
    ]


@pytest.mark.asyncio
async def test_unknown_route_is_err01_404() -> None:
    async with client_for(make_app()) as client:
        response = await client.get("/api/v1/does-not-exist?q=jane@example.com")

    error = assert_err01(response, 404, "not_found")
    assert error["message"] == MESSAGES["not_found"]
    assert "jane@example.com" not in response.text


@pytest.mark.asyncio
async def test_wrong_method_is_err01_405_with_allow() -> None:
    async with client_for(make_app()) as client:
        response = await client.post("/health")

    assert_err01(response, 405, "method_not_allowed")
    assert "GET" in response.headers["allow"]


@pytest.mark.asyncio
async def test_trailing_slash_is_not_redirected() -> None:
    async with client_for(make_app()) as client:
        response = await client.get("/health/", follow_redirects=False)

    assert_err01(response, 404, "not_found")


@pytest.mark.asyncio
async def test_unexpected_exception_is_a_generic_500_without_exception_text() -> None:
    def routes(app: FastAPI) -> None:
        @app.get("/_test/crash")
        async def crash() -> None:
            raise RuntimeError(SECRET_TEXT)

    async with client_for(make_app(routes)) as client:
        response = await client.get("/_test/crash")

    error = assert_err01(response, 500, "internal_error")
    assert response.json() == {
        "error": {
            "code": "internal_error",
            "message": MESSAGES["internal_error"],
            "details": [],
            "reference_id": response.headers["x-request-id"],
        }
    }
    assert UUID(str(error["reference_id"]))
    for leak in (SECRET_TEXT, "jane.doe", "RuntimeError", "Traceback", "SELECT", ".py"):
        assert leak not in response.text


@pytest.mark.asyncio
async def test_debug_mode_still_returns_the_generic_500() -> None:
    def routes(app: FastAPI) -> None:
        @app.get("/_test/crash")
        async def crash() -> None:
            raise ValueError(SECRET_TEXT)

    async with client_for(make_app(routes, debug=True)) as client:
        response: httpx.Response = await client.get("/_test/crash")

    assert_err01(response, 500, "internal_error")
    assert SECRET_TEXT not in response.text
    assert "Traceback" not in response.text


@pytest.mark.parametrize(
    ("validator_type", "code"),
    [
        ("missing", "required"),
        ("extra_forbidden", "unknown_field"),
        ("string_too_short", "too_short"),
        ("too_long", "too_long"),
        ("greater_than_equal", "out_of_range"),
        ("enum", "invalid_choice"),
        ("literal_error", "invalid_choice"),
        ("json_invalid", "invalid_json"),
        ("string_pattern_mismatch", "invalid_format"),
        ("uuid_parsing", "invalid_format"),
        ("datetime_from_date_parsing", "invalid_format"),
        ("int_parsing", "invalid_type"),
        ("bool_type", "invalid_type"),
        ("value_error", "invalid_value"),
        ("assertion_error", "invalid_value"),
        ("some_future_identifier", "invalid_value"),
    ],
)
def test_validator_identifiers_map_to_stable_application_codes(
    validator_type: str, code: str
) -> None:
    assert validation_code(validator_type) == code
    assert code in VALIDATION_CODES


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("raised", "code"),
    [
        (400, "bad_request"),
        (401, "authentication_required"),
        (403, "permission_denied"),
        (404, "not_found"),
        (405, "method_not_allowed"),
        (406, "bad_request"),
        (409, "conflict"),
        (413, "payload_too_large"),
        (415, "unsupported_media_type"),
        (422, "validation_failed"),
        (429, "rate_limited"),
    ],
)
async def test_framework_errors_keep_their_status(raised: int, code: str) -> None:
    def routes(app: FastAPI) -> None:
        @app.get("/_test/http")
        async def raise_it() -> None:
            raise StarletteHTTPException(raised, detail=SECRET_TEXT)

    async with client_for(make_app(routes)) as client:
        response = await client.get("/_test/http")

    error = assert_err01(response, raised, code)
    assert error["message"] == MESSAGES[code]
    assert SECRET_TEXT not in response.text


@pytest.mark.asyncio
async def test_a_framework_server_error_is_the_generic_500() -> None:
    def routes(app: FastAPI) -> None:
        @app.get("/_test/http")
        async def raise_it() -> None:
            raise StarletteHTTPException(502, detail=SECRET_TEXT)

    async with client_for(make_app(routes)) as client:
        response = await client.get("/_test/http")

    assert_err01(response, 500, "internal_error")
    assert SECRET_TEXT not in response.text
