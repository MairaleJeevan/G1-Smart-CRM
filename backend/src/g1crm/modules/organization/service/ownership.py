"""Owner rules shared by every record-owning module (FRD §4.1, LEAD-01; LLD D3-24)."""

from uuid import UUID

from g1crm.modules.organization.service.interface import UserDirectory
from g1crm.shared.context import RequestContext, Role
from g1crm.shared.errors import PermissionDenied


async def resolve_creation_owner(
    ctx: RequestContext,
    directory: UserDirectory,
    requested: UUID | None,
    field: str = "body.owner_id",
) -> UUID:
    """The owner of a new record: the creator, unless an Org Admin chooses another active
    user (D3-24). Another role sending someone else's ID gets 403."""
    if requested is None or requested == ctx.user_id:
        return ctx.user_id
    if ctx.role is not Role.ORG_ADMIN:
        raise PermissionDenied("Only an Org Admin may choose another owner.")
    await directory.assert_can_assign_to(ctx, requested, field=field)
    return requested
