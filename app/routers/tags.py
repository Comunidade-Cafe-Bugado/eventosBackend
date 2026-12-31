import uuid

from fastapi import APIRouter, Depends

from app.api.deps import get_evento_service, get_tag_service
from app.api.params import EventoId, TagId
from app.core.exceptions import ForbiddenError
from app.core.openapi import erros
from app.core.security import CurrentUser
from app.rbac.permissions import get_current_user_role, require_permission
from app.rbac.roles import Role
from app.schemas.tag import SetEventTagsRequest, TagCreate, TagRead, TagUpdate
from app.services.evento_service import EventoService
from app.services.tag_service import TagService

router = APIRouter(tags=["tags"])


@router.get("/tags", response_model=list[TagRead], summary="Lista as tags")
async def list_tags(service: TagService = Depends(get_tag_service)) -> list[TagRead]:
    """Em ordem alfabética."""
    tags = await service.get_tags()
    return [TagRead.model_validate(t) for t in tags]


@router.post(
    "/tags",
    response_model=TagRead,
    status_code=201,
    summary="Cria uma tag",
    responses=erros({409: "Já existe uma tag com este nome."}),
)
async def create_tag(
    data: TagCreate,
    _user=Depends(require_permission("canManageTags")),
    service: TagService = Depends(get_tag_service),
) -> TagRead:
    tag = await service.create_tag(data)
    return TagRead.model_validate(tag)


@router.put(
    "/tags/{tag_id}",
    response_model=TagRead,
    summary="Altera uma tag",
    responses=erros({404: "Tag não encontrada.", 409: "Já existe uma tag com este nome."}),
)
async def update_tag(
    tag_id: TagId,
    data: TagUpdate,
    _user=Depends(require_permission("canManageTags")),
    service: TagService = Depends(get_tag_service),
) -> TagRead:
    """Só muda os campos enviados."""
    tag = await service.update_tag(tag_id, data)
    return TagRead.model_validate(tag)


@router.delete(
    "/tags/{tag_id}", status_code=204, summary="Apaga uma tag", responses=erros({404: "Tag não encontrada."})
)
async def delete_tag(
    tag_id: TagId,
    _user=Depends(require_permission("canDeleteTags")),
    service: TagService = Depends(get_tag_service),
) -> None:
    """Ela também sai dos eventos que a usam."""
    await service.delete_tag(tag_id)


@router.get("/events/tags-map", summary="Lista as tags de todos os eventos")
async def get_all_event_tags(service: TagService = Depends(get_tag_service)) -> dict[str, list[TagRead]]:
    """Cada chave é o id de um evento, e o valor é a lista de tags dele. Eventos sem tag não aparecem. A
    resposta é grande: para um evento só, use `GET /events/{event_id}/tags`.
    """
    mapping = await service.get_all_event_tags()
    return {str(evento_id): [TagRead.model_validate(t) for t in tags] for evento_id, tags in mapping.items()}


@router.get("/events/{event_id}/tags", response_model=list[TagRead], summary="Lista as tags de um evento")
async def get_event_tags(event_id: EventoId, service: TagService = Depends(get_tag_service)) -> list[TagRead]:
    """Devolve uma lista vazia se o evento não tiver tags ou não existir."""
    tags = await service.get_event_tags(event_id)
    return [TagRead.model_validate(t) for t in tags]


@router.put(
    "/events/{event_id}/tags",
    response_model=list[TagRead],
    summary="Define as tags de um evento",
    responses=erros({403: "O evento é de outra conta.", 404: "Evento não encontrado."}),
)
async def set_event_tags(
    event_id: EventoId,
    data: SetEventTagsRequest,
    current_user: CurrentUser = Depends(require_permission("canCreateEvents")),
    current_role: Role = Depends(get_current_user_role),
    service: TagService = Depends(get_tag_service),
    evento_service: EventoService = Depends(get_evento_service),
) -> list[TagRead]:
    """Substitui todas as tags do evento pelas enviadas. Uma lista vazia remove todas. O `participante` só
    altera eventos próprios.
    """
    if current_role == Role.PARTICIPANTE:
        evento = await evento_service.get_event_by_id(event_id)
        if evento.created_by != uuid.UUID(current_user.id):
            raise ForbiddenError("Permissao insuficiente para esta acao")

    tags = await service.set_event_tags(event_id, data.tag_ids)
    return [TagRead.model_validate(t) for t in tags]
