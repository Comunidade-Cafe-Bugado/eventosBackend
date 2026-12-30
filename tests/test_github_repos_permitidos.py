import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.limiter import limiter
from app.integrations import github
from app.main import app

ROTAS = {
    "/github/repo-stats": "get_repo_stats",
    "/github/commits": "get_recent_commits",
    "/github/prs": "get_recent_prs",
    "/github/contributors": "get_top_contributors",
}


@pytest.fixture
def consultados(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Troca as chamadas ao GitHub por uma lista com os repositorios consultados."""
    repos: list[str] = []

    async def stats(repo: str) -> dict[str, int]:
        repos.append(repo)
        return {"stars": 0, "forks": 0, "open_issues": 0, "watchers": 0}

    async def lista(repo: str, n: int) -> list[object]:
        repos.append(repo)
        return []

    monkeypatch.setattr(limiter, "enabled", False)
    for funcao in ROTAS.values():
        monkeypatch.setattr(github, funcao, stats if funcao == "get_repo_stats" else lista)
    return repos


@pytest.mark.parametrize("rota", ROTAS)
@pytest.mark.parametrize(
    "repo",
    [
        "outra-conta/projeto",
        "Comunidade-Cafe-Bugado-falsa/eventos",
        "Comunidade-Cafe-Bugado",
        "Comunidade-Cafe-Bugado/",
        "Comunidade-Cafe-Bugado/..",
        "Comunidade-Cafe-Bugado/../../user",
        "Comunidade-Cafe-Bugado/eventos/../../outra-conta/projeto",
        "Comunidade-Cafe-Bugado/eventos?x=1",
        "Comunidade-Cafe-Bugado/eventos#x",
        "Comunidade-Cafe-Bugado/eventos%2F..",
        "Comunidade-Cafe-Bugado/eventos\n",
    ],
)
def test_recusa_repositorio_de_fora(consultados: list[str], rota: str, repo: str) -> None:
    resposta = TestClient(app).get(rota, params={"repo": repo})

    assert resposta.status_code == 403
    assert resposta.json() == {"detail": "Repositorio nao permitido"}
    assert consultados == []


@pytest.mark.parametrize("rota", ROTAS)
@pytest.mark.parametrize(
    "repo",
    [
        "Comunidade-Cafe-Bugado/eventos",
        "comunidade-cafe-bugado/eventosBackend",
        "Comunidade-Cafe-Bugado/a.b_c-d",
    ],
)
def test_aceita_repositorio_da_comunidade(consultados: list[str], rota: str, repo: str) -> None:
    assert TestClient(app).get(rota, params={"repo": repo}).status_code == 200
    assert consultados == [repo]


@pytest.mark.parametrize("rota", ROTAS)
def test_sem_repo_usa_o_padrao(consultados: list[str], rota: str) -> None:
    assert TestClient(app).get(rota).status_code == 200
    assert consultados == [settings.GITHUB_REPO]


ROTAS_COM_LIMITE = [rota for rota in ROTAS if rota != "/github/repo-stats"]


@pytest.mark.parametrize("rota", ROTAS_COM_LIMITE)
@pytest.mark.parametrize(("n", "status"), [(1, 200), (30, 200), (0, 422), (31, 422), (100, 422)])
def test_limita_a_quantidade_de_itens(consultados: list[str], rota: str, n: int, status: int) -> None:
    assert TestClient(app).get(rota, params={"n": n}).status_code == status
    assert len(consultados) == (1 if status == 200 else 0)
