"""Reading and changing the system settings (spec 3, 4)."""

from sqlalchemy.ext.asyncio import AsyncSession

from models import SystemSettings


async def get_settings(session: AsyncSession, *, for_change: bool = False) -> SystemSettings:
    """Return the system settings.

    Args:
        session: The database session.
        for_change: Whether to lock them until the transaction ends.
    """
    # populate_existing: the settings may have changed while waiting for the lock.
    return await session.get_one(
        SystemSettings, 1, with_for_update=for_change or None, populate_existing=for_change
    )
