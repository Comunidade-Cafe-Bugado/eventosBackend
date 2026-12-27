import pytest

from app.core.config import Settings, settings
from app.main import app


@pytest.mark.parametrize(
    ("sha", "esperado"),
    [("668860227f6edd36ecf85febcac098670414a979", "6688602"), ("", "dev"), (None, "dev")],
)
def test_versao_e_o_commit_publicado(monkeypatch, sha, esperado):
    monkeypatch.delenv("COMMIT_SHA", raising=False)
    monkeypatch.delenv("VERCEL_GIT_COMMIT_SHA", raising=False)
    if sha is not None:
        monkeypatch.setenv("VERCEL_GIT_COMMIT_SHA", sha)

    assert Settings(_env_file=None).app_version == esperado


def test_docs_mostra_a_versao():
    assert app.openapi()["info"]["version"] == settings.app_version
