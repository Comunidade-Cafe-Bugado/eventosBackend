"""O servico confirma a gravacao uma vez, antes de responder: ou grava tudo, ou nada.

Aqui a API e o teste usam sessoes diferentes. Sem o commit, o teste nao encontra os dados.
"""

import uuid
from unittest.mock import patch

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.comunidade import Comunidade
from app.models.evento import Evento
from app.models.evento_tag import EventoTag
from app.models.tag import Tag
from app.rbac.roles import Role
from app.repositories.tag_repository import TagRepository
from tests.integration.conftest import cria_usuario

pytestmark = pytest.mark.integration


@pytest.fixture
async def login(db_session: AsyncSession) -> dict[str, str]:
    cabecalho, _ = await cria_usuario(db_session, Role.SUPER_ADMIN, "dona@example.com")
    return cabecalho


@pytest.fixture
async def evento_com_tag(db_session: AsyncSession) -> tuple[uuid.UUID, uuid.UUID]:
    """Evento com a tag "Python", e uma tag "Java" ainda sem uso. Devolve os ids do evento e da "Java"."""
    evento = Evento(
        nome="Meetup",
        slug="meetup",
        data_evento="25/12/2099",
        horario="19:00",
        periodo="Noturno",
        dia_semana="Sexta",
        link="https://example.com",
    )
    python, java = Tag(nome="Python"), Tag(nome="Java")
    db_session.add_all([evento, python, java])
    await db_session.flush()
    db_session.add(EventoTag(evento_id=evento.id, tag_id=python.id))
    await db_session.commit()
    return evento.id, java.id


async def nomes(db_session: AsyncSession, modelo: type[Tag] | type[Comunidade]) -> list[str]:
    return list(await db_session.scalars(select(modelo.nome).order_by(modelo.nome)))


async def tags_do_evento(db_session: AsyncSession, evento_id: uuid.UUID) -> list[str]:
    consulta = select(Tag.nome).join(EventoTag).where(EventoTag.evento_id == evento_id).order_by(Tag.nome)
    return list(await db_session.scalars(consulta))


@pytest.mark.parametrize(("rota", "modelo"), [("/tags", Tag), ("/communities", Comunidade)])
async def test_criar_editar_e_excluir_ficam_gravados(
    client: AsyncClient, db_session: AsyncSession, login, rota, modelo
):
    criado = await client.post(rota, json={"nome": "Python"}, headers=login)
    assert criado.status_code == 201, criado.text
    assert await nomes(db_session, modelo) == ["Python"]

    item = f"{rota}/{criado.json()['id']}"
    editado = await client.put(item, json={"nome": "Python Brasil"}, headers=login)
    assert editado.status_code == 200, editado.text
    assert editado.json()["nome"] == "Python Brasil"
    assert await nomes(db_session, modelo) == ["Python Brasil"]

    assert (await client.delete(item, headers=login)).status_code == 204
    assert await nomes(db_session, modelo) == []


async def test_comunidade_com_nome_repetido_responde_409(
    client: AsyncClient, db_session: AsyncSession, login
):
    for esperado in (201, 409):
        resposta = await client.post("/communities", json={"nome": "Cafe Bugado"}, headers=login)
        assert resposta.status_code == esperado, resposta.text

    assert await nomes(db_session, Comunidade) == ["Cafe Bugado"]


async def test_trocar_as_tags_do_evento_fica_gravado(
    client: AsyncClient, db_session: AsyncSession, login, evento_com_tag
):
    evento_id, java = evento_com_tag

    resposta = await client.put(f"/events/{evento_id}/tags", json={"tag_ids": [str(java)]}, headers=login)

    assert resposta.status_code == 200, resposta.text
    assert [tag["nome"] for tag in resposta.json()] == ["Java"]
    assert await tags_do_evento(db_session, evento_id) == ["Java"]


async def test_falha_ao_trocar_as_tags_mantem_as_antigas(
    client: AsyncClient, db_session: AsyncSession, login, evento_com_tag
):
    evento_id, java = evento_com_tag

    with (
        patch.object(TagRepository, "get_tags_for_evento", side_effect=SQLAlchemyError("falha")),
        pytest.raises(SQLAlchemyError),
    ):
        await client.put(f"/events/{evento_id}/tags", json={"tag_ids": [str(java)]}, headers=login)

    assert await tags_do_evento(db_session, evento_id) == ["Python"]
