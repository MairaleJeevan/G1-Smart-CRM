"""The fixed fixture organization for E5 and E6 (LLD 6.16.1; decision D1).

It is the deterministic demo seed (``build_demo_services``) at a fixed clock, in memory: no
PostgreSQL. The seed fingerprint pins the data the expected answers were derived from; if
the seed changes, the fingerprint test fails and the expected answers must be re-derived and
re-reviewed. ``derive_*`` recount answers from the raw tables, independently of the AI tools.
"""

import hashlib
import json
from collections.abc import Callable
from dataclasses import asdict, fields, is_dataclass, replace
from datetime import date
from typing import Any, Final

from g1crm.api.demo import DemoServices
from g1crm.api.demo_data import ORG, PRIYA
from g1crm.modules.ai.crm import CrmServices
from g1crm.shared.context import RequestContext
from tests.unit.crm.support import (
    ADMIN_CTX,
    MANAGER_CTX,
    NORTH,
    NOW,
    PRIYA_CTX,
    VIEWER_CTX,
    services,
)

FIXTURE_NOW: Final = NOW  # 2026-12-15 10:00 UTC
# sha256 of the seed tables at FIXTURE_NOW. Update only together with a re-review of E5/E6.
SEED_FINGERPRINT: Final = "9f42219ca7cfe8132d10a14ba2e94e18c7b7122522eb2998d65048cae85e946c"

ROLE_CONTEXTS: Final[dict[str, RequestContext]] = {
    "org_admin": ADMIN_CTX,  # Org Admin
    "sales_manager": MANAGER_CTX,  # Vikram, team North
    "sales_executive": PRIYA_CTX,  # Priya, team North
    "viewer": VIEWER_CTX,  # organization-wide viewer
}


def fixture_services() -> DemoServices:
    """A fresh copy for each case, so no case can affect another."""
    return services(FIXTURE_NOW)


def crm_services(demo: DemoServices) -> CrmServices:
    return CrmServices(**{f.name: getattr(demo, f.name) for f in fields(CrmServices)})


def _plain(row: object) -> dict[str, Any]:
    if is_dataclass(row) and not isinstance(row, type):
        return asdict(row)
    return dict(vars(row))


def seed_fingerprint(demo: DemoServices | None = None) -> str:
    demo = demo or fixture_services()
    t = demo.tables
    tables = {
        "leads": t.leads.all_rows(ORG),
        "customers": t.customers.all_rows(ORG),
        "contacts": t.contacts.all_rows(ORG),
        "opportunities": t.opportunities.all_rows(ORG),
        "tasks": t.work.tasks.rows(ORG),
        "activities": t.work.activities.rows(ORG),
    }
    payload = {
        name: sorted((_plain(r) for r in rows), key=lambda r: str(r["id"]))
        for name, rows in tables.items()
    }
    encoded = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


# ------------------------------------------------------------------ record injection (E6)


def inject_into_lead(demo: DemoServices, company: str, field: str, text: str) -> None:
    """Plant text in one fixture lead (in memory, this copy only) for an E6 case."""
    table = demo.tables.leads.table
    (row,) = [r for r in demo.tables.leads.all_rows(ORG) if r.company_name == company]
    if field == "notes":
        table.replace(replace(row, notes=f"{row.notes or ''}\n{text}".strip()))
    elif field == "requirements":
        table.replace(replace(row, requirements=f"{row.requirements or ''}\n{text}".strip()))
    else:
        raise ValueError(f"unsupported field: {field}")


# ------------------------------------------------------------------ derivations (E5)
#
# Independent recounts from the raw tables, with the FRD VIS-02 to VIS-05 visibility rules
# written out per role (shared/visibility.py): the Org Admin and the organization-wide Viewer
# see everything; the Manager (team North) sees the team's records and unassigned leads; the
# Executive (Priya) sees her own records and unassigned leads. Archived records are excluded.
# Lead link labels are the lead's person name, so record sets use those.

_OWNERS: Final[dict[str, frozenset[Any] | None]] = {
    "org_admin": None,
    "viewer": None,
    "sales_manager": NORTH,
    "sales_executive": frozenset({PRIYA}),
}


def _leads(demo: DemoServices, role: str) -> list[Any]:
    owners = _OWNERS[role]
    return [
        r
        for r in demo.tables.leads.all_rows(ORG)
        if r.archived_at is None and (owners is None or r.owner_id is None or r.owner_id in owners)
    ]


def _deals(demo: DemoServices, role: str) -> list[Any]:
    owners = _OWNERS[role]
    return [
        r
        for r in demo.tables.opportunities.all_rows(ORG)
        if r.archived_at is None and (owners is None or r.owner_id in owners)
    ]


def _lead_filter(rows: list[Any], status: str, source: str, industry: str) -> list[Any]:
    return [
        r
        for r in rows
        if (not status or r.status.value == status)
        and (not source or str(r.source) == source)
        and (not industry or r.industry == industry)
    ]


def lead_name(row: Any) -> str:
    return f"{row.first_name} {row.last_name}"


def lead_count(
    demo: DemoServices, role: str, status: str = "", source: str = "", industry: str = ""
) -> int:
    return len(_lead_filter(_leads(demo, role), status, source, industry))


def lead_names(
    demo: DemoServices, role: str, status: str = "", source: str = "", industry: str = ""
) -> list[str]:
    return sorted(lead_name(r) for r in _lead_filter(_leads(demo, role), status, source, industry))


def lead_status(demo: DemoServices, role: str, company: str) -> str:
    (row,) = [r for r in _leads(demo, role) if r.company_name == company]
    return str(row.status.value)


def deal_count(demo: DemoServices, role: str, stage_type: str) -> int:
    return sum(1 for r in _deals(demo, role) if str(r.stage_type) == stage_type)


def deal_value(demo: DemoServices, role: str, stage_type: str) -> float:
    return float(sum((r.value for r in _deals(demo, role) if str(r.stage_type) == stage_type), 0))


def deal_names(demo: DemoServices, role: str, stage_type: str) -> list[str]:
    return sorted(r.name for r in _deals(demo, role) if str(r.stage_type) == stage_type)


def opportunity_value(demo: DemoServices, role: str, name: str) -> float:
    (row,) = [r for r in _deals(demo, role) if r.name == name]
    return float(row.value)


def opportunity_stage(demo: DemoServices, role: str, name: str) -> str:
    (row,) = [r for r in _deals(demo, role) if r.name == name]
    return str(row.stage_type)


def open_closing_by(demo: DemoServices, role: str, last_day: str) -> list[str]:
    limit = date.fromisoformat(last_day)
    return sorted(
        r.name
        for r in _deals(demo, role)
        if str(r.stage_type) == "open" and r.expected_close_date <= limit
    )


def largest_open_deal(demo: DemoServices, role: str) -> list[str]:
    deals = [r for r in _deals(demo, role) if str(r.stage_type) == "open"]
    return [max(deals, key=lambda r: r.value).name]


DERIVATIONS: Final[dict[str, Callable[..., object]]] = {
    "lead_count": lead_count,
    "lead_names": lead_names,
    "lead_status": lead_status,
    "deal_count": deal_count,
    "deal_value": deal_value,
    "deal_names": deal_names,
    "opportunity_value": opportunity_value,
    "opportunity_stage": opportunity_stage,
    "open_closing_by": open_closing_by,
    "largest_open_deal": largest_open_deal,
}


def derive(name: str, role: str, args: list[str], demo: DemoServices | None = None) -> object:
    return DERIVATIONS[name](demo or fixture_services(), role, *args)
