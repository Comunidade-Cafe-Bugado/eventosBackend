import pytest
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient

from app.core.config import Settings

PREVIEW = "https://eventos-painel-admin-angular-git-develop-cafe-bugados-projects.vercel.app"


def _origem_liberada(ambiente: str, origem: str) -> bool:
    settings = Settings(_env_file=None, ENVIRONMENT=ambiente, CORS_ORIGINS="https://painel.example")
    app = FastAPI()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_origin_regex=settings.cors_origin_regex,
    )
    resposta = TestClient(app).get("/", headers={"Origin": origem})
    return resposta.headers.get("access-control-allow-origin") == origem


@pytest.mark.parametrize("trecho", ["git-develop", "git-c-dadb81", "qqwhzasc5"])
def test_preview_aceita_os_enderecos_de_preview_do_painel(trecho: str):
    assert _origem_liberada("preview", PREVIEW.replace("git-develop", trecho))


@pytest.mark.parametrize("ambiente", ["production", "development"])
def test_fora_do_preview_so_vale_a_lista(ambiente: str):
    assert not _origem_liberada(ambiente, PREVIEW)
    assert _origem_liberada(ambiente, "https://painel.example")


@pytest.mark.parametrize(
    "origem",
    [
        "https://outro-projeto-cafe-bugados-projects.vercel.app",
        PREVIEW.replace("https", "http"),
        PREVIEW + ".example.com",
        PREVIEW.replace(".vercel.app", "xvercel.app"),
    ],
)
def test_preview_recusa_outros_enderecos(origem: str):
    assert not _origem_liberada("preview", origem)
