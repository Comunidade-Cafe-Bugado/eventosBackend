from fastapi import APIRouter, Request

from app.api.params import Quantidade, Repositorio
from app.core.limiter import limiter
from app.core.openapi import erros
from app.schemas.github import CommitInfo, ContributorInfo, PullRequestInfo, RepoStats
from app.services.github_service import GitHubService

router = APIRouter(prefix="/github", tags=["github"])

ERROS_DO_GITHUB = erros(
    {
        403: "Repositório de fora da comunidade.",
        429: "Muitas tentativas seguidas do mesmo endereço: o limite é de 30 por minuto.",
        502: "O GitHub não respondeu, recusou a consulta ou não tem esse repositório.",
    }
)


@router.get(
    "/repo-stats",
    response_model=RepoStats,
    summary="Mostra os números de um repositório",
    responses=ERROS_DO_GITHUB,
)
@limiter.limit("30/minute")
async def get_repo_stats(request: Request, repo: Repositorio = None) -> RepoStats:
    return await GitHubService.get_repo_stats(repo)


@router.get(
    "/commits",
    response_model=list[CommitInfo],
    summary="Lista os commits recentes",
    responses=ERROS_DO_GITHUB,
)
@limiter.limit("30/minute")
async def get_recent_commits(
    request: Request, repo: Repositorio = None, n: Quantidade = 5
) -> list[CommitInfo]:
    return await GitHubService.get_recent_commits(repo, n)


@router.get(
    "/prs",
    response_model=list[PullRequestInfo],
    summary="Lista os pull requests recentes",
    responses=ERROS_DO_GITHUB,
)
@limiter.limit("30/minute")
async def get_recent_prs(
    request: Request, repo: Repositorio = None, n: Quantidade = 5
) -> list[PullRequestInfo]:
    """Abertos e fechados."""
    return await GitHubService.get_recent_prs(repo, n)


@router.get(
    "/contributors",
    response_model=list[ContributorInfo],
    summary="Lista quem mais contribuiu",
    responses=ERROS_DO_GITHUB,
)
@limiter.limit("30/minute")
async def get_top_contributors(
    request: Request, repo: Repositorio = None, n: Quantidade = 5
) -> list[ContributorInfo]:
    return await GitHubService.get_top_contributors(repo, n)
