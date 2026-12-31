import uuid

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.params import AlbumId, FotoId
from app.core.openapi import erros
from app.core.security import CurrentUser
from app.db.session import get_db
from app.rbac.permissions import require_permission
from app.schemas.galeria import (
    GaleriaAlbumCreate,
    GaleriaAlbumPublicRead,
    GaleriaAlbumRead,
    GaleriaAlbumUpdate,
    GaleriaFotoRead,
    GaleriaFotoUpdate,
    GaleriaFotoUrlCreate,
)
from app.services.galeria_service import GaleriaService

router = APIRouter(prefix="/gallery", tags=["gallery"])


@router.get("/albums", response_model=list[GaleriaAlbumRead], summary="Lista os álbuns com as fotos")
async def list_albums(db: AsyncSession = Depends(get_db)) -> list[GaleriaAlbumRead]:
    """Traz os ids do evento, da comunidade e de quem criou. Para exibir nomes, use `GET
    /gallery/albums/public`.
    """
    service = GaleriaService(db)
    albums = await service.get_albums()
    return [GaleriaAlbumRead.model_validate(a) for a in albums]


@router.get(
    "/albums/public", response_model=list[GaleriaAlbumPublicRead], summary="Lista os álbuns com os nomes"
)
async def list_albums_public(db: AsyncSession = Depends(get_db)) -> list[GaleriaAlbumPublicRead]:
    """Traz os nomes do evento, da comunidade e de quem enviou, com as fotos já em ordem."""
    service = GaleriaService(db)
    return await service.get_public_albums()


@router.post("/albums", response_model=GaleriaAlbumRead, status_code=201, summary="Cria um álbum")
async def create_album(
    data: GaleriaAlbumCreate,
    current_user: CurrentUser = Depends(require_permission("canManageGaleria")),
    db: AsyncSession = Depends(get_db),
) -> GaleriaAlbumRead:
    """Cada evento pode ter no máximo um álbum."""
    service = GaleriaService(db)
    album = await service.create_album(data, created_by=uuid.UUID(current_user.id))
    return GaleriaAlbumRead.model_validate(album)


@router.put(
    "/albums/{album_id}",
    response_model=GaleriaAlbumRead,
    summary="Altera o evento ou a comunidade de um álbum",
    responses=erros({404: "Álbum não encontrado."}),
)
async def update_album(
    album_id: AlbumId,
    data: GaleriaAlbumUpdate,
    _user=Depends(require_permission("canManageGaleria")),
    db: AsyncSession = Depends(get_db),
) -> GaleriaAlbumRead:
    """Só muda os campos enviados."""
    service = GaleriaService(db)
    album = await service.update_album(album_id, data)
    return GaleriaAlbumRead.model_validate(album)


@router.delete(
    "/albums/{album_id}",
    status_code=204,
    summary="Apaga um álbum e suas fotos",
    responses=erros({404: "Álbum não encontrado."}),
)
async def delete_album(
    album_id: AlbumId,
    _user=Depends(require_permission("canManageGaleria")),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Não tem volta: os arquivos enviados também são apagados."""
    service = GaleriaService(db)
    await service.delete_album(album_id)


@router.post(
    "/albums/{album_id}/photos",
    response_model=GaleriaFotoRead,
    status_code=201,
    summary="Envia uma foto para um álbum",
    responses=erros({404: "Álbum não encontrado."}),
)
async def upload_photo(
    album_id: AlbumId,
    file: UploadFile = File(description="Arquivo da foto."),
    legenda: str | None = Query(default=None, description="Texto que acompanha a foto."),
    ordem: int = Query(default=0, description="Posição da foto no álbum, da menor para a maior."),
    current_user: CurrentUser = Depends(require_permission("canManageGaleria")),
    db: AsyncSession = Depends(get_db),
) -> GaleriaFotoRead:
    """Imagens são reduzidas para até 1600 px e convertidas para WebP quando isso diminui o arquivo."""
    service = GaleriaService(db)
    content = await file.read()
    foto = await service.upload_foto(
        album_id,
        file.filename or "foto",
        content,
        file.content_type,
        legenda,
        ordem,
        uploaded_by=uuid.UUID(current_user.id),
    )
    return GaleriaFotoRead.model_validate(foto)


@router.post(
    "/albums/{album_id}/photos/url",
    response_model=GaleriaFotoRead,
    status_code=201,
    summary="Inclui em um álbum uma foto que já está na internet",
    responses=erros({404: "Álbum não encontrado."}),
)
async def add_photo_by_url(
    album_id: AlbumId,
    data: GaleriaFotoUrlCreate,
    current_user: CurrentUser = Depends(require_permission("canManageGaleria")),
    db: AsyncSession = Depends(get_db),
) -> GaleriaFotoRead:
    """Guarda só o endereço: a foto não é copiada."""
    service = GaleriaService(db)
    foto = await service.add_foto_by_url(album_id, data, uploaded_by=uuid.UUID(current_user.id))
    return GaleriaFotoRead.model_validate(foto)


@router.put(
    "/photos/{photo_id}",
    response_model=GaleriaFotoRead,
    summary="Altera a legenda de uma foto",
    responses=erros({404: "Foto não encontrada."}),
)
async def update_photo_legenda(
    photo_id: FotoId,
    data: GaleriaFotoUpdate,
    _user=Depends(require_permission("canManageGaleria")),
    db: AsyncSession = Depends(get_db),
) -> GaleriaFotoRead:
    service = GaleriaService(db)
    foto = await service.update_foto_legenda(photo_id, data)
    return GaleriaFotoRead.model_validate(foto)


@router.delete(
    "/photos/{photo_id}",
    status_code=204,
    summary="Apaga uma foto",
    responses=erros({404: "Foto não encontrada."}),
)
async def delete_photo(
    photo_id: FotoId,
    _user=Depends(require_permission("canManageGaleria")),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Não tem volta: o arquivo enviado também é apagado."""
    service = GaleriaService(db)
    await service.delete_foto(photo_id)
