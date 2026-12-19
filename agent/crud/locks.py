"""PostgreSQL advisory locks, each in its own namespace so their keys never collide."""

from uuid import UUID

from sqlalchemy import Connection, func, literal, select

DISPATCH_NAMESPACE = 1  # serialises dispatches of one task (§5.3)


def lock_dispatch(connection: Connection, task_id: UUID) -> None:
    """Wait for, then hold until commit, the lock that serialises dispatches of one task."""
    connection.execute(
        select(func.pg_advisory_xact_lock(literal(DISPATCH_NAMESPACE), func.hashtext(str(task_id))))
    )
