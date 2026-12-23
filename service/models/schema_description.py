"""The schema description: what each extracted table and column is called and means (§4.4)."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import ForeignKey, Index, text
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base, CreatedAt, NewId, UpdatedAt, pg_enum
from models.settings import TableVisibility


class DataTable(Base):
    """An extracted table. A removed one keeps its row."""

    __tablename__ = "data_tables"
    __table_args__ = (
        Index(
            "data_tables_name_unique",
            "name",
            unique=True,
            postgresql_where=text("removed_at IS NULL"),
        ),
        Index("data_tables_search", "search_vector", postgresql_using="gin"),
    )

    id: Mapped[NewId]
    name: Mapped[str]
    """Its name in the `data` schema, which the interface never shows."""
    title: Mapped[str]
    description: Mapped[str]
    visibility: Mapped[TableVisibility] = mapped_column(
        pg_enum(TableVisibility, "table_visibility")
    )
    search_vector: Mapped[Any | None] = mapped_column(TSVECTOR)
    suggested_layout: Mapped[dict[str, Any] | None]
    suggested_layout_at: Mapped[datetime | None]
    created_by_run_id: Mapped[UUID | None] = mapped_column(ForeignKey("management.runs.id"))
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]
    removed_at: Mapped[datetime | None]


class DataColumn(Base):
    """A column of an extracted table. A removed one keeps its row."""

    __tablename__ = "data_columns"
    __table_args__ = (
        Index(
            "data_columns_name_unique",
            "table_id",
            "name",
            unique=True,
            postgresql_where=text("removed_at IS NULL"),
        ),
    )

    id: Mapped[NewId]
    table_id: Mapped[UUID] = mapped_column(ForeignKey("management.data_tables.id"))
    name: Mapped[str]
    title: Mapped[str]
    description: Mapped[str]
    json_type: Mapped[str]
    format: Mapped[str | None]
    sql_type: Mapped[str]
    nullable: Mapped[bool]
    is_primary_key: Mapped[bool]
    references_column_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("management.data_columns.id")
    )
    ordinal: Mapped[int]
    created_by_run_id: Mapped[UUID | None] = mapped_column(ForeignKey("management.runs.id"))
    removed_at: Mapped[datetime | None]
