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


@pytest.mark.parametrize("rota", ["/events", "/events/metrics"])
@pytest.mark.parametrize("filtro", ["date_from", "date_to"])
async def test_filtro_com_data_invalida_e_recusado(
    client: AsyncClient, db_session: AsyncSession, rota: str, filtro: str
):
    headers = await _headers(db_session)
    for valor, status in (("abc", 422), ("2099-02-31", 422), ("2099-02-28", 200)):
        response = await client.get(rota, params={filtro: valor}, headers=headers)
        assert response.status_code == status, valor


async def test_periodo_inclui_o_primeiro_e_o_ultimo_dia(client: AsyncClient, db_session: AsyncSession):
    headers = await _headers(db_session)
    for data in ("30/11/2099", "01/12/2099", "31/12/2099", "01/01/2100"):
        payload = {**EVENTO, "nome": data, "data_evento": data}
        assert (await client.post("/events", json=payload, headers=headers)).status_code == 201

    periodo = {"date_from": "2099-12-01", "date_to": "2099-12-31"}
    pagina = (await client.get("/events", params=periodo, headers=headers)).json()
    metricas = (await client.get("/events/metrics", params=periodo, headers=headers)).json()

    assert {item["data_evento"] for item in pagina["items"]} == {"01/12/2099", "31/12/2099"}
    assert metricas["evolucao_mensal"] == [{"ano_mes": "2099-12", "total": 2}]
    assert metricas["media_eventos_por_semana"] == round(2 / (30 / 7), 2)
