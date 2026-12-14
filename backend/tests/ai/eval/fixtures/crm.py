"""The fixed fixture organization for E5 and E6 (LLD 6.16.1; decision D1).

It is the deterministic demo seed (``build_demo_services``) at a fixed clock, in memory: no
PostgreSQL. The seed fingerprint pins the data the expected answers were derived from; if
the seed changes, the fingerprint test fails and the expected answers must be re-derived and
re-reviewed. ``derive_*`` recount answers from the raw tables, independently of the AI tools.
"""

import hashlib
import json
from dataclasses import asdict, fields, is_dataclass
from decimal import Decimal
from typing import Any, Final

from g1crm.api.demo import DemoServices
from g1crm.api.demo_data import ORG, PRIYA
from g1crm.modules.ai.crm import CrmServices
from g1crm.modules.leads.domain.status import LeadStatus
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


# ------------------------------------------------------------------ derivations (E5)


def _open_deals(demo: DemoServices) -> list[Any]:
    return [
        r
        for r in demo.tables.opportunities.all_rows(ORG)
        if r.archived_at is None and str(r.stage_type) == "open"
    ]


def _leads(demo: DemoServices) -> list[Any]:
    return [r for r in demo.tables.leads.all_rows(ORG) if r.archived_at is None]


def derive_open_opportunity_count(demo: DemoServices) -> int:
    return len(_open_deals(demo))


def derive_open_pipeline_value(demo: DemoServices) -> Decimal:
    return sum((r.value for r in _open_deals(demo)), Decimal(0))


def derive_team_north_open_count(demo: DemoServices) -> int:
    return sum(1 for r in _open_deals(demo) if r.owner_id in NORTH)


def derive_won_count(demo: DemoServices) -> int:
    return sum(
        1
        for r in demo.tables.opportunities.all_rows(ORG)
        if r.archived_at is None and str(r.stage_type) == "won"
    )


def derive_qualified_leads(demo: DemoServices) -> list[str]:
    return sorted(r.company_name for r in _leads(demo) if r.status is LeadStatus.QUALIFIED)


def derive_priya_qualified_leads(demo: DemoServices) -> list[str]:
    return sorted(
        r.company_name
        for r in _leads(demo)
        if r.status is LeadStatus.QUALIFIED and r.owner_id == PRIYA
    )


def derive_lead_status(demo: DemoServices, company_name: str) -> str:
    (row,) = [r for r in _leads(demo) if r.company_name == company_name]
    return str(row.status.value)


def derive_new_lead_count(demo: DemoServices) -> int:
    return sum(1 for r in _leads(demo) if r.status is LeadStatus.NEW)
