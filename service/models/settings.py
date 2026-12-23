"""The system settings: a single row."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, SmallInteger, text
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base, UpdatedAt, pg_enum

type TableVisibility = Literal["all", "granted"]


class SystemSettings(Base):
    """What admins configure. The migration inserts the only row, and nothing adds another."""

    __tablename__ = "system_settings"
    __table_args__ = (CheckConstraint("id = 1", name="id_check"),)

    id: Mapped[int] = mapped_column(
        SmallInteger, primary_key=True, autoincrement=False, server_default=text("1")
    )
    is_setup_complete: Mapped[bool] = mapped_column(server_default=text("false"))
    setup_completed_at: Mapped[datetime | None]
    self_signup_enabled: Mapped[bool] = mapped_column(server_default=text("false"))
    watch_interval_seconds: Mapped[int] = mapped_column(server_default=text("60"))
    approval_timeout_minutes: Mapped[int] = mapped_column(server_default=text("60"))
    email_on_approval_needed: Mapped[bool] = mapped_column(server_default=text("true"))
    email_on_run_failed: Mapped[bool] = mapped_column(server_default=text("true"))
    email_on_approval_timeout: Mapped[bool] = mapped_column(server_default=text("true"))
    email_on_unhandled_file: Mapped[bool] = mapped_column(server_default=text("true"))
    new_table_visibility: Mapped[TableVisibility] = mapped_column(
        pg_enum(TableVisibility, "table_visibility"), server_default="granted"
    )
    home_dashboard_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("management.dashboards.id", ondelete="SET NULL")
    )
    """A shared dashboard, whose figures lead Home."""
    updated_by: Mapped[UUID | None] = mapped_column(ForeignKey("management.users.id"))
    updated_at: Mapped[UpdatedAt]
