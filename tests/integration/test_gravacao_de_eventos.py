"""O servico confirma a gravacao uma vez, antes de responder: ou grava tudo, ou nada.

Aqui a API e o teste usam sessoes diferentes. Sem o commit, o teste nao encontra os dados.
"""

from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.evento import Evento
from app.rbac.roles import Role
from app.repositories.evento_repository import EventoRepository
from tests.integration.conftest import cria_usuario

pytestmark = pytest.mark.integration

IMAGEM = "https://exemplo.supabase.co/storage/v1/object/public/imagens/eventos/foto.webp"
EVENTO = {
    "nome": "Meetup",
    "data_evento": "25/12/2099",
    "horario": "19:00",
    "periodo": "Noturno",
    "dia_semana": "Sexta",
    "link": "https://example.com",
    "status": "rascunho",
}


@pytest.fixture
async def login(db_session: AsyncSession) -> dict[str, str]:
    cabecalho, _ = await cria_usuario(db_session, Role.SUPER_ADMIN, "dona@example.com")
    return cabecalho


@pytest.fixture
async def rota(db_session: AsyncSession) -> str:
    """Rota de um evento em analise e com imagem."""
    evento = Evento(**{**EVENTO, "status": "em_analise"}, slug="meetup", imagem=IMAGEM)
    db_session.add(evento)
    await db_session.commit()
    return f"/events/{evento.id}"


@pytest.fixture
def remove_file():
    with patch("app.integrations.supabase_storage.remove_file", new_callable=AsyncMock) as remove:
        yield remove


async def gravado(db_session: AsyncSession, *colunas) -> list[tuple]:
    return [tuple(linha) for linha in await db_session.execute(select(*colunas))]


async def test_evento_criado_editado_publicado_e_excluido_fica_gravado(
    client: AsyncClient, db_session: AsyncSession, login
):
    criado = await client.post("/events", json=EVENTO, headers=login)
    assert criado.status_code == 201, criado.text
    assert await gravado(db_session, Evento.nome, Evento.status) == [("Meetup", "rascunho")]

    rota = f"/events/{criado.json()['id']}"
    editado = await client.put(rota, json={"nome": "Meetup 2"}, headers=login)
    assert editado.status_code == 200, editado.text
    assert editado.json()["slug"] == "meetup-2"
    assert await gravado(db_session, Evento.nome, Evento.slug) == [("Meetup 2", "meetup-2")]

    assert (await client.post(f"{rota}/publish", headers=login)).status_code == 200
    assert await gravado(db_session, Evento.status) == [("publicado",)]

    assert (await client.delete(rota, headers=login)).status_code == 204
    assert await gravado(db_session, Evento.id) == []


@pytest.mark.parametrize(
    ("acao", "corpo", "esperado"),
    [
        ("approve", None, ("publicado", None)),
        ("reject", {"motivo": "Faltou o link"}, ("recusado", "Faltou o link")),
    ],
)
async def test_revisao_fica_gravada(
    client: AsyncClient, db_session: AsyncSession, login, rota, acao, corpo, esperado
):
    resposta = await client.post(f"{rota}/{acao}", json=corpo, headers=login)

    assert resposta.status_code == 200, resposta.text
    assert await gravado(db_session, Evento.status, Evento.motivo_recusa) == [esperado]


async def test_imagem_enviada_fica_gravada(client: AsyncClient, db_session: AsyncSession, login, rota):
    nova = IMAGEM.replace("foto", "nova")
    with patch("app.services.evento_service.upload_file", return_value=nova):
        resposta = await client.post(
            f"{rota}/image", files={"file": ("a.png", b"imagem", "image/png")}, headers=login
        )

    assert resposta.status_code == 200, resposta.text
    assert await gravado(db_session, Evento.imagem) == [(nova,)]


async def test_excluir_a_imagem_apaga_do_banco_e_do_storage(
    client: AsyncClient, db_session: AsyncSession, login, rota, remove_file
):
    assert (await client.delete(f"{rota}/image", headers=login)).status_code == 200

    remove_file.assert_awaited_once_with("eventos/foto.webp")
    assert await gravado(db_session, Evento.imagem) == [(None,)]


async def test_se_o_banco_recusar_a_exclusao_da_imagem_o_arquivo_continua(
    client: AsyncClient, db_session: AsyncSession, login, rota, remove_file
):
    with (
        patch.object(EventoRepository, "update", side_effect=SQLAlchemyError("falha")),
        pytest.raises(SQLAlchemyError),
    ):
        await client.delete(f"{rota}/image", headers=login)

    remove_file.assert_not_awaited()
    assert await gravado(db_session, Evento.imagem) == [(IMAGEM,)]


async def test_se_o_storage_falhar_o_evento_continua_com_a_imagem(
    client: AsyncClient, db_session: AsyncSession, login, rota, remove_file
):
    remove_file.side_effect = RuntimeError("storage fora do ar")

    with pytest.raises(RuntimeError):
        await client.delete(f"{rota}/image", headers=login)

    assert await gravado(db_session, Evento.imagem) == [(IMAGEM,)]
