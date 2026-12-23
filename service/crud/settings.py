"""Reading and changing the system settings (spec 3, 4)."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models import SystemSettings, User
from schema.settings import SettingsOut


async def get_settings(session: AsyncSession, *, for_change: bool = False) -> SystemSettings:
    """Return the system settings.

    Args:
        session: The database session.
        for_change: Whether to lock them until the transaction ends.
    """
    return await session.get_one(SystemSettings, 1, with_for_update=for_change or None)


async def describe_settings(session: AsyncSession, settings: SystemSettings) -> SettingsOut:
    """Return the settings as admins see them, with who changed them last."""
    editor = await session.scalar(select(User.display_name).where(User.id == settings.updated_by))
    values = {name: getattr(settings, name) for name in SettingsOut.model_fields}
    return SettingsOut.model_validate(values | {"updated_by": editor})
