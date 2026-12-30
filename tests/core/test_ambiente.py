import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.core.ambiente import (
    ConfiguracaoInvalidaError,
    endereco_local,
    exige_configuracao_do_ambiente,
    variaveis_invalidas,
)
from app.core.config import CHAVE_LOCAL, Settings

RAIZ = Path(__file__).parents[2]
# Senha inventada, com os caracteres que confundem a leitura do endereco.
SENHA = "s#n[h@x"
REAIS = {
    "DATABASE_URL": "postgresql://postgres.abc:" + SENHA + "@aws-0.pooler.supabase.com:6543/postgres",
    "SUPABASE_URL": "https://abc.supabase.co",
    "SUPABASE_SERVICE_ROLE_KEY": "chave-de-verdade",
    "CORS_ORIGINS": "https://painel.example.com",
    "OAUTH_REDIRECT_URL": "https://painel.example.com/callback",
}


def _config(ambiente: str, **valores: str) -> Settings:
    return Settings(_env_file=None, ENVIRONMENT=ambiente, **valores)


@pytest.fixture(autouse=True)
def _sem_variaveis_da_maquina(monkeypatch: pytest.MonkeyPatch) -> None:
    for nome in REAIS:
        monkeypatch.delenv(nome, raising=False)


@pytest.mark.parametrize(
    ("url", "local"),
    [
        ("http://127.0.0.1:55421", True),
        ("http://supabase.localhost:55421", True),
        ("postgresql+asyncpg://postgres:postgres@LOCALHOST/postgres", True),
        ("https://abc.supabase.co", False),
        ("https://localhost.example.com", False),
        ("postgresql://u:senha@localhost@host.example.com/db", False),
        ("", False),
    ],
)
def test_reconhece_endereco_local(url: str, local: bool):
    assert endereco_local(url) is local


def test_sem_env_o_desenvolvimento_usa_o_ambiente_local():
    config = _config("development")
    exige_configuracao_do_ambiente(config)
    assert endereco_local(config.DATABASE_URL)
    assert endereco_local(config.SUPABASE_URL)


def test_chave_padrao_e_a_do_docker():
    assert f"SUPABASE_SERVICE_ROLE_KEY={CHAVE_LOCAL}\n" in (RAIZ / "docker/local/chaves.env").read_text(
        "utf-8"
    )


@pytest.mark.parametrize("ambiente", ["preview", "production"])
def test_configuracao_real_passa(ambiente: str):
    exige_configuracao_do_ambiente(_config(ambiente, **REAIS))


def test_sem_variaveis_lista_o_que_falta():
    obrigatorias = ["DATABASE_URL", "SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY"]
    assert variaveis_invalidas(_config("preview")) == obrigatorias
    assert variaveis_invalidas(_config("production")) == [*obrigatorias, "CORS_ORIGINS"]


@pytest.mark.parametrize(
    ("nome", "valor"),
    [
        ("DATABASE_URL", " "),
        ("DATABASE_URL", "postgresql://postgres:postgres@127.0.0.1:55422/postgres"),
        ("SUPABASE_URL", ""),
        ("SUPABASE_SERVICE_ROLE_KEY", ""),
        ("SUPABASE_SERVICE_ROLE_KEY", CHAVE_LOCAL),
        ("CORS_ORIGINS", "https://painel.example.com, http://localhost:4200"),
        ("OAUTH_REDIRECT_URL", "http://localhost:4200/admin/auth/callback"),
    ],
)
def test_cada_variavel_local_ou_vazia_barra_producao(nome: str, valor: str):
    assert variaveis_invalidas(_config("production", **{**REAIS, nome: valor})) == [nome]


def test_retorno_do_login_social_pode_ficar_vazio():
    exige_configuracao_do_ambiente(_config("production", **{**REAIS, "OAUTH_REDIRECT_URL": ""}))


def test_mensagem_nao_mostra_valores():
    with pytest.raises(ConfiguracaoInvalidaError) as erro:
        exige_configuracao_do_ambiente(_config("production", **{**REAIS, "SUPABASE_URL": ""}))
    assert "SUPABASE_URL" in str(erro.value)
    assert not [valor for valor in REAIS.values() if valor in str(erro.value)]


@pytest.mark.parametrize(("extras", "sobe"), [({}, False), (REAIS, True)])
def test_a_api_nao_sobe_em_producao_sem_configuracao(tmp_path: Path, extras: dict[str, str], sobe: bool):
    # Em outro processo e outra pasta: o app de verdade, sem .env.
    env = {k: v for k, v in os.environ.items() if k not in REAIS}
    env |= {"ENVIRONMENT": "production", "PYTHONPATH": str(RAIZ), **extras}
    resultado = subprocess.run(
        [sys.executable, "-c", "import app.main"], cwd=tmp_path, env=env, capture_output=True, text=True
    )
    assert (resultado.returncode == 0) is sobe, resultado.stderr
    assert ("ConfiguracaoInvalidaError" in resultado.stderr) is not sobe
