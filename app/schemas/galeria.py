import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class GaleriaFotoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    album_id: uuid.UUID
    url: str
    storage_path: str | None = Field(
        default=None, description="Caminho do arquivo no Storage. Vazio para fotos incluídas por endereço."
    )
    legenda: str | None = None
    ordem: int = Field(description="Posição no álbum, da menor para a maior.")
    uploaded_by: uuid.UUID | None = None
    created_at: datetime


class GaleriaAlbumCreate(BaseModel):
    evento_id: uuid.UUID | None = None
    comunidade_id: uuid.UUID | None = None


class GaleriaAlbumUpdate(BaseModel):
    evento_id: uuid.UUID | None = None
    comunidade_id: uuid.UUID | None = None


class GaleriaAlbumRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    evento_id: uuid.UUID | None = None
    comunidade_id: uuid.UUID | None = None
    created_by: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime
    fotos: list[GaleriaFotoRead] = []


class GaleriaFotoUrlCreate(BaseModel):
    url: str = Field(description="Endereço público da foto.")
    legenda: str | None = None
    ordem: int = Field(default=0, description="Posição no álbum, da menor para a maior.")


class GaleriaFotoUpdate(BaseModel):
    legenda: str | None = Field(default=None, description="Nova legenda. `null` mantém a atual.")


class GaleriaFotoPublicRead(BaseModel):
    id: uuid.UUID
    url: str
    legenda: str | None = None
    ordem: int = Field(description="Posição no álbum, da menor para a maior.")
    uploaded_by_nome: str | None = Field(default=None, description="Nome de quem enviou a foto.")
    created_at: datetime


class GaleriaAlbumPublicRead(BaseModel):
    id: uuid.UUID
    evento_nome: str | None = None
    evento_data: str | None = Field(
        default=None, description="Data do evento, no formato DD/MM/AAAA.", examples=["20/08/2030"]
    )
    comunidade_nome: str | None = None
    created_by_nome: str | None = Field(default=None, description="Nome de quem criou o álbum.")
    created_at: datetime
    fotos: list[GaleriaFotoPublicRead] = []
