import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.evento_tag import EventoTag


class Tag(Base):
    __tablename__ = "tags"
    __table_args__ = (UniqueConstraint("nome"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    nome: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    cor: Mapped[str] = mapped_column(Text, nullable=True, default="#2563eb")
    # FK para auth.users(id) (tabela do Supabase Auth; a constraint existe so no banco)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=True, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=True, server_default=func.now(), onupdate=func.now()
    )

    evento_tags: Mapped[list["EventoTag"]] = relationship(back_populates="tag", cascade="all, delete-orphan")
