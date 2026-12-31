from datetime import date

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLog
from app.models.evento import Evento
from app.rbac.roles import Role
from tests.integration.conftest import alembic, cria_usuario

pytestmark = pytest.mark.integration

EVENTO = {
    "nome": "Meetup Python",
    "data_evento": "25/12/2099",
    "horario": "19:00",
    "periodo": "Noturno",
    "dia_semana": "Sexta",
    "link": "https://example.com",
}


async def _data(db_session: AsyncSession) -> date | None:
    return await db_session.scalar(select(Evento.data_evento_date))


async def test_banco_acompanha_a_data_ao_criar_e_editar(client: AsyncClient, db_session: AsyncSession):
    login, _ = await cria_usuario(db_session, Role.ADMIN, "admin@example.com")

    criado = await client.post("/events", json=EVENTO, headers=login)
    assert criado.status_code == 201, criado.text
    assert "data_evento_date" not in criado.json()
    assert await _data(db_session) == date(2099, 12, 25)

    url = f"/events/{criado.json()['id']}"
    editado = await client.put(url, json={"data_evento": "29/02/2096"}, headers=login)
    assert editado.status_code == 200, editado.text
    assert await _data(db_session) == date(2096, 2, 29)

    edicao = await db_session.scalar(select(AuditLog).where(AuditLog.action == "UPDATE"))
    assert edicao is not None
    assert edicao.changes["data_evento"] == {"before": "25/12/2099", "after": "29/02/2096"}


async def _insere(db_session: AsyncSession, data: str) -> None:
    await db_session.execute(
        text(
            "INSERT INTO eventos (nome, slug, data_evento, horario, dia_semana, periodo, link) "
            "VALUES ('E', 'e', :data, '19:00', 'Sexta', 'Noturno', 'https://example.com')"
        ),
        {"data": data},
    )


async def test_banco_recusa_data_que_nao_existe(db_session: AsyncSession):
    with pytest.raises(DBAPIError, match="date field value out of range"):
        await _insere(db_session, "31/02/2099")


async def test_formato_desconhecido_fica_sem_data(db_session: AsyncSession):
    await _insere(db_session, "a definir")
    assert await _data(db_session) is None


async def test_migracao_preenche_eventos_antigos_e_volta(banco_url: str, db_session: AsyncSession):
    for destino in ("downgrade", "0009"), ("upgrade", "head"):
        if destino[0] == "upgrade":
            await _insere(db_session, "01/03/2020")
            await db_session.commit()
        resultado = alembic(banco_url, *destino)
        assert resultado.returncode == 0, resultado.stderr
    assert await _data(db_session) == date(2020, 3, 1)
