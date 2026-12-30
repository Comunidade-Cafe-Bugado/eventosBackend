from collections.abc import Iterator

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.pool import NullPool

from app.core.security import CurrentUser
from app.db.session import AsyncSessionLocal, AuditedSession, get_db, opcoes_do_pool


@pytest.fixture
def set_config_calls() -> Iterator[tuple[AuditedSession, list[tuple]]]:
    # O SQLite nao tem set_config: registra uma versao que so anota as chamadas.
    calls: list[tuple] = []
    engine = create_engine("sqlite://")

    @event.listens_for(engine, "connect")
    def _register(dbapi_connection, _record) -> None:
        dbapi_connection.create_function("set_config", 3, lambda *args: calls.append(args))

    with AuditedSession(engine) as session:
        yield session, calls
    engine.dispose()


def test_define_autor_em_toda_transacao(set_config_calls):
    session, calls = set_config_calls
    session.info["user_id"] = "user-1"

    session.execute(text("SELECT 1"))
    session.commit()
    session.execute(text("SELECT 1"))

    # true (1) = vale so na transacao, para nao vazar pela conexao do pool
    assert calls == [("app.current_user_id", "user-1", 1)] * 2


def test_sem_login_limpa_o_autor(set_config_calls):
    session, calls = set_config_calls
    session.execute(text("SELECT 1"))
    assert calls == [("app.current_user_id", "", 1)]


@pytest.mark.parametrize(
    ("user", "info"),
    [(CurrentUser(id="user-1"), {"user_id": "user-1"}), (None, {})],
)
async def test_get_db_guarda_o_usuario_na_sessao(user, info):
    db = get_db(user)
    session = await anext(db)
    assert session.info == info
    await db.aclose()


def test_sessao_da_api_e_auditada():

    assert AsyncSessionLocal.kw["sync_session_class"] is AuditedSession


def test_na_vercel_nao_guarda_conexoes():
    for ambiente in ("preview", "production"):
        assert opcoes_do_pool(ambiente) == {"poolclass": NullPool}


def test_no_desenvolvimento_reaproveita_conexoes():
    assert opcoes_do_pool("development")["pool_size"] == 5
