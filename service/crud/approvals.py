"""Approvals: what waits for an admin (architecture §5.7)."""

from uuid import UUID

from sqlalchemy import func, update
from sqlalchemy.ext.asyncio import AsyncSession

from models import Approval, Operation


async def cancel_approval(session: AsyncSession, run_id: UUID) -> None:
    """Close a run's open approval, if it has one, dropping what nobody decided yet."""
    approval_id = await session.scalar(
        update(Approval)
        .where(Approval.run_id == run_id, Approval.status == "pending")
        .values(status="cancelled", resolved_at=func.now())
        .returning(Approval.id)
    )
    if approval_id is not None:
        await session.execute(
            update(Operation)
            .where(Operation.approval_id == approval_id, Operation.status == "proposed")
            .values(status="cancelled")
        )
