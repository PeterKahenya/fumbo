"""People who can sign in."""

from datetime import datetime
from typing import Literal

from sqlalchemy import CheckConstraint, ColumnElement, Index, func, text
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base, CreatedAt, NewId, UpdatedAt, pg_enum

type UserRole = Literal["superuser", "admin", "explorer"]


class User(Base):
    """Someone who can sign in. There is exactly one superuser."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("email = lower(email)", name="email_check"),
        Index(
            "users_one_superuser", "role", unique=True, postgresql_where=text("role = 'superuser'")
        ),
    )

    id: Mapped[NewId]
    email: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str | None]
    """Empty for the first superuser, until they give one."""
    password_hash: Mapped[str]
    role: Mapped[UserRole] = mapped_column(
        pg_enum(UserRole, "user_role"), server_default="explorer"
    )
    is_active: Mapped[bool] = mapped_column(server_default=text("true"))
    must_change_password: Mapped[bool] = mapped_column(server_default=text("false"))
    session_version: Mapped[int] = mapped_column(server_default=text("1"))
    """In every session token. Raising it signs the user out everywhere."""
    last_login_at: Mapped[datetime | None]
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]

    @hybrid_property
    def display_name(self) -> str:
        """What to call them: their name, or their email until they have one."""
        return self.name or self.email

    @display_name.inplace.expression
    @classmethod
    def _display_name_in_sql(cls) -> ColumnElement[str]:
        return func.coalesce(cls.name, cls.email)
