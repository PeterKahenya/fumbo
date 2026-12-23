"""The change journal: what each run changed, and how to undo it (architecture §4.2)."""

from typing import Any, Literal
from uuid import UUID

from sqlalchemy import BigInteger, ForeignKey, Identity, Index, text
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base, CreatedAt, pg_enum

type RowChangeKind = Literal["update", "delete"]


class SchemaChange(Base):
    """A change to a table's structure."""

    __tablename__ = "schema_changes"
    __table_args__ = (
        Index("schema_changes_run", "run_id"),
        Index("schema_changes_table", "table_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("management.runs.id"))
    operation_id: Mapped[UUID | None] = mapped_column(ForeignKey("management.operations.id"))
    table_id: Mapped[UUID] = mapped_column(ForeignKey("management.data_tables.id"))
    column_id: Mapped[UUID | None] = mapped_column(ForeignKey("management.data_columns.id"))
    change: Mapped[str]
    patch: Mapped[list[Any]]
    inverse_patch: Mapped[list[Any]]
    ddl: Mapped[str]
    inverse_ddl: Mapped[str]
    archive_ref: Mapped[str | None]
    applied_at: Mapped[CreatedAt]
    reverted_by: Mapped[UUID | None] = mapped_column(ForeignKey("management.rollbacks.id"))


class RowChange(Base):
    """An update or delete of one stored row, with what it held before."""

    __tablename__ = "row_changes"
    __table_args__ = (
        Index("row_changes_table_row", "table_id", "row_id"),
        Index("row_changes_run", "run_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    run_id: Mapped[UUID] = mapped_column(ForeignKey("management.runs.id"))
    operation_id: Mapped[UUID | None] = mapped_column(ForeignKey("management.operations.id"))
    table_id: Mapped[UUID] = mapped_column(ForeignKey("management.data_tables.id"))
    row_id: Mapped[int] = mapped_column(BigInteger)
    kind: Mapped[RowChangeKind] = mapped_column(pg_enum(RowChangeKind, "row_change_kind"))
    is_revision: Mapped[bool] = mapped_column(server_default=text("false"))
    source_section: Mapped[int | None]
    before: Mapped[dict[str, Any]]
    after: Mapped[dict[str, Any] | None]
    changed_at: Mapped[CreatedAt]
    reverted_by: Mapped[UUID | None] = mapped_column(ForeignKey("management.rollbacks.id"))
