import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLog
from app.models.comunidade import Comunidade
from app.models.tag import Tag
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
    "status": "publicado",
}


async def auditoria(db_session: AsyncSession, entidade: str) -> list[AuditLog]:
    resultado = await db_session.scalars(
        select(AuditLog).where(AuditLog.entity == entidade).order_by(AuditLog.created_at)
    )
    return list(resultado)


def test_models_iguais_ao_banco(banco_url: str):
    resultado = alembic(banco_url, "check")

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr


async def test_criar_e_editar_evento_registra_autor_e_mudanca(client: AsyncClient, db_session: AsyncSession):
    login, user_id = await cria_usuario(db_session, Role.ADMIN, "admin@example.com")

    criado = await client.post("/events", json=EVENTO, headers=login)
    assert criado.status_code == 201, criado.text
    evento_id = criado.json()["id"]
    editado = await client.put(f"/events/{evento_id}", json={"horario": "20:00"}, headers=login)
    assert editado.status_code == 200, editado.text

    criacao, edicao = await auditoria(db_session, "eventos")
    assert criado.json()["created_by"] == user_id
    assert (criacao.action, criacao.entity_id, str(criacao.user_id)) == ("INSERT", evento_id, user_id)
    assert criacao.changes["new_record"]["nome"] == "Meetup Python"
    assert (edicao.action, str(edicao.user_id)) == ("UPDATE", user_id)
    assert edicao.changes == {"horario": {"before": "19:00", "after": "20:00"}}


async def test_nome_repetido_devolve_conflito(client: AsyncClient, db_session: AsyncSession):
    login, _ = await cria_usuario(db_session, Role.ADMIN, "admin@example.com")

    respostas = [await client.post("/communities", json={"nome": "PyBR"}, headers=login) for _ in range(2)]

    assert [r.status_code for r in respostas] == [201, 409]


async def test_cada_pessoa_fica_com_a_propria_autoria(client: AsyncClient, db_session: AsyncSession):
    ana, ana_id = await cria_usuario(db_session, Role.ADMIN, "ana@example.com")
    bia, bia_id = await cria_usuario(db_session, Role.ADMIN, "bia@example.com")

    for login, nome in ((ana, "Da Ana"), (bia, "Da Bia")):
        assert (await client.post("/communities", json={"nome": nome}, headers=login)).status_code == 201
        assert (await client.post("/tags", json={"nome": nome}, headers=login)).status_code == 201

    esperado = {"Da Ana": uuid.UUID(ana_id), "Da Bia": uuid.UUID(bia_id)}
    for model in (Comunidade, Tag):
        linhas = await db_session.execute(select(model.nome, model.created_by))
        assert {nome: autor for nome, autor in linhas} == esperado


async def test_resumo_do_painel(client: AsyncClient, db_session: AsyncSession):
    login, _ = await cria_usuario(db_session, Role.ADMIN, "admin@example.com")
    await client.post("/events", json=EVENTO, headers=login)

    resposta = await client.get("/dashboard/summary", headers=login)

    assert resposta.status_code == 200, resposta.text
    dados = resposta.json()
    assert (dados["eventos"]["total"], dados["eventos"]["meus_eventos"], dados["usuarios"]) == (1, 1, 1)
    assert [e["nome"] for e in dados["proximos_eventos"]] == ["Meetup Python"]
    assert dados["atividade_recente"]


async def test_metricas_de_eventos(client: AsyncClient, db_session: AsyncSession):
    login, _ = await cria_usuario(db_session, Role.ADMIN, "dona@example.com")
    evento = await client.post("/events", json=EVENTO, headers=login)
    tag = await client.post("/tags", json={"nome": "Python"}, headers=login)
    tags = {"tag_ids": [tag.json()["id"]]}
    assert (
        await client.put(f"/events/{evento.json()['id']}/tags", json=tags, headers=login)
    ).status_code == 200

    periodo = {"date_from": "2099-12-01", "date_to": "2099-12-31"}
    resposta = await client.get("/events/metrics", params=periodo, headers=login)

    assert resposta.status_code == 200, resposta.text
    dados = resposta.json()
    assert dados["total_eventos"] == 1
    assert dados["por_periodo"] == [{"periodo": "Noturno", "total": 1}]
    assert dados["evolucao_mensal"] == [{"ano_mes": "2099-12", "total": 1}]
    assert [(t["nome"], t["total"]) for t in dados["top_tags"]] == [("Python", 1)]

    fora = {"date_from": "2100-01-01"}
    assert (await client.get("/events/metrics", params=fora, headers=login)).json()["total_eventos"] == 0


async def test_auditoria_lista_cada_pessoa_uma_vez(client: AsyncClient, db_session: AsyncSession):
    login, com_perfil = await cria_usuario(db_session, Role.SUPER_ADMIN, "dona@example.com")
    outro_login, sem_perfil = await cria_usuario(db_session, Role.ADMIN, "ana@example.com")
    await client.put("/users/me/profile", json={"nome": "Dona"}, headers=login)
    for nome, autor in (("A", login), ("B", login), ("C", outro_login)):
        assert (await client.post("/tags", json={"nome": nome}, headers=autor)).status_code == 201

    resposta = await client.get("/audit-logs/users", headers=login)

    assert resposta.status_code == 200, resposta.text
    pessoas = [(p["user_id"], p["nome"], p["email"]) for p in resposta.json()]
    assert sorted(pessoas, key=lambda p: p[2]) == [
        (sem_perfil, None, "ana@example.com"),
        (com_perfil, "Dona", "dona@example.com"),
    ]


async def test_lista_de_usuarios_traz_o_email(client: AsyncClient, db_session: AsyncSession):
    login, _ = await cria_usuario(db_session, Role.SUPER_ADMIN, "dona@example.com")

    resposta = await client.get("/users", headers=login)

    assert resposta.status_code == 200, resposta.text
    assert "dona@example.com" in resposta.text


@pytest.mark.parametrize(
    "comando",
    [
        "INSERT INTO eventos (nome, slug, data_evento, horario, dia_semana, periodo, link) "
        "VALUES ('a', 'a', '01/01/2099', '10:00', 'Quinta', 'Madrugada', 'https://example.com')",
        "INSERT INTO eventos (nome, slug, data_evento, horario, dia_semana, link) "
        "VALUES ('a', 'a', '01/01/2099', '10:00', 'Quinta', 'https://example.com')",
        "INSERT INTO user_roles (user_id, role) VALUES (gen_random_uuid(), 'participante')",
    ],
    ids=["periodo invalido", "sem periodo", "usuario inexistente"],
)
async def test_banco_recusa_dado_invalido(db_session: AsyncSession, comando: str):
    with pytest.raises(IntegrityError):
        await db_session.execute(text(comando))


async def test_banco_recusa_papel_inexistente(db_session: AsyncSession):
    with pytest.raises(DBAPIError, match="app_role"):
        await db_session.execute(text("SELECT CAST('dono' AS app_role)"))
