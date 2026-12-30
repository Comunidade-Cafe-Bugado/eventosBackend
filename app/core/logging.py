import logging
import re
import sys
from typing import Any

import structlog
from structlog.typing import EventDict, Processor, WrappedLogger

from app.core.config import settings

HANDLER_NAME = "app-json-stdout"

# Bibliotecas que em DEBUG despejam detalhes de protocolo e escondem o log da aplicacao.
_BARULHENTAS = (
    "httpcore",
    "hpack",
    "h2",
    "asyncio",
    "aiosqlite",
    "PIL",
    "multipart",
    "python_multipart",
    "watchfiles",
)

MASCARA = "***"
CHAVES_SENSIVEIS = frozenset(
    {
        "password",
        "senha",
        "senha_atual",
        "nova_senha",
        "token",
        "access_token",
        "refresh_token",
        "authorization",
        "apikey",
        "api_key",
        "secret",
    }
)
_EMAIL = re.compile(r"(?<![\w.%+-])(\w)[\w.%+-]{0,63}@([\w-]+(?:\.[\w-]+)+)")
_BEARER = re.compile(r"\b(Bearer)\s+[\w.~+/=-]+", re.IGNORECASE)


class _DynamicStdout:
    # Resolve sys.stdout a cada escrita, e não na criação do handler.
    # Garante que o log siga o stdout atual mesmo se ele for trocado depois do
    # setup (captura do pytest, redirecionamentos do runtime).

    def write(self, message: str) -> int:
        return sys.stdout.write(message)

    def flush(self) -> None:
        sys.stdout.flush()


def _uppercase_level(_: WrappedLogger, __: str, event_dict: EventDict) -> EventDict:
    level = event_dict.get("level")
    if isinstance(level, str):
        event_dict["level"] = level.upper()
    return event_dict


def _add_static_fields(_: WrappedLogger, __: str, event_dict: EventDict) -> EventDict:
    event_dict.setdefault("service", settings.SERVICE_NAME)
    event_dict.setdefault("environment", settings.ENVIRONMENT)
    return event_dict


def _mascara(value: Any) -> Any:
    if isinstance(value, str):
        value = _BEARER.sub(rf"\1 {MASCARA}", value)
        return _EMAIL.sub(rf"\1{MASCARA}@\2", value) if "@" in value else value
    if isinstance(value, dict):
        return {
            chave: MASCARA if str(chave).lower().replace("-", "_") in CHAVES_SENSIVEIS else _mascara(item)
            for chave, item in value.items()
        }
    if isinstance(value, list | tuple):
        return [_mascara(item) for item in value]
    return value


def _mascara_dados_sensiveis(_: WrappedLogger, __: str, event_dict: EventDict) -> EventDict:
    # O exc_info ainda e um objeto: ele vira texto, e e mascarado, no formatter.
    dados: EventDict = _mascara({chave: item for chave, item in event_dict.items() if chave != "exc_info"})
    if "exc_info" in event_dict:
        dados["exc_info"] = event_dict["exc_info"]
    return dados


def _remove_color_message(_: WrappedLogger, __: str, event_dict: EventDict) -> EventDict:
    # O uvicorn repete a mensagem com cores neste campo.
    event_dict.pop("color_message", None)
    return event_dict


class _RepasseParaVercel(logging.Handler):
    """Entrega ao handler da Vercel o log ja formatado e mascarado.

    Sozinho, ele escreve a mensagem e o traceback originais, sem usar o formatter.
    """

    def __init__(self, destino: logging.Handler) -> None:
        super().__init__()
        self.destino = destino

    def emit(self, record: logging.LogRecord) -> None:
        try:
            # Uma copia: os outros handlers ainda recebem o registro original.
            pronto = logging.makeLogRecord(record.__dict__)
            pronto.msg = self.format(record)
            pronto.args = pronto.exc_info = pronto.exc_text = None
            self.destino.emit(pronto)
        except Exception:
            self.handleError(record)


def _novo_handler(root: logging.Logger) -> logging.Handler:
    # Na Vercel, o handler dela escreve a linha com o nivel certo no painel. Usar os dois repetiria
    # cada log.
    for h in list(root.handlers):
        if type(h).__name__ == "VCLogHandler":
            root.removeHandler(h)
            return _RepasseParaVercel(h)
    return logging.StreamHandler(_DynamicStdout())


def _renderizadores() -> list[Processor]:
    if not settings.log_em_console:
        return [structlog.processors.JSONRenderer()]
    return [
        structlog.dev.ConsoleRenderer(
            colors=sys.stdout.isatty(), exception_formatter=structlog.dev.plain_traceback
        )
    ]


def setup_logging(level: int | str | None = None) -> None:
    log_level = level if level is not None else settings.log_level

    shared_processors: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        _uppercase_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        _add_static_fields,
    ]

    # Caminho 1: logs nativos do structlog mas NÃO renderiza.
    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            *shared_processors,
            # Tambem aqui, e nao so no formatter: o Sentry le o log antes da formatacao.
            _mascara_dados_sensiveis,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    # Ponto ÚNICO de renderização (caminho 2 entra pela foreign_pre_chain).
    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=[*shared_processors, structlog.stdlib.ExtraAdder()],
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            _remove_color_message,
            structlog.processors.format_exc_info,  # -> "exception"
            # Depois do traceback: mensagens de erro do banco podem trazer e-mails.
            _mascara_dados_sensiveis,
            *_renderizadores(),
        ],
    )

    root = logging.getLogger()
    # Idempotência: remove só o NOSSO handler de chamadas anteriores
    for h in list(root.handlers):
        if h.get_name() == HANDLER_NAME:
            root.removeHandler(h)
            if isinstance(h, _RepasseParaVercel):
                root.addHandler(h.destino)

    handler = _novo_handler(root)
    handler.set_name(HANDLER_NAME)
    handler.setFormatter(formatter)
    root.addHandler(handler)
    root.setLevel(log_level)

    # O nivel destes loggers nunca fica abaixo do escolhido para a aplicacao.
    for name in _BARULHENTAS:
        logging.getLogger(name).setLevel(max(logging.INFO, root.level))

    mostra_sql = settings.LOG_SQL and settings.ENVIRONMENT == "development"
    logging.getLogger("sqlalchemy.engine").setLevel(logging.INFO if mostra_sql else logging.WARNING)
    if settings.LOG_SQL and not mostra_sql:
        structlog.get_logger(__name__).warning("logging.log_sql_ignorado")

    # uvicorn.access fica silenciado: o http.request.completed (middleware)
    # é a única linha de acesso, com request_id, status_code e duration_ms.
    for name in ("uvicorn", "uvicorn.error"):
        uv = logging.getLogger(name)
        uv.handlers.clear()
        uv.propagate = True

    access = logging.getLogger("uvicorn.access")
    access.handlers.clear()
    access.addHandler(logging.NullHandler())
    access.propagate = False
