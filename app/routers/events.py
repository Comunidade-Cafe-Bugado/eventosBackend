import uuid
from datetime import date

import structlog
from fastapi import APIRouter, Depends, File, Path, Query, UploadFile
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.params import EventoId
from app.core.exceptions import ForbiddenError, NotFoundError
from app.core.openapi import erros
from app.core.security import CurrentUser, get_optional_user
from app.db.session import get_db
from app.models.evento import Evento
from app.rbac.permissions import get_current_user_role, get_user_role, require_permission, require_role
from app.rbac.roles import Role
from app.schemas.evento import (
    EventoCreate,
    EventoDateFilter,
    EventoMetrics,
    EventoPage,
    EventoPublicStats,
    EventoRead,
    EventoRejectRequest,
    EventoStats,
    EventoStatus,
    EventoUpdate,
    EventoWithTags,
)
from app.services.evento_service import EventoService

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/events", tags=["events"])

REVIEW_ROLES = {Role.SUPER_ADMIN, Role.ADMIN}
# Mostra o cadeado no Swagger sem exigir o login.
LOGIN_OPCIONAL: dict[str, list[dict[str, list[str]]]] = {"security": [{}, {"HTTPBearer": []}]}


def _serialize_events(eventos: list[Evento]) -> list[EventoRead]:
    result = []
    for evento in eventos:
        try:
            result.append(EventoRead.model_validate(evento))
        except ValidationError:
            logger.warning("evento.invalido_ignorado", evento_id=str(evento.id))
    return result


def _is_event_owner(evento: Evento, current_user: CurrentUser | None) -> bool:
    return current_user is not None and evento.created_by == uuid.UUID(current_user.id)


def _can_view_event(
    evento: Evento,
    current_user: CurrentUser | None,
    current_role: Role | None,
) -> bool:
    if evento.status == "publicado":
        return True

    if current_role in REVIEW_ROLES:
        return True

    return _is_event_owner(evento, current_user)


async def _get_optional_role(
    current_user: CurrentUser | None,
    db: AsyncSession,
) -> Role | None:
    if current_user is None:
        return None
    return await get_user_role(current_user.id, db)


async def _ensure_participant_owns_event(
    event_id: uuid.UUID,
    current_user: CurrentUser,
    current_role: Role,
    db: AsyncSession,
) -> None:
    if current_role != Role.PARTICIPANTE:
        return

    service = EventoService(db)
    evento = await service.get_event_by_id(event_id)
    if not _is_event_owner(evento, current_user):
        raise ForbiddenError("Permissao insuficiente para esta acao")


@router.get("", response_model=EventoPage | list[EventoRead], summary="Lista os eventos do painel")
async def list_events(
    limit: int | None = Query(default=None, description="Quantos eventos trazer, na lista simples."),
    offset: int = Query(
        default=0, description="Quantos eventos pular, na lista simples. Só vale com `limit`."
    ),
    page: int | None = Query(default=None, ge=1, description="Página, a partir de 1."),
    page_size: int | None = Query(
        default=None, ge=1, le=100, description="Eventos por página. O padrão é 20."
    ),
    status: EventoStatus | None = Query(default=None, description="Só os eventos com este status."),
    date_filter: EventoDateFilter | None = Query(
        default=None, description="`upcoming`: de hoje em diante. `past`: os que já passaram."
    ),
    date_from: date | None = Query(
        default=None, description="Data inicial do evento, no formato AAAA-MM-DD."
    ),
    date_to: date | None = Query(
        default=None, description="Data final do evento, incluída, no formato AAAA-MM-DD."
    ),
    search: str | None = Query(default=None, description="Procura no nome, na descrição e na data."),
    mine: bool = Query(default=False, description="Só os eventos criados por esta conta."),
    current_user=Depends(require_permission("canCreateEvents")),
    current_role: Role = Depends(get_current_user_role),
    db: AsyncSession = Depends(get_db),
) -> EventoPage | list[EventoRead]:
    """O `participante` vê só os próprios eventos. Para `admin` e `super_admin`, os que estão em análise
    vêm primeiro.

    **O formato muda conforme os parâmetros:** com `page`, `page_size`, `mine` ou qualquer filtro, a
    resposta é uma página, com `items` e `total`. Só com `limit` e `offset`, ou sem nada, é uma lista
    simples.
    """
    service = EventoService(db)
    created_by = uuid.UUID(current_user.id) if mine or current_role == Role.PARTICIPANTE else None
    pending_first = current_role in REVIEW_ROLES and status is None
    if (
        page is not None
        or page_size is not None
        or status is not None
        or date_filter is not None
        or date_from is not None
        or date_to is not None
        or search
        or mine
    ):
        resolved_page = page or 1
        resolved_page_size = page_size or limit or 20
        eventos, total = await service.get_events_page(
            page=resolved_page,
            page_size=resolved_page_size,
            status=status,
            date_filter=date_filter,
            date_from=date_from,
            date_to=date_to,
            search=search,
            created_by=created_by,
            pending_first=pending_first,
        )
        return EventoPage(
            items=_serialize_events(eventos),
            total=total,
            page=resolved_page,
            page_size=resolved_page_size,
        )

    eventos = await service.get_events(
        limit=limit,
        offset=offset,
        created_by=created_by,
        pending_first=pending_first,
    )
    return _serialize_events(eventos)


@router.get("/published", response_model=list[EventoRead], summary="Lista os eventos publicados")
async def list_published_events(
    limit: int | None = Query(default=None, description="Quantos eventos trazer. Sem ele, vêm todos."),
    offset: int = Query(default=0, description="Quantos eventos pular. Só vale junto com `limit`."),
    db: AsyncSession = Depends(get_db),
) -> list[EventoRead]:
    """Dos cadastrados mais recentemente para os mais antigos. Sem `limit`, devolve todos, inclusive os que
    já aconteceram.
    """
    service = EventoService(db)
    eventos = await service.get_published_events(limit=limit, offset=offset)
    return _serialize_events(eventos)


@router.get("/upcoming", response_model=list[EventoRead], summary="Lista os próximos eventos")
async def list_upcoming_events(
    limit: int = Query(default=5, description="Quantos eventos trazer."), db: AsyncSession = Depends(get_db)
) -> list[EventoRead]:
    """Eventos publicados de hoje em diante, em ordem de data e horário."""
    service = EventoService(db)
    eventos = await service.get_upcoming_events(limit)
    return _serialize_events(eventos)


@router.get("/stats", response_model=EventoStats, summary="Mostra os totais de eventos")
async def get_event_stats(
    _user=Depends(require_permission("canCreateEvents")),
    db: AsyncSession = Depends(get_db),
) -> EventoStats:
    """Conta os eventos de todos os status e de todas as contas."""
    service = EventoService(db)
    return await service.get_event_stats()


@router.get(
    "/stats/public", response_model=EventoPublicStats, summary="Mostra os totais de eventos publicados"
)
async def get_public_event_stats(db: AsyncSession = Depends(get_db)) -> EventoPublicStats:
    """Conta só os eventos publicados. Usada pelo site."""
    service = EventoService(db)
    return await service.get_public_event_stats()


@router.get("/metrics", response_model=EventoMetrics, summary="Mostra as métricas de eventos")
async def get_event_metrics(
    date_from: date | None = Query(
        default=None, description="Data inicial do evento, no formato AAAA-MM-DD."
    ),
    date_to: date | None = Query(
        default=None, description="Data final do evento, incluída, no formato AAAA-MM-DD."
    ),
    _user=Depends(require_permission("canCreateEvents")),
    db: AsyncSession = Depends(get_db),
) -> EventoMetrics:
    """Totais por dia da semana, período, modalidade, cidade, status, tag e mês. Conta eventos de todos os
    status.
    """
    service = EventoService(db)
    return await service.get_event_metrics(date_from=date_from, date_to=date_to)


@router.get(
    "/by-period/{periodo}",
    response_model=list[EventoRead],
    summary="Lista os eventos publicados de um período",
)
async def list_events_by_period(
    periodo: str = Path(description="`Matinal`, `Diurno`, `Vespertino` ou `Noturno`.", examples=["Noturno"]),
    db: AsyncSession = Depends(get_db),
) -> list[EventoRead]:
    """Devolve uma lista vazia se o período não existir."""
    service = EventoService(db)
    eventos = await service.get_events_by_period(periodo)
    return _serialize_events(eventos)


@router.get(
    "/slug/{slug_or_id}",
    openapi_extra=LOGIN_OPCIONAL,
    response_model=EventoRead,
    summary="Busca um evento por slug ou id",
    responses=erros({404: "Evento não encontrado, ou não publicado e sem acesso para esta conta."}),
)
async def get_event_by_slug_or_id(
    slug_or_id: str = Path(description="Slug ou id do evento.", examples=["meetup-python"]),
    current_user: CurrentUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> EventoRead:
    """Aberta para eventos publicados. Os outros só aparecem para quem criou, `admin` e `super_admin`, com
    o token.
    """
    service = EventoService(db)
    evento = await service.get_event_by_slug_or_id(slug_or_id)
    current_role = await _get_optional_role(current_user, db)
    if not _can_view_event(evento, current_user, current_role):
        raise NotFoundError("Evento nao encontrado")
    return EventoRead.model_validate(evento)


@router.get(
    "/{event_id}",
    response_model=EventoRead,
    summary="Busca um evento por id",
    responses=erros({404: "Evento não encontrado, ou não publicado e sem acesso para esta conta."}),
)
async def get_event(
    event_id: EventoId,
    current_user=Depends(require_permission("canCreateEvents")),
    current_role: Role = Depends(get_current_user_role),
    db: AsyncSession = Depends(get_db),
) -> EventoRead:
    """Eventos não publicados só aparecem para quem criou, `admin` e `super_admin`."""
    service = EventoService(db)
    evento = await service.get_event_by_id(event_id)
    if not _can_view_event(evento, current_user, current_role):
        raise NotFoundError("Evento nao encontrado")
    return EventoRead.model_validate(evento)


@router.get(
    "/{event_id}/recommended",
    response_model=list[EventoWithTags],
    summary="Recomenda eventos parecidos",
    responses=erros({404: "Evento não encontrado."}),
)
async def get_recommended_events(
    event_id: EventoId,
    limit: int = Query(default=3, description="Quantos eventos trazer."),
    db: AsyncSession = Depends(get_db),
) -> list[EventoWithTags]:
    """Próximos eventos publicados. Primeiro os que têm tags em comum, depois os da mesma semana e, por
    fim, os mais próximos de hoje.
    """
    service = EventoService(db)
    return await service.get_recommended_events(event_id, limit)


@router.post(
    "",
    response_model=EventoRead,
    status_code=201,
    summary="Cria um evento",
    responses=erros({409: "Já existe um evento com este nome."}),
)
async def create_event(
    data: EventoCreate,
    current_user=Depends(require_permission("canCreateEvents")),
    current_role: Role = Depends(get_current_user_role),
    db: AsyncSession = Depends(get_db),
) -> EventoRead:
    """O evento de um `participante` sempre nasce em análise. Os dos outros papéis usam o `status` enviado,
    que por padrão é `publicado`.
    """
    service = EventoService(db)
    evento = await service.create_event(
        data,
        created_by=uuid.UUID(current_user.id),
        actor_role=current_role,
    )
    return EventoRead.model_validate(evento)


@router.put(
    "/{event_id}",
    response_model=EventoRead,
    summary="Altera um evento",
    responses=erros(
        {
            403: "O evento é de outra conta ou está em análise.",
            404: "Evento não encontrado.",
            409: "Já existe um evento com este nome.",
        }
    ),
)
async def update_event(
    event_id: EventoId,
    data: EventoUpdate,
    current_user=Depends(require_permission("canEditEvents")),
    current_role: Role = Depends(get_current_user_role),
    db: AsyncSession = Depends(get_db),
) -> EventoRead:
    """Só muda os campos enviados.

    - `moderador` e `participante` só alteram os próprios eventos, e não alteram os que estão em
      análise.
    - Se um `participante` alterar um evento publicado ou recusado, ele volta para análise.
    - Mudar o nome muda também o `slug`.
    - A imagem anterior é apagada, se nada mais a usar.
    """
    service = EventoService(db)
    evento = await service.update_event(
        event_id,
        data,
        actor_id=uuid.UUID(current_user.id),
        actor_role=current_role,
    )
    return EventoRead.model_validate(evento)


@router.delete(
    "/{event_id}",
    status_code=204,
    summary="Apaga um evento",
    responses=erros({404: "Evento não encontrado."}),
)
async def delete_event(
    event_id: EventoId,
    _user=Depends(require_permission("canDeleteEvents")),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Não tem volta. A imagem também é apagada, se nada mais a usar."""
    service = EventoService(db)
    await service.delete_event(event_id)


@router.post(
    "/{event_id}/publish",
    response_model=EventoRead,
    summary="Publica um evento",
    responses=erros({403: "Ou o evento está em análise.", 404: "Evento não encontrado."}),
)
async def publish_event(
    event_id: EventoId,
    _user=Depends(require_permission("canPublishEvents")),
    db: AsyncSession = Depends(get_db),
) -> EventoRead:
    """Não vale para eventos em análise: esses precisam ser aprovados."""
    service = EventoService(db)
    evento = await service.publish_event(event_id)
    return EventoRead.model_validate(evento)


@router.post(
    "/{event_id}/approve",
    response_model=EventoRead,
    summary="Aprova um evento em análise",
    responses=erros({404: "Evento não encontrado."}),
)
async def approve_event(
    event_id: EventoId,
    _user=Depends(require_role(Role.SUPER_ADMIN, Role.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> EventoRead:
    """Publica o evento e limpa o motivo de uma recusa anterior."""
    service = EventoService(db)
    evento = await service.approve_event(event_id)
    return EventoRead.model_validate(evento)


@router.post(
    "/{event_id}/reject",
    response_model=EventoRead,
    summary="Recusa um evento",
    responses=erros({404: "Evento não encontrado."}),
)
async def reject_event(
    event_id: EventoId,
    payload: EventoRejectRequest,
    _user=Depends(require_role(Role.SUPER_ADMIN, Role.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> EventoRead:
    """O motivo fica visível para quem criou o evento."""
    service = EventoService(db)
    evento = await service.reject_event(event_id, payload.motivo)
    return EventoRead.model_validate(evento)


@router.post(
    "/{event_id}/image",
    response_model=EventoRead,
    summary="Envia a imagem de um evento",
    responses=erros({403: "O evento é de outra conta.", 404: "Evento não encontrado."}),
)
async def upload_event_image(
    event_id: EventoId,
    file: UploadFile = File(description="Arquivo da imagem."),
    current_user=Depends(require_permission("canUploadImages")),
    current_role: Role = Depends(get_current_user_role),
    db: AsyncSession = Depends(get_db),
) -> EventoRead:
    """Substitui a imagem atual. Imagens são reduzidas para até 1600 px e convertidas para WebP quando isso
    diminui o arquivo. O `participante` só altera eventos próprios.
    """
    await _ensure_participant_owns_event(event_id, current_user, current_role, db)
    service = EventoService(db)
    content = await file.read()
    evento = await service.upload_event_image(event_id, file.filename or "imagem", content, file.content_type)
    return EventoRead.model_validate(evento)


@router.delete(
    "/{event_id}/image",
    response_model=EventoRead,
    summary="Remove a imagem de um evento",
    responses=erros({403: "O evento é de outra conta.", 404: "Evento não encontrado."}),
)
async def delete_event_image(
    event_id: EventoId,
    current_user=Depends(require_permission("canUploadImages")),
    current_role: Role = Depends(get_current_user_role),
    db: AsyncSession = Depends(get_db),
) -> EventoRead:
    """O arquivo também é apagado, se nada mais o usar. O `participante` só altera eventos próprios."""
    await _ensure_participant_owns_event(event_id, current_user, current_role, db)
    service = EventoService(db)
    evento = await service.delete_event_image(event_id)
    return EventoRead.model_validate(evento)
