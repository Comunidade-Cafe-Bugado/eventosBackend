"""O servico confirma a gravacao uma vez, antes de responder: ou grava tudo, ou nada.

Aqui a API e o teste usam sessoes diferentes. Sem o commit, o teste nao encontra os dados.
"""

import uuid
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user_profile import UserProfile
from app.models.user_role import UserRole
from app.rbac.roles import Role
from app.repositories.user_repository import UserRepository
from tests.integration.conftest import cria_usuario

pytestmark = pytest.mark.integration

CADASTRO = {
    "nome": "Ana",
    "sobrenome": "Silva",
    "email": "ana@example.com",
    "senha": "senha123",
    "confirma_senha": "senha123",
    "data_nascimento": "1995-05-10",
    "github": "anasilva",
    "linkedin": "https://www.linkedin.com/in/anasilva",
}
OAUTH = {"code": "codigo", "provider": "github"}


@pytest.fixture
async def conta_nova(db_session: AsyncSession):
    """Conta que o Supabase acabou de criar: existe em auth.users, sem perfil e sem papel."""
    user_id = uuid.uuid4()
    await db_session.execute(
        text("INSERT INTO auth.users (id, email) VALUES (:id, 'ana@example.com')"), {"id": user_id}
    )
    await db_session.commit()

    usuario = SimpleNamespace(
        id=str(user_id),
        email="ana@example.com",
        user_metadata={"full_name": "Ana Silva"},
        app_metadata={"provider": "github"},
    )
    sessao = SimpleNamespace(access_token="acesso", refresh_token="renovacao", expires_in=3600)
    supabase = Mock()
    supabase.auth.sign_up.return_value = SimpleNamespace(user=usuario)
    supabase.auth.sign_in_with_password.return_value = SimpleNamespace(session=sessao)
    supabase.auth.exchange_code_for_session.return_value = SimpleNamespace(user=usuario, session=sessao)
    with patch("app.services.auth_service.get_supabase_client", return_value=supabase):
        yield user_id


async def gravado(db_session: AsyncSession, user_id: uuid.UUID) -> tuple[str | None, Role | None]:
    """Nome do perfil e papel que estao no banco."""
    nome = await db_session.scalar(select(UserProfile.nome).where(UserProfile.user_id == user_id))
    papel = await db_session.scalar(select(UserRole.role).where(UserRole.user_id == user_id))
    return nome, papel


async def test_cadastro_grava_perfil_e_papel(client: AsyncClient, db_session: AsyncSession, conta_nova):
    resposta = await client.post("/auth/register", json=CADASTRO)

    assert resposta.status_code == 201, resposta.text
    assert await gravado(db_session, conta_nova) == ("Ana", Role.PARTICIPANTE)


async def test_cadastro_com_falha_no_papel_nao_deixa_perfil(
    client: AsyncClient, db_session: AsyncSession, conta_nova
):
    with patch.object(UserRepository, "upsert_role", side_effect=SQLAlchemyError("falha")):
        resposta = await client.post("/auth/register", json=CADASTRO)

    assert resposta.status_code == 400
    assert await gravado(db_session, conta_nova) == (None, None)


async def test_primeiro_login_social_grava_perfil_e_papel(
    client: AsyncClient, db_session: AsyncSession, conta_nova
):
    resposta = await client.post("/auth/oauth/callback", json=OAUTH)

    assert resposta.status_code == 200, resposta.text
    assert await gravado(db_session, conta_nova) == ("Ana", Role.PARTICIPANTE)


async def test_primeiro_login_social_com_falha_no_perfil_nao_deixa_papel(
    client: AsyncClient, db_session: AsyncSession, conta_nova
):
    with (
        patch.object(UserRepository, "upsert_profile", side_effect=SQLAlchemyError("falha")),
        pytest.raises(SQLAlchemyError),
    ):
        await client.post("/auth/oauth/callback", json=OAUTH)

    assert await gravado(db_session, conta_nova) == (None, None)


async def test_troca_e_remocao_de_papel_ficam_gravadas(client: AsyncClient, db_session: AsyncSession):
    login, _ = await cria_usuario(db_session, Role.SUPER_ADMIN, "dona@example.com")
    _, alvo = await cria_usuario(db_session, Role.PARTICIPANTE, "ana@example.com")
    alvo_id = uuid.UUID(alvo)

    resposta = await client.put(f"/users/{alvo}/role", json={"role": "moderador"}, headers=login)
    assert resposta.status_code == 200, resposta.text
    assert (await gravado(db_session, alvo_id))[1] == Role.MODERADOR

    assert (await client.delete(f"/users/{alvo}/role", headers=login)).status_code == 204
    assert (await gravado(db_session, alvo_id))[1] is None


async def test_perfil_criado_e_editado_fica_gravado(client: AsyncClient, db_session: AsyncSession):
    login, user_id = await cria_usuario(db_session, Role.PARTICIPANTE, "ana@example.com")

    for nome in ("Ana", "Ana Maria"):
        resposta = await client.put("/users/me/profile", json={"nome": nome}, headers=login)
        assert resposta.status_code == 200, resposta.text
        assert resposta.json()["nome"] == nome
        assert (await gravado(db_session, uuid.UUID(user_id)))[0] == nome
