"""Testes no Postgres de verdade, com o mesmo schema, gatilhos e migrations de producao.

So rodam com TEST_DATABASE_URL definida (ver CONTRIBUTING.md). O banco e apagado e recriado a
cada execucao, por isso so aceita um banco deste computador com o nome terminado em "_teste".
"""

import asyncio
import os
import subprocess
import sys
import uuid
from collections.abc import AsyncGenerator
from pathlib import Path

import asyncpg
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.db.session import AsyncSessionLocal
from app.main import app
from app.rbac.roles import Role
from tests.conftest import make_token

RAIZ = Path(__file__).parents[2]
SCHEMA = RAIZ / "docker" / "local" / "db" / "schema.sql"
# Em producao, estas partes sao criadas pelo Supabase.
AUTH = """
CREATE SCHEMA auth;
CREATE TABLE auth.users (id uuid PRIMARY KEY, email text);
CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE AS 'SELECT NULL::uuid';
"""


def confere_banco(url: str) -> None:
    destino = make_url(url)
    if destino.host not in {"localhost", "127.0.0.1"} or not (destino.database or "").endswith("_teste"):
        pytest.exit('TEST_DATABASE_URL deve ser um banco local com o nome terminado em "_teste".', 1)


async def _recria_banco(url: str) -> None:
    destino = make_url(url).set(drivername="postgresql")
    servidor = await asyncpg.connect(destino.set(database="postgres").render_as_string(hide_password=False))
    try:
        await servidor.execute(f'DROP DATABASE IF EXISTS "{destino.database}" WITH (FORCE)')
        await servidor.execute(f'CREATE DATABASE "{destino.database}"')
    finally:
        await servidor.close()

    banco = await asyncpg.connect(destino.render_as_string(hide_password=False))
    try:
        await banco.execute(AUTH + SCHEMA.read_text(encoding="utf-8"))
    finally:
        await banco.close()


def alembic(url: str, *comando: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "alembic", *comando],
        cwd=RAIZ,
        env={**os.environ, "DATABASE_URL": url},
        capture_output=True,
        text=True,
    )


@pytest.fixture(scope="session")
def banco_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL nao definida")
    confere_banco(url)
    asyncio.run(_recria_banco(url))
    resultado = alembic(url, "upgrade", "head")
    assert resultado.returncode == 0, resultado.stderr
    return url


@pytest.fixture(autouse=True)
def _mock_get_emails():
    """Desliga o mock do conftest principal: aqui a tabela auth.users existe."""


@pytest_asyncio.fixture
async def db_session(banco_url: str, monkeypatch) -> AsyncGenerator[AsyncSession, None]:
    engine = create_async_engine(banco_url, poolclass=NullPool)
    # A API usa o proprio get_db, com a sessao que informa o autor aos gatilhos.
    monkeypatch.setitem(AsyncSessionLocal.kw, "bind", engine)
    async with engine.begin() as conexao:
        tabelas = await conexao.scalars(
            text(
                "SELECT format('%I.%I', schemaname, tablename) FROM pg_tables "
                "WHERE schemaname IN ('public', 'auth') AND tablename <> 'alembic_version'"
            )
        )
        await conexao.execute(text(f"TRUNCATE {', '.join(tabelas)} CASCADE"))
    async with AsyncSessionLocal() as sessao:
        yield sessao
    await engine.dispose()


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as cliente:
        yield cliente


async def cria_usuario(db_session: AsyncSession, papel: Role, email: str) -> tuple[dict[str, str], str]:
    """Cria a conta e devolve o cabecalho de login e o id."""
    token, user_id = make_token(email=email)
    await db_session.execute(
        text("INSERT INTO auth.users (id, email) VALUES (:id, :email)"),
        {"id": uuid.UUID(user_id), "email": email},
    )
    await db_session.execute(
        text("INSERT INTO user_roles (user_id, role) VALUES (:id, CAST(:papel AS app_role))"),
        {"id": uuid.UUID(user_id), "papel": papel.value},
    )
    await db_session.commit()
    return {"Authorization": f"Bearer {token}"}, user_id
