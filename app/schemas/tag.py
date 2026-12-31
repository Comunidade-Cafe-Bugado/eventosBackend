import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class TagBase(BaseModel):
    nome: str
    cor: str = Field(default="#2563eb", description="Cor em hexadecimal.")


class TagCreate(TagBase):
    pass


class TagUpdate(BaseModel):
    nome: str | None = None
    cor: str | None = Field(default=None, description="Cor em hexadecimal.", examples=["#2563eb"])


class TagRead(TagBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class SetEventTagsRequest(BaseModel):
    tag_ids: list[uuid.UUID] = Field(
        description="Todas as tags que o evento deve ter. As que ficarem de fora são removidas."
    )
