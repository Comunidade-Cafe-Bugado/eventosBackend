import re
import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.utils.event_date import parse_event_date

Periodo = Literal["Matinal", "Diurno", "Vespertino", "Noturno"]
EventoStatus = Literal["rascunho", "publicado", "arquivado", "em_analise", "recusado"]
EventoDateFilter = Literal["upcoming", "past"]

_STATUS = (
    "`rascunho`, `em_analise` (espera revisão), `publicado` (aparece no site), `recusado` ou `arquivado`."
)

_DATA_EVENTO_RE = re.compile(r"^\d{2}/\d{2}/\d{4}$")
_DATA_EVENTO_GRAVACAO_RE = re.compile(r"[0-9]{2}/[0-9]{2}/[0-9]{4}")


def _valida_data_para_gravar(value: str) -> str:
    """Regras de quem cria ou edita. Ficam fora do EventoBase porque ele tambem e usado na
    leitura, e um evento antigo com data ruim precisa continuar abrindo."""
    if not _DATA_EVENTO_GRAVACAO_RE.fullmatch(value):
        raise ValueError("data_evento deve estar no formato DD/MM/YYYY")
    event_date = parse_event_date(value)
    if event_date is None:
        raise ValueError("data_evento não existe no calendário")
    if event_date < date.today():
        raise ValueError("data_evento não pode ser uma data no passado")
    return value


class EventoBase(BaseModel):
    nome: str = Field(
        description="Não pode repetir o de outro evento. O `slug` é gerado a partir dele.",
        examples=["Meetup de Python"],
    )
    descricao: str | None = None
    data_evento: str = Field(
        description="Formato DD/MM/AAAA. Ao gravar, não pode ser no passado.", examples=["20/08/2030"]
    )
    horario: str = Field(description="Horário de início.", examples=["19:00"])
    dia_semana: str = Field(description="Dia da semana do evento.", examples=["Terça-feira"])
    periodo: Periodo | None = None
    link: str = Field(description="Página do evento ou da inscrição.")
    imagem: str | None = Field(
        default=None,
        description="Endereço da imagem. Para enviar um arquivo, use `POST /events/{event_id}/image`.",
    )
    modalidade: str | None = None
    endereco: str | None = None
    cidade: str | None = None
    estado: str | None = None
    status: EventoStatus = Field(
        default="publicado",
        description=_STATUS,
    )

    @field_validator("data_evento")
    @classmethod
    def validate_data_evento(cls, value: str) -> str:
        if not _DATA_EVENTO_RE.match(value):
            raise ValueError("data_evento deve estar no formato DD/MM/YYYY")
        return value


class EventoCreate(EventoBase):
    periodo: Periodo

    @field_validator("data_evento")
    @classmethod
    def validate_data_evento_para_gravar(cls, value: str) -> str:
        return _valida_data_para_gravar(value)


class EventoUpdate(BaseModel):
    nome: str | None = Field(
        default=None,
        description="Não pode repetir o de outro evento. O `slug` é gerado a partir dele.",
        examples=["Meetup de Python"],
    )
    descricao: str | None = None
    data_evento: str | None = Field(
        default=None, description="Formato DD/MM/AAAA. Não pode ser no passado.", examples=["20/08/2030"]
    )
    horario: str | None = Field(default=None, description="Horário de início.", examples=["19:00"])
    dia_semana: str | None = Field(
        default=None, description="Dia da semana do evento.", examples=["Terça-feira"]
    )
    periodo: Periodo | None = None
    link: str | None = Field(default=None, description="Página do evento ou da inscrição.")
    imagem: str | None = Field(
        default=None,
        description="Endereço da imagem. Para enviar um arquivo, use `POST /events/{event_id}/image`.",
    )
    modalidade: str | None = None
    endereco: str | None = None
    cidade: str | None = None
    estado: str | None = None
    status: EventoStatus | None = Field(
        default=None,
        description=_STATUS,
    )

    @field_validator("periodo")
    @classmethod
    def validate_periodo(cls, value: Periodo | None) -> Periodo:
        # Vale so quando o campo e enviado: deixar de fora mantem o periodo atual.
        if value is None:
            raise ValueError("periodo não pode ficar vazio")
        return value

    @field_validator("data_evento")
    @classmethod
    def validate_data_evento(cls, value: str | None) -> str | None:
        return value if value is None else _valida_data_para_gravar(value)


class EventoRead(EventoBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slug: str = Field(description="Nome do evento no endereço da página.", examples=["meetup-de-python"])
    created_by: uuid.UUID | None = Field(default=None, description="Conta que criou o evento.")
    motivo_recusa: str | None = Field(default=None, description="Preenchido quando o evento foi recusado.")
    created_at: datetime
    updated_at: datetime


class EventoRejectRequest(BaseModel):
    motivo: str = Field(..., min_length=10, max_length=500)

    @field_validator("motivo")
    @classmethod
    def validate_motivo(cls, value: str) -> str:
        trimmed = value.strip()
        if len(trimmed) < 10:
            raise ValueError("motivo deve ter ao menos 10 caracteres")
        return trimmed


class EventoPage(BaseModel):
    items: list[EventoRead]
    total: int = Field(description="Quantos eventos existem com esses filtros, somando todas as páginas.")
    page: int
    page_size: int


class EventoWithTags(EventoRead):
    tags: list["TagRead"] = []


class EventoStats(BaseModel):
    total: int
    publicados: int
    rascunhos: int
    noturno: int = Field(description="Eventos com o período `Noturno`.")
    diurno: int = Field(description="Eventos com o período `Diurno`.")


class EventoPublicStats(BaseModel):
    total_publicados: int
    noturno: int = Field(description="Eventos com o período `Noturno`.")
    diurno: int = Field(description="Eventos com o período `Diurno`.")


class DiaSemanaCount(BaseModel):
    dia_semana: str
    total: int
    percentual: float = Field(description="Parte do total de eventos, de 0 a 100.")


class PeriodoCount(BaseModel):
    periodo: str
    total: int


class ModalidadeCount(BaseModel):
    modalidade: str
    total: int


class CidadeCount(BaseModel):
    cidade: str
    estado: str | None
    total: int


class StatusCount(BaseModel):
    status: str
    total: int


class TagCount(BaseModel):
    tag_id: uuid.UUID
    nome: str
    cor: str = Field(description="Cor em hexadecimal.", examples=["#2563eb"])
    total: int


class MonthlyCount(BaseModel):
    ano_mes: str = Field(description="Ano e mês do evento.")
    total: int


class EventoMetrics(BaseModel):
    total_eventos: int
    media_eventos_por_semana: float = Field(
        description="Total dividido pelas semanas entre o primeiro e o último evento."
    )
    por_dia_semana: list[DiaSemanaCount]
    por_periodo: list[PeriodoCount]
    por_modalidade: list[ModalidadeCount]
    por_cidade: list[CidadeCount]
    por_status: list[StatusCount]
    top_tags: list[TagCount]
    evolucao_mensal: list[MonthlyCount]


from app.schemas.tag import TagRead  # noqa: E402

EventoWithTags.model_rebuild()
