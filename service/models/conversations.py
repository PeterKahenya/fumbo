"""Questions people ask Fumbo, and its answers (spec 14)."""

from typing import Any, Literal
from uuid import UUID

from sqlalchemy import ForeignKey, Index, text
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base, CreatedAt, NewId, UpdatedAt, pg_enum

type MessageRole = Literal["user", "assistant"]


class Conversation(Base):
    """Questions that follow on from each other. Only whoever asked them sees them."""

    __tablename__ = "conversations"
    __table_args__ = (Index("conversations_user", "user_id", "updated_at"),)

    id: Mapped[NewId]
    user_id: Mapped[UUID] = mapped_column(ForeignKey("management.users.id"))
    title: Mapped[str] = mapped_column(server_default=text("''"))
    """The first question. Empty until it's asked."""
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]
    """When something was last said."""


class Message(Base):
    """A question, or the answer to one."""

    __tablename__ = "messages"
    __table_args__ = (Index("messages_conversation", "conversation_id"),)

    id: Mapped[NewId]
    conversation_id: Mapped[UUID] = mapped_column(
        ForeignKey("management.conversations.id", ondelete="CASCADE")
    )
    role: Mapped[MessageRole] = mapped_column(pg_enum(MessageRole, "message_role"))
    parts: Mapped[list[Any]]
    """What it's made of (`schema/conversations.py`)."""
    created_at: Mapped[CreatedAt]


class MessageTable(Base):
    """A table a part of an answer draws on. Whoever can't see all of them doesn't see it."""

    __tablename__ = "message_tables"

    message_id: Mapped[UUID] = mapped_column(
        ForeignKey("management.messages.id", ondelete="CASCADE"), primary_key=True
    )
    part: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    """Which part, counted from 0."""
    table_id: Mapped[UUID] = mapped_column(
        ForeignKey("management.data_tables.id"), primary_key=True
    )
