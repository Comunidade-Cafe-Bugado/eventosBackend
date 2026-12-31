from fastapi import APIRouter, Depends, Path, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.params import ContribuidorId
from app.core.limiter import limiter
from app.core.openapi import erros
from app.db.session import get_db
from app.rbac.permissions import require_permission
from app.schemas.contribuinte import (
    ContribuinteCreate,
    ContribuinteRead,
    ContribuinteUpdate,
    GitHubUserInfo,
)
from app.services.contribuinte_service import ContribuinteService

router = APIRouter(prefix="/contributors", tags=["contributors"])


@router.get("", response_model=list[ContribuinteRead], summary="Lista os contribuidores")
async def list_contributors(db: AsyncSession = Depends(get_db)) -> list[ContribuinteRead]:
    """Em ordem alfabética."""
    service = ContribuinteService(db)
    contribuintes = await service.get_contributors()
    return [ContribuinteRead.model_validate(c) for c in contribuintes]


@router.get(
    "/github/{username}",
    response_model=GitHubUserInfo,
    summary="Busca uma pessoa no GitHub",
    responses=erros(
        {
            404: "Pessoa não encontrada no GitHub.",
            429: "Muitas tentativas seguidas do mesmo endereço: o limite é de 30 por minuto.",
            502: "O GitHub não respondeu ou recusou a consulta.",
        }
    ),
)
@limiter.limit("30/minute")
async def get_github_user(
    request: Request,
    username: str = Path(description="Usuário do GitHub.", examples=["octocat"]),
    db: AsyncSession = Depends(get_db),
) -> GitHubUserInfo:
    """Usada para preencher o cadastro de um contribuidor. Não grava nada."""
    service = ContribuinteService(db)
    return await service.fetch_github_user(username)


@router.get(
    "/{contributor_id}",
    response_model=ContribuinteRead,
    summary="Busca um contribuidor",
    responses=erros({404: "Contribuidor não encontrado."}),
)
async def get_contributor(
    contributor_id: ContribuidorId, db: AsyncSession = Depends(get_db)
) -> ContribuinteRead:
    service = ContribuinteService(db)
    contribuinte = await service.get_contributor_by_id(contributor_id)
    return ContribuinteRead.model_validate(contribuinte)


@router.post(
    "",
    response_model=ContribuinteRead,
    status_code=201,
    summary="Cadastra um contribuidor",
    responses=erros({409: "Já existe um contribuidor com este usuário do GitHub."}),
)
async def create_contributor(
    data: ContribuinteCreate,
    _user=Depends(require_permission("canManageContributors")),
    db: AsyncSession = Depends(get_db),
) -> ContribuinteRead:
    service = ContribuinteService(db)
    contribuinte = await service.create_contributor(data)
    return ContribuinteRead.model_validate(contribuinte)


@router.put(
    "/{contributor_id}",
    response_model=ContribuinteRead,
    summary="Altera um contribuidor",
    responses=erros(
        {404: "Contribuidor não encontrado.", 409: "Já existe um contribuidor com este usuário do GitHub."}
    ),
)
async def update_contributor(
    contributor_id: ContribuidorId,
    data: ContribuinteUpdate,
    _user=Depends(require_permission("canManageContributors")),
    db: AsyncSession = Depends(get_db),
) -> ContribuinteRead:
    """Só muda os campos enviados."""
    service = ContribuinteService(db)
    contribuinte = await service.update_contributor(contributor_id, data)
    return ContribuinteRead.model_validate(contribuinte)


@router.delete(
    "/{contributor_id}",
    status_code=204,
    summary="Apaga um contribuidor",
    responses=erros({404: "Contribuidor não encontrado."}),
)
async def delete_contributor(
    contributor_id: ContribuidorId,
    _user=Depends(require_permission("canManageContributors")),
    db: AsyncSession = Depends(get_db),
) -> None:
    service = ContribuinteService(db)
    await service.delete_contributor(contributor_id)
