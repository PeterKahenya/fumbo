"""Which explorers see which extracted tables (architecture §6.3)."""

from uuid import UUID

from sqlalchemy import ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base, CreatedAt


class TableGrant(Base):
    """An explorer's access to a table that isn't open to all of them."""

    __tablename__ = "table_grants"
    __table_args__ = (Index("table_grants_table", "table_id"),)

    user_id: Mapped[UUID] = mapped_column(ForeignKey("management.users.id"), primary_key=True)
    table_id: Mapped[UUID] = mapped_column(
        ForeignKey("management.data_tables.id"), primary_key=True
    )
    granted_by: Mapped[UUID | None] = mapped_column(ForeignKey("management.users.id"))
    granted_at: Mapped[CreatedAt]
