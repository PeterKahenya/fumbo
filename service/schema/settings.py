"""The system settings."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field

from models.settings import TableVisibility
from schema.base import Change

MIN_WATCH_INTERVAL_SECONDS = 15  # beat looks whether a scan is due this often
MAX_WATCH_INTERVAL_SECONDS = 24 * 60 * 60
MAX_APPROVAL_TIMEOUT_MINUTES = 7 * 24 * 60


class SettingsOut(BaseModel):
    """The system settings, as admins see them."""

    is_setup_complete: bool
    setup_completed_at: datetime | None
    self_signup_enabled: bool
    watch_interval_seconds: int
    approval_timeout_minutes: int
    email_on_approval_needed: bool
    email_on_run_failed: bool
    email_on_approval_timeout: bool
    email_on_unhandled_file: bool
    new_table_visibility: TableVisibility
    home_dashboard_id: UUID | None
    updated_by: str | None
    """The name of the admin who changed them last."""
    updated_at: datetime


class SettingsChange(Change):
    """The settings to change. Only the superuser can change `self_signup_enabled`."""

    CAN_BE_EMPTIED = frozenset({"home_dashboard_id"})

    self_signup_enabled: bool | None = None
    watch_interval_seconds: (
        Annotated[int, Field(ge=MIN_WATCH_INTERVAL_SECONDS, le=MAX_WATCH_INTERVAL_SECONDS)] | None
    ) = None
    approval_timeout_minutes: (
        Annotated[int, Field(ge=1, le=MAX_APPROVAL_TIMEOUT_MINUTES)] | None
    ) = None
    email_on_approval_needed: bool | None = None
    email_on_run_failed: bool | None = None
    email_on_approval_timeout: bool | None = None
    email_on_unhandled_file: bool | None = None
    new_table_visibility: TableVisibility | None = None
    home_dashboard_id: UUID | None = None
    """A shared dashboard; null for none."""
