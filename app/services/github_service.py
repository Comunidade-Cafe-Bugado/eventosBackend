import re

from app.core.config import settings
from app.core.exceptions import ForbiddenError
from app.integrations import github
from app.schemas.github import CommitInfo, ContributorInfo, PullRequestInfo, RepoStats

# O nome precisa comecar com letra, numero ou "_": assim "." e ".." nao mudam o endereco chamado no GitHub.
_REPO_DA_COMUNIDADE = re.compile(r"Comunidade-Cafe-Bugado/\w[\w.-]*", re.ASCII | re.IGNORECASE)


def _resolve_repo(repo: str | None) -> str:
    """As rotas sao publicas e usam o token da API: so consultam repositorios da comunidade."""
    if not repo:
        return settings.GITHUB_REPO
    if not _REPO_DA_COMUNIDADE.fullmatch(repo):
        raise ForbiddenError("Repositorio nao permitido")
    return repo


class GitHubService:
    @staticmethod
    async def get_repo_stats(repo: str | None = None) -> RepoStats:
        return await github.get_repo_stats(_resolve_repo(repo))

    @staticmethod
    async def get_recent_commits(repo: str | None = None, n: int = 5) -> list[CommitInfo]:
        return await github.get_recent_commits(_resolve_repo(repo), n)

    @staticmethod
    async def get_recent_prs(repo: str | None = None, n: int = 5) -> list[PullRequestInfo]:
        return await github.get_recent_prs(_resolve_repo(repo), n)

    @staticmethod
    async def get_top_contributors(repo: str | None = None, n: int = 5) -> list[ContributorInfo]:
        return await github.get_top_contributors(_resolve_repo(repo), n)
