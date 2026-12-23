"""System settings and setup (spec 3, 4)."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends

from crud.dashboards import require_shared
from crud.settings import describe_settings, get_settings
from dependencies import CurrentUser, WorkDep, require_role
from errors import ApiError
from schema.settings import SettingsChange, SettingsOut

router = APIRouter(tags=["Settings"], dependencies=[Depends(require_role("admin"))])


@router.get("/settings")
async def read_settings(work: WorkDep) -> SettingsOut:
    """Return the system settings."""
    return await describe_settings(work.session, await get_settings(work.session))


@router.patch("/settings")
async def change_settings(body: SettingsChange, user: CurrentUser, work: WorkDep) -> SettingsOut:
    """Change some settings. The agent reads them afresh each time it needs them."""
    settings = await get_settings(work.session, for_change=True)
    if (
        body.self_signup_enabled not in (None, settings.self_signup_enabled)
        and user.role != "superuser"
    ):
        raise ApiError(403, "superuser_only", "Only the superuser can open or close sign-up.")
    if body.home_dashboard_id is not None:
        await require_shared(work.session, body.home_dashboard_id)
    for name, value in body.changes().items():
        setattr(settings, name, value)
    settings.updated_by = user.id
    await work.session.flush()
    return await describe_settings(work.session, settings)


@router.post("/setup/complete")
async def complete_setup(user: CurrentUser, work: WorkDep) -> SettingsOut:
    """Mark the system as set up. Doing it again changes nothing."""
    settings = await get_settings(work.session, for_change=True)
    if not settings.is_setup_complete:
        settings.is_setup_complete = True
        settings.setup_completed_at = datetime.now(UTC)
        settings.updated_by = user.id
        await work.session.flush()
    return await describe_settings(work.session, settings)
