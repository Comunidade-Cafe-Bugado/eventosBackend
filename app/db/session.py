from collections.abc import AsyncGenerator

from fastapi import Depends
from sqlalchemy import Connection, event, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session, SessionTransaction

from app.core.config import settings
from app.core.security import CurrentUser, get_optional_user

engine = create_async_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
    pool_recycle=1800,
    future=True,
    connect_args={
        "statement_cache_size": 0,
        "prepared_statement_cache_size": 0,
    },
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
