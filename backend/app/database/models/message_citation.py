from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.models.base import Base

if TYPE_CHECKING:
    from app.database.models.chat_message import ChatMessage
    from app.database.models.document_chunk import DocumentChunk


class MessageCitation(Base):
    __tablename__ = "message_citations"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('DOC', 'SQL', 'LOG', 'EMAIL', 'SLACK')",
            name="ck_message_citations_source_type",
        ),
        UniqueConstraint(
            "message_id", "position", name="uq_message_citations_position"
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    message_id: Mapped[UUID] = mapped_column(
        ForeignKey("chat_messages.id", ondelete="CASCADE")
    )
    document_chunk_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("document_chunks.id", ondelete="SET NULL")
    )
    position: Mapped[int] = mapped_column(Integer)
    source_type: Mapped[str] = mapped_column(String(10))
    source_ref: Mapped[str] = mapped_column(String(512))
    verbatim_excerpt: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    message: Mapped[ChatMessage] = relationship(back_populates="citations")
    document_chunk: Mapped[DocumentChunk | None] = relationship(
        back_populates="citations"
    )

    @property
    def citation_id(self) -> str:
        return f"[{self.source_type}: {self.source_ref}]"
