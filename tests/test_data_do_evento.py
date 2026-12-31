import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.evento import Evento
from app.rbac.roles import Role
from tests.conftest import make_token, set_user_role

pytestmark = pytest.mark.asyncio

EVENTO = {
    "nome": "Meetup Python",
    "data_evento": "25/12/2099",
    "horario": "19:00",
    "periodo": "Noturno",
    "dia_semana": "Sexta",
    "link": "https://example.com",
    "status": "publicado",
}
NAO_EXISTE = "data_evento não existe no calendário"
FORMATO = "data_evento deve estar no formato DD/MM/YYYY"
PASSADO = "data_evento não pode ser uma data no passado"
RECUSADAS = [
    ("31/02/2099", NAO_EXISTE),
    ("29/02/2099", NAO_EXISTE),
    ("31/04/2099", NAO_EXISTE),
    ("00/01/2099", NAO_EXISTE),
    ("99/99/2099", NAO_EXISTE),
    ("01/01/0000", NAO_EXISTE),
    ("2099-12-25", FORMATO),
    ("25/12/2099\n", FORMATO),
    ("01/01/2020", PASSADO),
]


async def _headers(db_session: AsyncSession) -> dict[str, str]:
    token, user_id = make_token()
    await set_user_role(db_session, user_id, Role.ADMIN)
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize(("data", "mensagem"), RECUSADAS)
async def test_criar_recusa_data_invalida(
    client: AsyncClient, db_session: AsyncSession, data: str, mensagem: str
):
    headers = await _headers(db_session)
    response = await client.post("/events", json={**EVENTO, "data_evento": data}, headers=headers)
    assert response.status_code == 422
    assert mensagem in response.text


@pytest.mark.parametrize(("data", "mensagem"), RECUSADAS)
async def test_editar_recusa_data_invalida(
    client: AsyncClient, db_session: AsyncSession, data: str, mensagem: str
):
    headers = await _headers(db_session)
    evento = (await client.post("/events", json=EVENTO, headers=headers)).json()
    url = f"/events/{evento['id']}"
    response = await client.put(url, json={"data_evento": data}, headers=headers)
    assert response.status_code == 422
    assert mensagem in response.text


async def test_aceita_29_de_fevereiro_em_ano_bissexto(client: AsyncClient, db_session: AsyncSession):
    headers = await _headers(db_session)
    payload = {**EVENTO, "data_evento": "29/02/2096"}
    response = await client.post("/events", json=payload, headers=headers)
    assert response.status_code == 201
    assert response.json()["data_evento"] == "29/02/2096"


async def test_evento_antigo_com_data_que_nao_existe_continua_abrindo(
    client: AsyncClient, db_session: AsyncSession
):
    db_session.add(Evento(**{**EVENTO, "data_evento": "31/02/2099"}, slug="evento-antigo"))
    await db_session.commit()
    response = await client.get("/events/slug/evento-antigo")
    assert response.status_code == 200
    assert response.json()["data_evento"] == "31/02/2099"
