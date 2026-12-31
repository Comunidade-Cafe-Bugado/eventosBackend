import uuid
from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Computed, Date, DateTime, Index, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.evento_tag import EventoTag


class Evento(Base):
    __tablename__ = "eventos"
    __table_args__ = (
        CheckConstraint(
            "periodo IN ('Matinal','Diurno','Vespertino','Noturno')",
            name="eventos_periodo_check",
        ),
        CheckConstraint(
            "status IN ('rascunho','publicado','arquivado','em_analise','recusado')",
            name="ck_eventos_status",
        ),
        UniqueConstraint("slug", name="eventos_slug_unique"),
        Index("idx_eventos_data", "data_evento"),
        Index("ix_eventos_status_data_evento", "status", "data_evento"),
        Index("ix_eventos_status_data_evento_date", "status", "data_evento_date"),
        # Repetido no banco: igual ao idx_eventos_created_by.
        Index("ix_eventos_created_by", "created_by"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    nome: Mapped[str] = mapped_column(Text, nullable=False)
    slug: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    descricao: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_evento: Mapped[str] = mapped_column(Text, nullable=False)
    # Calculada pelo banco a partir de data_evento: a API nunca grava nela.
    data_evento_date: Mapped[date | None] = mapped_column(
        Date,
        Computed(
            "CASE WHEN data_evento ~ '^[0-9]{2}/[0-9]{2}/[0-9]{4}$' "
            "THEN make_date(substr(data_evento, 7, 4)::int, substr(data_evento, 4, 2)::int, "
            "substr(data_evento, 1, 2)::int) END",
            persisted=True,
        ),
        nullable=True,
    )
    horario: Mapped[str] = mapped_column(Text, nullable=False)
    dia_semana: Mapped[str] = mapped_column(Text, nullable=False)
    periodo: Mapped[str] = mapped_column(Text, nullable=False)
    link: Mapped[str] = mapped_column(Text, nullable=False)
    imagem: Mapped[str | None] = mapped_column(Text, nullable=True)
    modalidade: Mapped[str | None] = mapped_column(Text, nullable=True)
    endereco: Mapped[str | None] = mapped_column(Text, nullable=True)
    cidade: Mapped[str | None] = mapped_column(Text, nullable=True)
    estado: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=True, default="publicado", index=True)
    motivo_recusa: Mapped[str | None] = mapped_column(Text, nullable=True)
    # FK para auth.users(id) (tabela do Supabase Auth; a constraint existe so no banco)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=True, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=True, server_default=func.now(), onupdate=func.now()
    )

    evento_tags: Mapped[list["EventoTag"]] = relationship(
        back_populates="evento", cascade="all, delete-orphan"
    )
