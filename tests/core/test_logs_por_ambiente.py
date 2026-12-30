import json
import logging

import pytest
import structlog

from app.core.config import Settings, settings
from app.core.logging import setup_logging


@pytest.mark.parametrize(
    ("ambiente", "nivel", "formato", "nivel_final", "console"),
    [
        ("development", "", "", "DEBUG", True),
        ("development", None, "auto", "DEBUG", True),
        ("preview", "", "auto", "INFO", False),
        ("production", "", "auto", "INFO", False),
        ("development", "warning", " JSON ", "WARNING", False),
        ("production", "DEBUG", "console", "DEBUG", True),
    ],
)
def test_nivel_e_formato_por_ambiente(ambiente, nivel, formato, nivel_final, console):
    config = Settings(_env_file=None, ENVIRONMENT=ambiente, LOG_LEVEL=nivel, LOG_FORMAT=formato)

    assert (config.log_level, config.log_em_console) == (nivel_final, console)


def test_desenvolvimento_mostra_texto_legivel(json_logging, capsys, monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    monkeypatch.setattr(settings, "LOG_LEVEL", None)
    monkeypatch.setattr(settings, "LOG_FORMAT", "auto")
    setup_logging()

    structlog.get_logger("x").debug("evento.teste", evento_id="e-1", senha="abc")

    linha = capsys.readouterr().out
    assert "evento.teste" in linha
    assert "evento_id=e-1" in linha
    assert "abc" not in linha
    assert "\x1b[" not in linha  # sem cores fora de um terminal
    with pytest.raises(json.JSONDecodeError):
        json.loads(linha)


def test_bibliotecas_barulhentas_ficam_em_info(json_logging, capsys):
    setup_logging("DEBUG")
    logging.getLogger("httpcore").debug("detalhe")
    logging.getLogger("app.teste").debug("util")
    assert [json.loads(linha)["event"] for linha in capsys.readouterr().out.splitlines()] == ["util"]

    # Com um nivel mais alto, elas nao podem aparecer mais do que a aplicacao.
    setup_logging("ERROR")
    logging.getLogger("httpcore").info("detalhe")
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize(
    ("ambiente", "ligado", "nivel_sql", "avisa"),
    [
        ("development", True, logging.INFO, False),
        ("development", False, logging.WARNING, False),
        ("production", True, logging.WARNING, True),
        ("preview", True, logging.WARNING, True),
        ("production", False, logging.WARNING, False),
    ],
)
def test_log_sql_so_funciona_em_desenvolvimento(
    json_logging, capsys, monkeypatch, ambiente, ligado, nivel_sql, avisa
):
    monkeypatch.setattr(settings, "ENVIRONMENT", ambiente)
    monkeypatch.setattr(settings, "LOG_SQL", ligado)
    setup_logging()

    assert logging.getLogger("sqlalchemy.engine").level == nivel_sql
    assert ("logging.log_sql_ignorado" in capsys.readouterr().out) is avisa


@pytest.mark.parametrize("formato", ["json", "console"])
def test_color_message_do_uvicorn_nao_aparece(json_logging, capsys, monkeypatch, formato):
    monkeypatch.setattr(settings, "LOG_FORMAT", formato)
    setup_logging("INFO")

    logging.getLogger("uvicorn.error").info("no ar", extra={"color_message": "\x1b[36mno ar"})

    linha = capsys.readouterr().out
    assert "no ar" in linha
    assert "color_message" not in linha
