import json
import logging
import traceback

import pytest
import structlog

from app.core.logging import HANDLER_NAME, setup_logging


class VCLogHandler(logging.Handler):
    """Mesmo comportamento do handler da Vercel: ignora o formatter e escreve o traceback original."""

    def __init__(self) -> None:
        super().__init__()
        self.linhas: list[tuple[str, str]] = []

    def emit(self, record: logging.LogRecord) -> None:
        mensagem = record.getMessage()
        if record.exc_info:
            mensagem += "\n" + "".join(traceback.format_exception(*record.exc_info))
        self.linhas.append((record.levelname, mensagem))


@pytest.fixture
def vercel(json_logging):
    handler = VCLogHandler()
    root = logging.getLogger()
    root.addHandler(handler)
    setup_logging("INFO")
    setup_logging("INFO")  # chamar de novo nao pode formatar duas vezes
    yield handler
    root.removeHandler(handler)


def test_cada_log_sai_uma_vez_em_json(vercel, capsys):
    structlog.get_logger("x").warning("evento.teste", evento_id="e-1")
    logging.getLogger("y").info("100%% de %s", "certo")

    (nivel, primeira), (_, segunda) = vercel.linhas
    assert nivel == "WARNING"
    assert json.loads(primeira)["evento_id"] == "e-1"
    assert json.loads(segunda)["event"] == "100% de certo"
    assert capsys.readouterr().out == ""
    assert len([h for h in logging.getLogger().handlers if h.get_name() == HANDLER_NAME]) == 1


@pytest.mark.parametrize("cria", [structlog.get_logger, logging.getLogger])
def test_traceback_sai_mascarado(vercel, caplog, cria):
    try:
        raise ValueError("duplicado: ana@example.com")
    except ValueError:
        cria("x").exception("falhou")

    ((_, linha),) = vercel.linhas
    assert "ValueError: duplicado: a***@example.com" in json.loads(linha)["exception"]
    assert "ana@example.com" not in linha
    # O registro original continua com o erro, que o Sentry usa para agrupar.
    assert caplog.records[-1].exc_info
