import json
import logging

import pytest
import structlog

from app.core.config import settings
from app.core.logging import CHAVES_SENSIVEIS, setup_logging
from tests.conftest import make_token


def _ultima(capsys) -> dict:
    return json.loads(capsys.readouterr().out.splitlines()[-1])


@pytest.mark.parametrize("chave", [*sorted(CHAVES_SENSIVEIS), "Authorization", "Access-Token"])
def test_mascara_chaves_sensiveis(json_logging, capsys, chave):
    structlog.get_logger("x").info("teste", **{chave: "valor-secreto"})
    assert _ultima(capsys)[chave] == "***"

    logging.getLogger("x").info("teste", extra={chave: "valor-secreto"})
    assert _ultima(capsys)[chave] == "***"


def test_mascara_dentro_de_dicts_e_listas(json_logging, capsys):
    dados = {"nome": "Ana", "login": {"senha": "s3nh4"}, "itens": [{"token": "t0k3n"}, "ana@example.com"]}
    structlog.get_logger("x").info("teste", dados=dados)

    assert _ultima(capsys)["dados"] == {
        "nome": "Ana",
        "login": {"senha": "***"},
        "itens": [{"token": "***"}, "a***@example.com"],
    }
    assert dados["login"] == {"senha": "s3nh4"}  # o objeto original nao muda


def test_mascara_email_e_bearer_na_mensagem(json_logging, capsys):
    logging.getLogger("x").warning("falhou para %s com Bearer abc.def-ghi", "fulano.silva+1@dominio.com.br")
    assert _ultima(capsys)["event"] == "falhou para f***@dominio.com.br com Bearer ***"


@pytest.mark.parametrize("formato", ["json", "console"])
def test_mascara_email_no_traceback(json_logging, capsys, monkeypatch, formato):
    monkeypatch.setattr(settings, "LOG_FORMAT", formato)
    setup_logging("INFO")
    try:
        raise ValueError("duplicado: ana@example.com")
    except ValueError:
        structlog.get_logger("x").exception("falhou")

    saida = capsys.readouterr().out
    assert "ValueError: duplicado: a***@example.com" in saida
    assert "ana@example.com" not in saida


def test_mascara_antes_de_chegar_ao_sentry(json_logging, caplog):
    # O Sentry le o registro do logging, antes da formatacao.
    structlog.get_logger("x").warning("teste", email="ana@example.com", token="t0k3n")
    assert "ana@example.com" not in str(caplog.records[-1].msg)
    assert "t0k3n" not in str(caplog.records[-1].msg)


async def test_user_id_acompanha_a_requisicao_autenticada(client, json_logging, capsys, monkeypatch):
    from app.services import role_service

    original = role_service.RoleService.get_my_profile

    async def com_log(self, user_id):
        structlog.get_logger("x").info("durante")
        return await original(self, user_id)

    monkeypatch.setattr(role_service.RoleService, "get_my_profile", com_log)
    token, user_id = make_token()
    await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    logs = {i["event"]: i for i in map(json.loads, capsys.readouterr().out.splitlines())}
    assert logs["durante"]["user_id"] == user_id
    assert logs["http.request.completed"]["user_id"] == user_id

    # A requisicao seguinte, sem login, nao herda o usuario da anterior.
    await client.get("/tags")
    assert "user_id" not in _ultima(capsys)
