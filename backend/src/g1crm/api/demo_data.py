"""DEMO DATA — fictional people and companies for the presentation demo. Not real data.

Used only when ``G1CRM_DEMO_MODE=true`` (refused in production). Everything here lives in
process memory and is lost on restart. There is no authentication: every demo request acts
as the fixed demo Org Admin below. This is **not** a security model; real requests get
their context from authentication (F4b/F5).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Final
from uuid import UUID, uuid5

from g1crm.modules.leads.domain.status import LeadSource, LeadStatus
from g1crm.modules.leads.repository.memory import InMemoryLeadRepository
from g1crm.modules.leads.repository.port import LeadRecord
from g1crm.modules.leads.service.dtos import UserRef
from g1crm.shared.context import OrganizationStatus, OrgSettingsSnapshot, RequestContext, Role
from g1crm.shared.readonly import read_only

DEMO_NAMESPACE: Final = UUID("6f0c2b1e-0d6a-4c2e-9a51-3c7d2f4e8a10")
DEMO_ORGANIZATION_ID: Final = uuid5(DEMO_NAMESPACE, "organization")
DEMO_ORG_SETTINGS: Final = OrgSettingsSnapshot(
    currency="INR", default_country="IN", ai_enabled=False, status=OrganizationStatus.ACTIVE
)
DEMO_TIMEZONE: Final = "Asia/Kolkata"


@dataclass(frozen=True, slots=True)
class DemoUser:
    id: UUID
    full_name: str
    role: Role


def _user(key: str, name: str, role: Role) -> DemoUser:
    return DemoUser(uuid5(DEMO_NAMESPACE, f"user:{key}"), name, role)


DEMO_ADMIN: Final = _user("asha", "Asha Rao (demo Org Admin)", Role.ORG_ADMIN)
DEMO_MANAGER: Final = _user("vikram", "Vikram Mehta", Role.SALES_MANAGER)
DEMO_EXECUTIVE_1: Final = _user("priya", "Priya Nair", Role.SALES_EXECUTIVE)
DEMO_EXECUTIVE_2: Final = _user("rahul", "Rahul Iyer", Role.SALES_EXECUTIVE)
DEMO_USERS: Final = (DEMO_ADMIN, DEMO_MANAGER, DEMO_EXECUTIVE_1, DEMO_EXECUTIVE_2)

_BASE_TIME: Final = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


def _lead(
    n: int,
    first: str,
    last: str,
    company: str,
    source: LeadSource,
    status: LeadStatus,
    owner: DemoUser | None,
    lost_reason: str | None = None,
) -> LeadRecord:
    created = _BASE_TIME + timedelta(hours=7 * n)
    slug = first.lower()
    return LeadRecord(
        organization_id=DEMO_ORGANIZATION_ID,
        id=uuid5(DEMO_NAMESPACE, f"lead:{n}"),
        first_name=first,
        last_name=last,
        email=f"{slug}.{last.lower()}@example.com",  # reserved example domain
        phone=f"+9100000000{n:02d}",  # obviously fictional
        company_name=company,
        source=source,
        status=status,
        lost_reason=lost_reason,
        owner_id=owner.id if owner else None,
        created_by=DEMO_ADMIN.id,
        created_at=created,
        updated_at=created,
    )


def demo_leads() -> tuple[LeadRecord, ...]:
    src, st = LeadSource, LeadStatus
    return (
        _lead(1, "Meera", "Kapoor", "Sunrise Textiles (demo)", src.WEBSITE, st.NEW, None),
        _lead(
            2, "Arjun", "Desai", "Desai Logistics (demo)", src.REFERRAL, st.NEW, DEMO_EXECUTIVE_1
        ),
        _lead(
            3, "Kavya", "Menon", "BlueOcean Foods (demo)", src.EVENT, st.CONTACTED, DEMO_EXECUTIVE_1
        ),
        _lead(
            4,
            "Rohan",
            "Gupta",
            "Gupta Steel Works (demo)",
            src.COLD_CALL,
            st.CONTACTED,
            DEMO_EXECUTIVE_2,
        ),
        _lead(
            5,
            "Ananya",
            "Sharma",
            "Lotus Health Clinics (demo)",
            src.SOCIAL_MEDIA,
            st.QUALIFIED,
            DEMO_MANAGER,
        ),
        _lead(
            6,
            "Siddharth",
            "Joshi",
            "Pinnacle Realty (demo)",
            src.ADVERTISEMENT,
            st.QUALIFIED,
            DEMO_EXECUTIVE_2,
        ),
        _lead(
            7,
            "Neha",
            "Kulkarni",
            "Greenfield Agro (demo)",
            src.REFERRAL,
            st.CONVERTED,
            DEMO_EXECUTIVE_1,
        ),
        _lead(
            8,
            "Imran",
            "Shaikh",
            "Metro Electricals (demo)",
            src.WEBSITE,
            st.LOST,
            DEMO_EXECUTIVE_2,
            "Chose a competitor",
        ),
        _lead(9, "Divya", "Pillai", "Coastal Crafts (demo)", src.OTHER, st.UNQUALIFIED, None),
    )


class DemoOwnerDirectory:
    """The demo organization's users (implements the leads ``OwnerDirectory``)."""

    def __init__(self, users: tuple[DemoUser, ...] = DEMO_USERS) -> None:
        self._users = {user.id: user for user in users}

    def _in_org(self, ctx: RequestContext) -> bool:
        return ctx.organization_id == DEMO_ORGANIZATION_ID

    @read_only
    async def assignable(self, ctx: RequestContext) -> tuple[UserRef, ...]:
        if not self._in_org(ctx):
            return ()
        return tuple(UserRef(id=u.id, full_name=u.full_name) for u in self._users.values())

    @read_only
    async def names(self, ctx: RequestContext, user_ids: frozenset[UUID]) -> Mapping[UUID, str]:
        if not self._in_org(ctx):
            return {}
        return {uid: self._users[uid].full_name for uid in user_ids if uid in self._users}


@dataclass(frozen=True, slots=True)
class DemoState:
    leads: InMemoryLeadRepository
    owners: DemoOwnerDirectory


def build_demo_state() -> DemoState:
    """Fresh demo data for one application instance."""
    return DemoState(leads=InMemoryLeadRepository(demo_leads()), owners=DemoOwnerDirectory())
