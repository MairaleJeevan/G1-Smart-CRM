"""Check a running local API with the five demo accounts (``seed_demo.py``).

    .venv\\Scripts\\python.exe scripts\\verify_local_api.py

Asks for the shared demo password at a hidden prompt. For each account: sign-in, the role, a
refused and an accepted session refresh, role permissions, sign-out, and that the signed-out
token is refused. It reads CRM data and changes none; signing in and out adds the usual session
and security-event rows. It stops at the first failed sign-in, so it cannot lock an account.
"""

import argparse
import getpass
import sys
from collections.abc import Callable
from typing import Final
from urllib.parse import urlsplit

import httpx

ACCOUNTS: Final = (
    ("admin@lotuspeak.example", "org_admin"),
    ("manager@lotuspeak.example", "sales_manager"),
    ("eshan@lotuspeak.example", "sales_executive"),
    ("priya@lotuspeak.example", "sales_executive"),
    ("viewer@lotuspeak.example", "viewer"),
)
# Read-only routes that some roles may not use (LLD 3.5.4) -> the roles that may.
ROLE_ROUTES: Final = {
    "/api/v1/reports/sales-performance": {"org_admin", "sales_manager"},
    "/api/v1/users/assignable": {"org_admin", "sales_manager", "sales_executive"},
}
PROTECTED_ROUTES: Final = ("/api/v1/users/me", "/api/v1/dashboard", "/api/v1/leads")
REFRESH_COOKIE: Final = "__Secure-g1_refresh"
CSRF_COOKIE: Final = "__Host-g1_csrf"

Report = Callable[[str, bool], bool]


def cookies(response: httpx.Response) -> dict[str, str]:
    """Set-Cookie values. The cookies are ``Secure``, so httpx itself would not send them
    over local HTTP; browsers do treat 127.0.0.1 as trustworthy."""
    pairs = (h.split(";", 1)[0] for h in response.headers.get_list("set-cookie"))
    return dict(pair.split("=", 1) for pair in pairs)


def cookie_header(jar: dict[str, str]) -> str:
    return "; ".join(f"{name}={value}" for name, value in jar.items())


def check_public(client: httpx.Client, report: Report) -> None:
    report("GET /health is 200", client.get("/health").status_code == 200)
    report("GET /health/db is 200", client.get("/health/db").status_code == 200)
    report("demo mode is off", client.get("/demo/api/v1/dashboard").status_code == 404)
    for path in PROTECTED_ROUTES:
        report(f"GET {path} without sign-in is 401", client.get(path).status_code == 401)


def check_account(
    client: httpx.Client, report: Report, email: str, role: str, password: str
) -> bool:
    """False when the sign-in failed."""
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    client.cookies.clear()
    if not report(f"{email}: sign-in (HTTP {login.status_code})", login.status_code == 200):
        return False
    jar = cookies(login)
    bearer = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    me = client.get("/api/v1/users/me", headers=bearer)
    report(f"{email}: role is {role}", me.is_success and me.json()["data"]["role"] == role)

    no_csrf = client.post("/api/v1/auth/refresh", headers={"Cookie": cookie_header(jar)})
    report(f"{email}: refresh without the CSRF header is 403", no_csrf.status_code == 403)
    renewed = client.post(
        "/api/v1/auth/refresh",
        headers={"Cookie": cookie_header(jar), "X-CSRF-Token": jar.get(CSRF_COOKIE, "")},
    )
    client.cookies.clear()
    if report(f"{email}: session refresh", renewed.status_code == 200):
        jar = cookies(renewed)
        bearer = {"Authorization": f"Bearer {renewed.json()['data']['access_token']}"}

    for path, allowed in ROLE_ROUTES.items():
        expected = 200 if role in allowed else 403
        status = client.get(path, headers=bearer).status_code
        report(f"{email}: GET {path} is {expected}", status == expected)

    csrf = jar.get(CSRF_COOKIE, "")
    logout = client.post(
        "/api/v1/auth/logout",
        headers={**bearer, "Cookie": f"{CSRF_COOKIE}={csrf}", "X-CSRF-Token": csrf},
    )
    client.cookies.clear()
    report(f"{email}: sign-out", logout.status_code == 204)
    after = client.get("/api/v1/users/me", headers=bearer)
    report(f"{email}: the signed-out token is 401", after.status_code == 401)
    return True


def run(client: httpx.Client, password: str) -> int:
    """The number of failed checks."""
    failures = 0

    def report(name: str, passed: bool) -> bool:
        nonlocal failures
        failures += not passed
        print(f"{'PASS' if passed else 'FAIL'}  {name}")
        return passed

    check_public(client, report)
    for email, role in ACCOUNTS:
        if not check_account(client, report, email, role, password):
            print("Stopped after a failed sign-in, so that no account is locked.")
            break
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description="Check the local API with the demo accounts.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    base_url: str = parser.parse_args().base_url
    if urlsplit(base_url).hostname not in ("127.0.0.1", "localhost"):
        sys.exit("Only an API on this computer may be checked.")
    password = getpass.getpass("Demo password (hidden): ")
    if not password:
        sys.exit("No password was entered.")
    try:
        # trust_env=False: no proxy from the environment ever sees the password.
        with httpx.Client(base_url=base_url, timeout=30.0, trust_env=False) as client:
            failures = run(client, password)
    except httpx.TransportError as error:
        sys.exit(f"The API did not answer at {base_url} ({type(error).__name__}).")
    print("All checks passed." if not failures else f"{failures} check(s) failed.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
