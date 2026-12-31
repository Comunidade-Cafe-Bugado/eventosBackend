import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

AuditAction = Literal["INSERT", "UPDATE", "DELETE"]


class AuditLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID | None = Field(
        default=None, description="Conta que fez a alteração. Vazio se ela não foi identificada."
    )
    action: AuditAction = Field(description="O que foi feito: criação, alteração ou exclusão.")
    entity: str = Field(description="Tabela alterada.", examples=["eventos"])
    entity_id: str | None = Field(default=None, description="Id do registro alterado.")
    changes: dict[str, Any] | None = Field(default=None, description="Dados da alteração.")
    created_at: datetime


class AuditLogPage(BaseModel):
    items: list[AuditLogRead]
    total: int = Field(description="Quantos registros existem, somando todas as páginas.")
    page: int
    page_size: int


class AuditUser(BaseModel):
    user_id: uuid.UUID
    nome: str | None = None
    sobrenome: str | None = None
    email: str | None = None
