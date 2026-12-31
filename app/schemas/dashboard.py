from pydantic import BaseModel, Field

from app.schemas.audit import AuditLogRead, AuditUser
from app.schemas.evento import EventoRead


class DashboardEventCounts(BaseModel):
    total: int = Field(description="Todos os eventos, de qualquer status.")
    hoje: int
    semana: int = Field(description="Eventos desta semana, de segunda a domingo.")
    mes: int
    ano: int
    diurno: int = Field(description="Eventos com o período `Diurno`.")
    noturno: int = Field(description="Eventos com o período `Noturno`.")
    meus_eventos: int = Field(description="Eventos criados por esta conta.")


class DashboardSummary(BaseModel):
    eventos: DashboardEventCounts
    comunidades: int | None = Field(
        default=None, description="Total, ou `null` para quem não gerencia comunidades."
    )
    contribuintes: int | None = Field(
        default=None, description="Total, ou `null` para quem não gerencia contribuidores."
    )
    fotos: int | None = Field(default=None, description="Total, ou `null` para quem não gerencia a galeria.")
    usuarios: int | None = Field(
        default=None, description="Total, ou `null` para quem não gerencia usuários."
    )
    proximos_eventos: list[EventoRead] = Field(description="Os 5 próximos eventos publicados.")
    pendentes_revisao: list[EventoRead] = Field(
        description="Até 5 eventos em análise. Vazio para quem não revisa."
    )
    atividade_recente: list[AuditLogRead] = Field(
        description="As 5 últimas alterações. Vazio para quem não vê o histórico."
    )
    atividade_usuarios: list[AuditUser] = Field(
        description="Pessoas que aparecem no histórico. Vazio para quem não vê o histórico."
    )
