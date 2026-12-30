from collections.abc import AsyncGenerator
from typing import Any
from uuid import uuid4

from fastapi import Depends
from sqlalchemy import Connection, event, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session, SessionTransaction
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.core.security import CurrentUser, get_optional_user


def opcoes_do_pool(ambiente: str) -> dict[str, Any]:
    """Na Vercel, cada requisicao abre a propria conexao.

    A Vercel pausa a API entre as requisicoes, e as conexoes guardadas morrem nesse tempo: a
    requisicao seguinte recebia erro 500. Quem reaproveita as conexoes e o pooler do Supabase.
    """
    if ambiente != "development":
        return {"poolclass": NullPool}
    return {"pool_pre_ping": True, "pool_size": 5, "max_overflow": 10, "pool_recycle": 1800}


engine = create_async_engine(
    settings.DATABASE_URL,
    connect_args={
        "statement_cache_size": 0,
        "prepared_statement_cache_size": 0,
        # O pooler divide uma conexao entre varias instancias da API. Com os nomes padrao
        # (1, 2, 3...), os comandos de uma instancia colidem com os de outra.
        "prepared_statement_name_func": lambda: f"__asyncpg_{uuid4()}__",
    },
    **opcoes_do_pool(settings.ENVIRONMENT),
)


class AuditedSession(Session):
    """Sessao que informa ao banco quem esta fazendo a mudanca (session.info["user_id"])."""


@event.listens_for(AuditedSession, "after_begin")
def set_audit_user(session: Session, _transaction: SessionTransaction, connection: Connection) -> None:
    # Os gatilhos de auditoria leem app.current_user_id. O valor e definido a cada transacao e
    # vale so dentro dela (true): cada commit devolve a conexao ao pool, e a proxima transacao
    # pode usar outra. Preso a conexao, o valor de uma pessoa vazaria para a requisicao de outra.
    connection.execute(
        text("SELECT set_config('app.current_user_id', :user_id, true)"),
        {"user_id": session.info.get("user_id", "")},
    )


AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    sync_session_class=AuditedSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db(
    current_user: CurrentUser | None = Depends(get_optional_user),
) -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        if current_user is not None:
            session.info["user_id"] = current_user.id
        yield session
