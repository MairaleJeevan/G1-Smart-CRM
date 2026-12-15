"""DEMO DATA — fictional people and companies for the presentation demo. Not real data.

Used only when ``G1CRM_DEMO_MODE=true`` (refused in production). Everything here lives in
process memory and is lost on restart. There is no authentication: every demo request acts
as the fixed demo Org Admin below. This is **not** a security model; real requests get
their context from authentication (F4b/F5).

Every company name ends in "(demo)", emails use the reserved ``example.com`` domain and
phone numbers are in an unused fictional range. Dates are relative to the moment the demo
starts, so "this month" figures are meaningful; IDs are deterministic (``uuid5``).
Dashboard and report figures are never stored: they are computed from these records.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Final
from uuid import UUID, uuid5

from g1crm.modules.audit.repository.memory import AuditTable
from g1crm.modules.audit.service import AuditAction, AuditEntryView, FieldChange
from g1crm.modules.customers.domain.records import CompanySize, ContactRecord, CustomerRecord
from g1crm.modules.customers.repository.memory import ContactRepository, CustomerRepository
from g1crm.modules.leads.domain.records import LeadRecord
from g1crm.modules.leads.domain.status import DecisionMaker, LeadSource, LeadStatus, LeadTimeline
from g1crm.modules.leads.repository.memory import InMemoryLeadRepository
from g1crm.modules.notifications.repository.memory import InMemoryNotificationRepository
from g1crm.modules.organization.domain.enums import PipelineStageType
from g1crm.modules.organization.domain.records import (
    DEFAULT_STAGES,
    OrganizationRecord,
    StageRecord,
    TeamRecord,
    UserRecord,
)
from g1crm.modules.organization.repository.memory import OrganizationTables
from g1crm.modules.sales.domain.records import OpportunityRecord
from g1crm.modules.sales.repository.memory import OpportunityRepository
from g1crm.modules.work.domain.records import (
    ActivityRecord,
    ActivitySource,
    ActivityType,
    TaskPriority,
    TaskRecord,
    TaskStatus,
)
from g1crm.modules.work.repository.memory import WorkTables
from g1crm.shared.context import (
    OrganizationStatus,
    OrgSettingsSnapshot,
    Role,
    UserStatus,
    ViewerScope,
)
from g1crm.shared.phone import to_e164
from g1crm.shared.records import RecordKey, RecordType

DEMO_NAMESPACE: Final = UUID("6f0c2b1e-0d6a-4c2e-9a51-3c7d2f4e8a10")
DEMO_ORGANIZATION_ID: Final = uuid5(DEMO_NAMESPACE, "organization")
DEMO_ORG_SETTINGS: Final = OrgSettingsSnapshot(
    currency="INR", default_country="IN", ai_enabled=False, status=OrganizationStatus.ACTIVE
)
DEMO_TIMEZONE: Final = "Asia/Kolkata"
ORG: Final = DEMO_ORGANIZATION_ID


def demo_id(kind: str, key: object) -> UUID:
    return uuid5(DEMO_NAMESPACE, f"{kind}:{key}")


@dataclass(frozen=True, slots=True)
class DemoUser:
    id: UUID
    full_name: str
    role: Role
    team: str | None
    email: str


def _user(key: str, name: str, role: Role, team: str | None) -> DemoUser:
    return DemoUser(demo_id("user", key), name, role, team, f"{key}@example.com")


TEAM_NORTH: Final = demo_id("team", "north")
TEAM_WEST: Final = demo_id("team", "west")

DEMO_ADMIN: Final = _user("asha", "Asha Rao (demo Org Admin)", Role.ORG_ADMIN, None)
DEMO_MANAGER: Final = _user("vikram", "Vikram Mehta", Role.SALES_MANAGER, "north")
DEMO_EXECUTIVE_1: Final = _user("priya", "Priya Nair", Role.SALES_EXECUTIVE, "north")
DEMO_EXECUTIVE_2: Final = _user("rahul", "Rahul Iyer", Role.SALES_EXECUTIVE, "north")
DEMO_MANAGER_2: Final = _user("sneha", "Sneha Reddy", Role.SALES_MANAGER, "west")
DEMO_EXECUTIVE_3: Final = _user("karan", "Karan Malhotra", Role.SALES_EXECUTIVE, "west")
DEMO_EXECUTIVE_4: Final = _user("fatima", "Fatima Khan", Role.SALES_EXECUTIVE, "west")
DEMO_VIEWER: Final = _user("dev", "Dev Patel", Role.VIEWER, None)
DEMO_USERS: Final = (
    DEMO_ADMIN,
    DEMO_MANAGER,
    DEMO_EXECUTIVE_1,
    DEMO_EXECUTIVE_2,
    DEMO_MANAGER_2,
    DEMO_EXECUTIVE_3,
    DEMO_EXECUTIVE_4,
    DEMO_VIEWER,
)

ADMIN, VIKRAM, PRIYA, RAHUL = (
    DEMO_ADMIN.id,
    DEMO_MANAGER.id,
    DEMO_EXECUTIVE_1.id,
    DEMO_EXECUTIVE_2.id,
)
SNEHA, KARAN, FATIMA = DEMO_MANAGER_2.id, DEMO_EXECUTIVE_3.id, DEMO_EXECUTIVE_4.id


def stage_id(name: str) -> UUID:
    return demo_id("stage", name)


def _phone(n: int) -> tuple[str, str]:
    raw = f"+91 90000 {n:05d}"  # fictional range
    e164 = to_e164(raw, "IN")
    if e164 is None:
        raise ValueError("Demo phone numbers must normalize.")
    return raw, e164


# --------------------------------------------------------------------------- builders


@dataclass(slots=True)
class _Seed:
    now: datetime
    audit: list[tuple[RecordKey, AuditAction, datetime, UUID, tuple[FieldChange, ...]]]

    def ago(self, days: float, hours: float = 0) -> datetime:
        return self.now - timedelta(days=days, hours=hours)

    def day(self, offset_days: int) -> date:
        return (self.now + timedelta(days=offset_days)).date()

    def created(self, key: RecordKey, at: datetime, actor: UUID) -> None:
        self.audit.append((key, AuditAction.CREATED, at, actor, ()))


def _users(now: datetime) -> OrganizationTables:
    teams = {"north": TEAM_NORTH, "west": TEAM_WEST}
    users = [
        UserRecord(
            organization_id=ORG,
            id=u.id,
            full_name=u.full_name,
            email=u.email,
            role=u.role,
            team_id=teams[u.team] if u.team else None,
            timezone=DEMO_TIMEZONE,
            status=UserStatus.ACTIVE,
            created_at=now - timedelta(days=200),
            updated_at=now - timedelta(days=200),
        )
        for u in DEMO_USERS
    ]
    team_rows = [
        TeamRecord(
            organization_id=ORG,
            id=TEAM_NORTH,
            name="North Region (demo)",
            manager_id=VIKRAM,
            created_at=now - timedelta(days=200),
            updated_at=now - timedelta(days=200),
        ),
        TeamRecord(
            organization_id=ORG,
            id=TEAM_WEST,
            name="West Region (demo)",
            manager_id=SNEHA,
            created_at=now - timedelta(days=200),
            updated_at=now - timedelta(days=200),
        ),
    ]
    stages = [
        StageRecord(
            organization_id=ORG,
            id=stage_id(name),
            name=name,
            position=i + 1,
            type=kind,
            updated_at=now - timedelta(days=200),
        )
        for i, (name, kind) in enumerate(DEFAULT_STAGES)
    ]
    organization = OrganizationRecord(
        id=ORG,
        name="G1 Demo Organization (fictional)",
        business_email="hello@example.com",
        contact_number=_phone(1)[1],
        default_country=DEMO_ORG_SETTINGS.default_country,
        currency=DEMO_ORG_SETTINGS.currency,
        default_timezone=DEMO_TIMEZONE,
        viewer_scope=ViewerScope.ORGANIZATION,
        ai_enabled=DEMO_ORG_SETTINGS.ai_enabled,
        ideal_customer_profile=None,
        status=DEMO_ORG_SETTINGS.status,
        status_reason=None,
        ai_monthly_token_limit=0,
        updated_at=now - timedelta(days=200),
    )
    return OrganizationTables(users, team_rows, stages, [organization])


# (key, name, industry, size, owner, days ago)
_CUSTOMERS: Final = (
    ("sunrise", "Sunrise Textiles (demo)", "Manufacturing", CompanySize.S51_200, PRIYA, 120),
    ("bluocean", "BlueOcean Foods (demo)", "Food & Beverage", CompanySize.S201_1000, RAHUL, 95),
    ("lotus", "Lotus Health Clinics (demo)", "Healthcare", CompanySize.S11_50, VIKRAM, 80),
    ("pinnacle", "Pinnacle Realty (demo)", "Real Estate", CompanySize.S51_200, KARAN, 70),
    ("greenfield", "Greenfield Agro (demo)", "Agriculture", CompanySize.S201_1000, PRIYA, 60),
    ("metro", "Metro Electricals (demo)", "Retail", CompanySize.S11_50, FATIMA, 45),
    ("nimbus", "Nimbus Software (demo)", "Technology", CompanySize.S1000_PLUS, SNEHA, 40),
    ("harbor", "Harbor Logistics (demo)", "Logistics", CompanySize.S51_200, RAHUL, 25),
)


def _customers(seed: _Seed) -> list[CustomerRecord]:
    rows = []
    for n, (key, name, industry, size, owner, days) in enumerate(_CUSTOMERS, start=1):
        raw, e164 = _phone(100 + n)
        at = seed.ago(days)
        rows.append(
            CustomerRecord(
                organization_id=ORG,
                id=demo_id("customer", key),
                name=name,
                industry=industry,
                website=f"https://{key}.example.com",
                business_email=f"hello@{key}.example.com",
                phone_raw=raw,
                phone_e164=e164,
                address=f"{n * 11} Demo Street, Fictional City",
                company_size=size,
                owner_id=owner,
                notes="Fictional demo company.",
                created_by=ADMIN,
                created_at=at,
                updated_at=at,
            )
        )
        seed.created(RecordKey(RecordType.CUSTOMER, rows[-1].id), at, ADMIN)
    return rows


# (key, first, last, designation, customer key or None, owner, days ago)
_CONTACTS: Final = (
    ("meera", "Meera", "Kapoor", "Procurement Head", "sunrise", PRIYA, 118),
    ("arvind", "Arvind", "Shah", "CFO", "sunrise", PRIYA, 110),
    ("kavya", "Kavya", "Menon", "Operations Manager", "bluocean", RAHUL, 90),
    ("tarun", "Tarun", "Bose", "Head of Supply Chain", "bluocean", RAHUL, 85),
    ("ananya", "Ananya", "Sharma", "Clinic Director", "lotus", VIKRAM, 78),
    ("siddharth", "Siddharth", "Joshi", "Managing Partner", "pinnacle", KARAN, 68),
    ("neha", "Neha", "Kulkarni", "Founder", "greenfield", PRIYA, 58),
    ("imran", "Imran", "Shaikh", "Store Manager", "metro", FATIMA, 44),
    ("lakshmi", "Lakshmi", "Iyer", "VP Engineering", "nimbus", SNEHA, 38),
    ("omar", "Omar", "Farooq", "IT Director", "nimbus", KARAN, 35),
    ("ritu", "Ritu", "Saxena", "Fleet Manager", "harbor", RAHUL, 22),
    ("gopal", "Gopal", "Verma", "Independent Consultant", None, FATIMA, 30),
    ("sara", "Sara", "D'Souza", "Home Owner", None, PRIYA, 12),
    ("vivek", "Vivek", "Rao", "Admin Lead", "metro", FATIMA, 9),
)


def _contacts(seed: _Seed) -> list[ContactRecord]:
    rows = []
    for n, (key, first, last, title, company, owner, days) in enumerate(_CONTACTS, start=1):
        raw, e164 = _phone(200 + n)
        at = seed.ago(days)
        rows.append(
            ContactRecord(
                organization_id=ORG,
                id=demo_id("contact", key),
                first_name=first,
                last_name=last,
                email=f"{key}.{last.lower().replace(chr(39), '')}@example.com",
                phone_raw=raw,
                phone_e164=e164,
                designation=title,
                customer_id=demo_id("customer", company) if company else None,
                owner_id=owner,
                notes=None,
                created_by=owner,
                created_at=at,
                updated_at=at,
            )
        )
        seed.created(RecordKey(RecordType.CONTACT, rows[-1].id), at, owner)
    return rows


# (n, first, last, company, source, status, owner, days ago, budget, extras)
_S, _L = LeadSource, LeadStatus
_LEADS: Final = (
    (1, "Rohit", "Bansal", "Bansal Motors (demo)", _S.WEBSITE, _L.NEW, None, 1),
    (2, "Pooja", "Agarwal", "Agarwal Jewellers (demo)", _S.REFERRAL, _L.NEW, PRIYA, 2),
    (3, "Manish", "Tiwari", "Tiwari Pharma (demo)", _S.EVENT, _L.NEW, RAHUL, 3),
    (4, "Shreya", "Ghosh", "Ghosh Interiors (demo)", _S.SOCIAL_MEDIA, _L.NEW, KARAN, 4),
    (5, "Aditya", "Chopra", "Chopra Hotels (demo)", _S.ADVERTISEMENT, _L.NEW, None, 5),
    (6, "Nisha", "Pandey", "Pandey Exports (demo)", _S.COLD_CALL, _L.CONTACTED, PRIYA, 6),
    (7, "Varun", "Saini", "Saini Builders (demo)", _S.WEBSITE, _L.CONTACTED, RAHUL, 8),
    (8, "Isha", "Bhatt", "Bhatt Studios (demo)", _S.EVENT, _L.CONTACTED, FATIMA, 9),
    (9, "Kunal", "Mishra", "Mishra Foods (demo)", _S.REFERRAL, _L.CONTACTED, KARAN, 11),
    (10, "Tanvi", "Jain", "Jain Fabrics (demo)", _S.WEBSITE, _L.QUALIFIED, PRIYA, 12),
    (11, "Harsh", "Vora", "Vora Chemicals (demo)", _S.ADVERTISEMENT, _L.QUALIFIED, RAHUL, 14),
    (12, "Aisha", "Qureshi", "Qureshi Clinics (demo)", _S.SOCIAL_MEDIA, _L.QUALIFIED, SNEHA, 15),
    (13, "Rajat", "Khanna", "Khanna Auto Parts (demo)", _S.COLD_CALL, _L.UNQUALIFIED, FATIMA, 16),
    (14, "Megha", "Dutta", "Dutta Publishing (demo)", _S.WEBSITE, _L.LOST, VIKRAM, 18),
    (15, "Sameer", "Kohli", "Kohli Sports (demo)", _S.REFERRAL, _L.LOST, KARAN, 20),
    (16, "Neha", "Kulkarni", "Greenfield Agro (demo)", _S.REFERRAL, _L.CONVERTED, PRIYA, 62),
    (17, "Lakshmi", "Iyer", "Nimbus Software (demo)", _S.EVENT, _L.CONVERTED, SNEHA, 40),
    (18, "Sara", "D'Souza", None, _S.WEBSITE, _L.CONVERTED, PRIYA, 14),
    (19, "Deepak", "Rawat", "Rawat Cement (demo)", _S.IMPORT, _L.NEW, None, 34),
    (20, "Swati", "Kaur", "Kaur Bakeries (demo)", _S.OTHER, _L.CONTACTED, RAHUL, 40),
    (21, "Ajay", "Naidu", "Naidu Travels (demo)", _S.WEBSITE, _L.QUALIFIED, VIKRAM, 45),
    (22, "Rekha", "Hegde", "Hegde Hospitals (demo)", _S.EVENT, _L.CONTACTED, SNEHA, 50),
    (23, "Farhan", "Ali", "Ali Garments (demo)", _S.SOCIAL_MEDIA, _L.UNQUALIFIED, KARAN, 55),
    (24, "Bhavna", "Mehra", "Mehra Ceramics (demo)", _S.ADVERTISEMENT, _L.NEW, FATIMA, 7),
)
_LOST_REASONS: Final = {14: "Budget frozen for this year", 15: "Chose a competitor"}
_CONVERSIONS: Final = {
    16: ("greenfield", "neha", "greenfield-expansion"),
    17: ("nimbus", "lakshmi", "nimbus-licences"),
    18: (None, "sara", "sara-home"),
}
_TIMELINES: Final = tuple(LeadTimeline)
_DECISION: Final = tuple(DecisionMaker)


def _leads(seed: _Seed) -> list[LeadRecord]:
    rows = []
    for n, first, last, company, source, status, owner, days in _LEADS:
        raw, e164 = _phone(300 + n)
        at = seed.ago(days, hours=n % 7)
        conversion = _CONVERSIONS.get(n)
        converted_at = at + timedelta(days=min(days - 1, 5)) if conversion else None
        rows.append(
            LeadRecord(
                organization_id=ORG,
                id=demo_id("lead", n),
                first_name=first,
                last_name=last,
                email=f"{first.lower()}.{last.lower().replace(chr(39), '')}@example.com",
                phone_raw=raw,
                phone_e164=e164,
                customer_id=demo_id("customer", conversion[0])
                if conversion and conversion[0]
                else None,
                company_name=company,
                job_title=("Owner", "Director", "Purchase Manager", "CEO")[n % 4],
                source=source,
                industry=("Retail", "Manufacturing", "Services", "Healthcare")[n % 4],
                company_size=tuple(CompanySize)[n % 5],
                estimated_budget=Decimal(50000 + 25000 * (n % 9)).quantize(Decimal("0.01")),
                requirements="Fictional demo requirement: needs a CRM rollout for the sales team.",
                timeline=_TIMELINES[n % len(_TIMELINES)],
                decision_maker=_DECISION[n % len(_DECISION)],
                notes=None,
                status=status,
                lost_reason=_LOST_REASONS.get(n),
                owner_id=owner,
                created_by=owner or ADMIN,
                created_at=at,
                updated_at=converted_at or at,
                converted_customer_id=(
                    demo_id("customer", conversion[0]) if conversion and conversion[0] else None
                ),
                converted_contact_id=demo_id("contact", conversion[1]) if conversion else None,
                converted_opportunity_id=demo_id("deal", conversion[2]) if conversion else None,
                converted_at=converted_at,
                converted_by=owner if conversion else None,
            )
        )
        key = RecordKey(RecordType.LEAD, rows[-1].id)
        seed.created(key, at, owner or ADMIN)
        if status is not LeadStatus.NEW:
            seed.audit.append(
                (
                    key,
                    AuditAction.CONVERTED if conversion else AuditAction.STATUS_CHANGED,
                    converted_at or at + timedelta(hours=20),
                    owner or ADMIN,
                    (FieldChange("status", "new", status.value),),
                )
            )
    return rows


# (key, name, customer, contact, lead n, value, stage, close offset days, owner, days ago,
#  closed days ago or None, lost reason)
_DEALS: Final = (
    (
        "sunrise-uniforms",
        "Staff uniforms ERP",
        "sunrise",
        "meera",
        None,
        450000,
        "Proposal",
        12,
        PRIYA,
        30,
        None,
        None,
    ),
    (
        "sunrise-expansion",
        "Second plant rollout",
        "sunrise",
        "arvind",
        None,
        1200000,
        "Prospecting",
        60,
        PRIYA,
        8,
        None,
        None,
    ),
    (
        "bluocean-cold",
        "Cold-chain tracking",
        "bluocean",
        "kavya",
        None,
        780000,
        "Negotiation",
        5,
        RAHUL,
        40,
        None,
        None,
    ),
    (
        "bluocean-pos",
        "POS integration",
        "bluocean",
        "tarun",
        None,
        210000,
        "Qualification",
        -3,
        RAHUL,
        25,
        None,
        None,
    ),
    (
        "lotus-booking",
        "Patient booking portal",
        "lotus",
        "ananya",
        None,
        360000,
        "Needs Analysis",
        20,
        VIKRAM,
        18,
        None,
        None,
    ),
    (
        "pinnacle-crm",
        "Broker CRM licences",
        "pinnacle",
        "siddharth",
        None,
        540000,
        "Won",
        -6,
        KARAN,
        50,
        6,
        None,
    ),
    (
        "greenfield-expansion",
        "Farm analytics suite",
        "greenfield",
        "neha",
        16,
        950000,
        "Won",
        -2,
        PRIYA,
        57,
        2,
        None,
    ),
    (
        "metro-ecom",
        "Online store setup",
        "metro",
        "imran",
        None,
        180000,
        "Lost",
        -10,
        FATIMA,
        44,
        9,
        "Price too high",
    ),
    (
        "nimbus-licences",
        "Enterprise licences",
        "nimbus",
        "lakshmi",
        17,
        2400000,
        "Negotiation",
        15,
        SNEHA,
        35,
        None,
        None,
    ),
    (
        "nimbus-support",
        "Premium support plan",
        "nimbus",
        "omar",
        None,
        600000,
        "Won",
        -35,
        KARAN,
        70,
        34,
        None,
    ),
    (
        "harbor-fleet",
        "Fleet telematics",
        "harbor",
        "ritu",
        None,
        820000,
        "Proposal",
        25,
        RAHUL,
        20,
        None,
        None,
    ),
    (
        "sara-home",
        "Smart home package",
        None,
        "sara",
        18,
        95000,
        "Qualification",
        10,
        PRIYA,
        9,
        None,
        None,
    ),
    (
        "gopal-advisory",
        "Advisory retainer",
        None,
        "gopal",
        None,
        120000,
        "Lost",
        -20,
        FATIMA,
        28,
        3,
        "Went with in-house option",
    ),
    (
        "metro-loyalty",
        "Loyalty programme",
        "metro",
        "vivek",
        None,
        260000,
        "Prospecting",
        40,
        FATIMA,
        6,
        None,
        None,
    ),
)


def _deals(seed: _Seed, stage_types: dict[str, PipelineStageType]) -> list[OpportunityRecord]:
    rows = []
    for (
        key,
        name,
        company,
        contact,
        lead,
        value,
        stage,
        close,
        owner,
        days,
        closed,
        reason,
    ) in _DEALS:
        at = seed.ago(days)
        kind = stage_types[stage]
        closed_at = seed.ago(closed) if closed is not None else None
        rows.append(
            OpportunityRecord(
                organization_id=ORG,
                id=demo_id("deal", key),
                name=name,
                customer_id=demo_id("customer", company) if company else None,
                primary_contact_id=demo_id("contact", contact),
                associated_lead_id=demo_id("lead", lead) if lead else None,
                value=Decimal(value).quantize(Decimal("0.01")),
                stage_id=stage_id(stage),
                stage_type=kind.value,
                expected_close_date=seed.day(close),
                owner_id=owner,
                lost_reason=reason,
                closed_at=closed_at,
                owner_at_close_id=owner if closed_at else None,
                created_by=owner,
                created_at=at,
                updated_at=closed_at or at,
            )
        )
        record_key = RecordKey(RecordType.OPPORTUNITY, rows[-1].id)
        seed.created(record_key, at, owner)
        if stage != "Prospecting":
            seed.audit.append(
                (
                    record_key,
                    AuditAction.STAGE_CHANGED,
                    closed_at or at + timedelta(days=1),
                    owner,
                    (FieldChange("stage", "Prospecting", stage),),
                )
            )
    return rows


# (n, title, related type, related key, assignee, due offset hours, priority, status,
#  completed hours ago or None)
_T, _P, _ST = RecordType, TaskPriority, TaskStatus
_TASKS: Final = (
    (1, "Call Rohit about website enquiry", _T.LEAD, 1, ADMIN, 3, _P.HIGH, _ST.PENDING, None),
    (
        2,
        "Send proposal to Sunrise Textiles",
        _T.OPPORTUNITY,
        "sunrise-uniforms",
        PRIYA,
        26,
        _P.URGENT,
        _ST.IN_PROGRESS,
        None,
    ),
    (
        3,
        "Follow up on cold-chain pricing",
        _T.OPPORTUNITY,
        "bluocean-cold",
        RAHUL,
        -20,
        _P.HIGH,
        _ST.PENDING,
        None,
    ),
    (
        4,
        "Book demo for Lotus clinics",
        _T.OPPORTUNITY,
        "lotus-booking",
        VIKRAM,
        50,
        _P.MEDIUM,
        _ST.PENDING,
        None,
    ),
    (5, "Qualify Tanvi's budget", _T.LEAD, 10, PRIYA, -30, _P.MEDIUM, _ST.PENDING, None),
    (
        6,
        "Prepare contract for Nimbus",
        _T.OPPORTUNITY,
        "nimbus-licences",
        SNEHA,
        72,
        _P.URGENT,
        _ST.IN_PROGRESS,
        None,
    ),
    (7, "Check in with Kavya", _T.CONTACT, "kavya", RAHUL, 120, _P.LOW, _ST.PENDING, None),
    (
        8,
        "Quarterly review with Pinnacle",
        _T.CUSTOMER,
        "pinnacle",
        KARAN,
        -48,
        _P.MEDIUM,
        _ST.COMPLETED,
        50,
    ),
    (
        9,
        "Send onboarding pack to Greenfield",
        _T.CUSTOMER,
        "greenfield",
        PRIYA,
        -24,
        _P.HIGH,
        _ST.COMPLETED,
        30,
    ),
    (10, "Update pipeline forecast", None, None, ADMIN, 6, _P.MEDIUM, _ST.PENDING, None),
    (11, "Call Harsh about chemicals tender", _T.LEAD, 11, RAHUL, 30, _P.HIGH, _ST.PENDING, None),
    (
        12,
        "Collect feedback from Metro",
        _T.CUSTOMER,
        "metro",
        FATIMA,
        -70,
        _P.LOW,
        _ST.COMPLETED,
        60,
    ),
    (
        13,
        "Draft fleet telematics proposal",
        _T.OPPORTUNITY,
        "harbor-fleet",
        RAHUL,
        96,
        _P.MEDIUM,
        _ST.PENDING,
        None,
    ),
    (
        14,
        "Confirm Sara's installation date",
        _T.CONTACT,
        "sara",
        PRIYA,
        -5,
        _P.MEDIUM,
        _ST.PENDING,
        None,
    ),
    (15, "Plan West team training", None, None, SNEHA, 168, _P.LOW, _ST.PENDING, None),
    (16, "Reach out to Aisha", _T.LEAD, 12, SNEHA, 20, _P.HIGH, _ST.PENDING, None),
    (
        17,
        "Renewal call with Nimbus support",
        _T.OPPORTUNITY,
        "nimbus-support",
        KARAN,
        -200,
        _P.MEDIUM,
        _ST.COMPLETED,
        210,
    ),
    (18, "Send brochure to Pooja", _T.LEAD, 2, PRIYA, 4, _P.LOW, _ST.COMPLETED, 2),
    (
        19,
        "Review lost deal notes",
        _T.OPPORTUNITY,
        "metro-ecom",
        FATIMA,
        -100,
        _P.LOW,
        _ST.CANCELLED,
        None,
    ),
    (20, "Weekly team sync agenda", None, None, VIKRAM, 30, _P.MEDIUM, _ST.PENDING, None),
)
_ACTIVITY_TYPES: Final = (
    ActivityType.CALL,
    ActivityType.MEETING,
    ActivityType.EMAIL,
    ActivityType.NOTE,
)


def _related(kind: RecordType | None, key: object) -> RecordKey | None:
    if kind is None:
        return None
    prefix = {
        RecordType.LEAD: "lead",
        RecordType.CONTACT: "contact",
        RecordType.CUSTOMER: "customer",
        RecordType.OPPORTUNITY: "deal",
    }[kind]
    return RecordKey(kind, demo_id(prefix, key))


def _tasks(seed: _Seed) -> list[TaskRecord]:
    rows = []
    for n, title, kind, key, assignee, due, priority, status, done in _TASKS:
        at = seed.ago(10, hours=n)
        rows.append(
            TaskRecord(
                organization_id=ORG,
                id=demo_id("task", n),
                title=title,
                description="Fictional demo task.",
                due_at=seed.now + timedelta(hours=due),
                priority=priority,
                status=status,
                assignee_id=assignee,
                related=_related(kind, key),
                completed_at=seed.ago(0, hours=done) if done is not None else None,
                created_by=assignee,
                created_at=at,
                updated_at=seed.ago(0, hours=done) if done is not None else at,
            )
        )
    return rows


# (n, type, subject, related type, key, created by, hours ago, duration)
_ACTIVITIES: Final = (
    (1, "Intro call", _T.LEAD, 2, PRIYA, 30),
    (2, "Discovery meeting", _T.OPPORTUNITY, "sunrise-uniforms", PRIYA, 80),
    (3, "Sent pricing sheet", _T.OPPORTUNITY, "bluocean-cold", RAHUL, 50),
    (4, "Notes from site visit", _T.CUSTOMER, "bluocean", RAHUL, 120),
    (5, "Follow-up call", _T.CONTACT, "ananya", VIKRAM, 26),
    (6, "Contract negotiation", _T.OPPORTUNITY, "nimbus-licences", SNEHA, 10),
    (7, "Proposal emailed", _T.OPPORTUNITY, "harbor-fleet", RAHUL, 40),
    (8, "Requirement notes", _T.LEAD, 10, PRIYA, 60),
    (9, "Qualification call", _T.LEAD, 11, RAHUL, 70),
    (10, "Kick-off meeting", _T.CUSTOMER, "greenfield", PRIYA, 30),
    (11, "Welcome email", _T.CONTACT, "neha", PRIYA, 44),
    (12, "Loss review note", _T.OPPORTUNITY, "metro-ecom", FATIMA, 200),
    (13, "Product walkthrough", _T.OPPORTUNITY, "lotus-booking", VIKRAM, 90),
    (14, "Check-in call", _T.CONTACT, "kavya", RAHUL, 150),
    (15, "Event follow-up", _T.LEAD, 3, RAHUL, 20),
    (16, "Referral thank-you note", _T.LEAD, 16, PRIYA, 1400),
    (17, "Budget discussion", _T.LEAD, 12, SNEHA, 12),
    (18, "Signed order received", _T.OPPORTUNITY, "pinnacle-crm", KARAN, 140),
    (19, "Support renewal email", _T.OPPORTUNITY, "nimbus-support", KARAN, 820),
    (20, "Quarterly business review", _T.CUSTOMER, "pinnacle", KARAN, 50),
    (21, "Installation planning", _T.CONTACT, "sara", PRIYA, 6),
    (22, "Introductory email", _T.LEAD, 24, FATIMA, 3),
    (23, "Demo scheduling call", _T.OPPORTUNITY, "metro-loyalty", FATIMA, 18),
    (24, "Technical deep-dive", _T.CONTACT, "omar", KARAN, 100),
    (25, "Fleet data review", _T.CUSTOMER, "harbor", RAHUL, 15),
    (26, "Lead source note", _T.LEAD, 6, PRIYA, 45),
)


def _activities(seed: _Seed) -> list[ActivityRecord]:
    rows = []
    for n, subject, kind, key, author, hours in _ACTIVITIES:
        activity_type = _ACTIVITY_TYPES[n % len(_ACTIVITY_TYPES)]
        at = seed.ago(0, hours=hours)
        related = _related(kind, key)
        if related is None:
            raise ValueError("A demo activity needs a related record.")
        rows.append(
            ActivityRecord(
                organization_id=ORG,
                id=demo_id("activity", n),
                type=activity_type,
                subject=subject,
                body="Fictional demo activity notes.",
                occurred_at=at,
                duration_minutes=15 + 5 * (n % 6) if activity_type in _ACTIVITY_TYPES[:2] else None,
                related=related,
                source=ActivitySource.MANUAL,
                created_by=author,
                created_at=at,
                updated_at=at,
            )
        )
    return rows


# --------------------------------------------------------------------------- state


@dataclass(frozen=True, slots=True)
class DemoTables:
    organization: OrganizationTables
    customers: CustomerRepository
    contacts: ContactRepository
    leads: InMemoryLeadRepository
    opportunities: OpportunityRepository
    work: WorkTables
    audit: AuditTable
    notifications: InMemoryNotificationRepository

    def snapshot(self) -> tuple[object, ...]:
        return (
            self.customers.table.snapshot(),
            self.contacts.table.snapshot(),
            self.leads.table.snapshot(),
            self.opportunities.table.snapshot(),
            self.work.tasks.snapshot(),
            self.work.activities.snapshot(),
            self.audit.snapshot(),
            self.notifications.table.snapshot(),
            self.organization.snapshot(),
        )

    def restore(self, snapshot: tuple[object, ...]) -> None:
        """Undo every change of a failed request (LEAD-12 all-or-nothing)."""
        customers, contacts, leads, deals, tasks, activities, audit, notices, organization = (
            snapshot
        )
        self.customers.table.restore(customers)  # type: ignore[arg-type]
        self.contacts.table.restore(contacts)  # type: ignore[arg-type]
        self.leads.table.restore(leads)  # type: ignore[arg-type]
        self.opportunities.table.restore(deals)  # type: ignore[arg-type]
        self.work.tasks.restore(tasks)  # type: ignore[arg-type]
        self.work.activities.restore(activities)  # type: ignore[arg-type]
        self.audit.restore(audit)  # type: ignore[arg-type]
        self.notifications.table.restore(notices)  # type: ignore[arg-type]
        self.organization.restore(organization)  # type: ignore[arg-type]


def build_demo_tables(now: datetime) -> DemoTables:
    """Fresh fictional demo data for one application instance, relative to ``now``."""
    seed = _Seed(now=now, audit=[])
    organization = _users(now)
    stage_types = {name: kind for name, kind in DEFAULT_STAGES}
    tables = DemoTables(
        organization=organization,
        customers=CustomerRepository(_customers(seed)),
        contacts=ContactRepository(_contacts(seed)),
        leads=InMemoryLeadRepository(_leads(seed)),
        opportunities=OpportunityRepository(_deals(seed, stage_types)),
        work=WorkTables(_tasks(seed), _activities(seed)),
        audit=AuditTable(),
        notifications=InMemoryNotificationRepository(),
    )
    for n, (key, action, at, actor, changes) in enumerate(sorted(seed.audit, key=lambda e: e[2])):
        tables.audit.insert(
            AuditEntryView(
                id=demo_id("audit", n),
                record=key,
                action=action,
                changes=changes,
                actor_id=actor,
                occurred_at=at,
            ),
            organization_id=ORG,
        )
    return tables
