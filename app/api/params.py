"""Parametros que se repetem nas rotas, com a descricao que aparece no Swagger."""

import uuid
from typing import Annotated

from fastapi import Path, Query

EventoId = Annotated[uuid.UUID, Path(description="Id do evento.")]
TagId = Annotated[uuid.UUID, Path(description="Id da tag.")]
ComunidadeId = Annotated[uuid.UUID, Path(description="Id da comunidade.")]
AlbumId = Annotated[uuid.UUID, Path(description="Id do álbum.")]
FotoId = Annotated[uuid.UUID, Path(description="Id da foto.")]
ContribuidorId = Annotated[uuid.UUID, Path(description="Id do contribuidor.")]
UsuarioId = Annotated[uuid.UUID, Path(description="Id da conta que terá o papel alterado.")]

Repositorio = Annotated[
    str | None,
    Query(
        description="Repositório da comunidade. Sem ele, usa o do site de eventos.",
        examples=["Comunidade-Cafe-Bugado/eventosBackend"],
    ),
]
Quantidade = Annotated[int, Query(ge=1, le=30, description="Quantos itens trazer.")]
