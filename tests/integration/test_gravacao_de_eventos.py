"""O servico confirma a gravacao uma vez, antes de responder: ou grava tudo, ou nada.

Aqui a API e o teste usam sessoes diferentes. Sem o commit, o teste nao encontra os dados.
"""

from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.contribuinte import Contribuinte
from app.models.evento import Evento
from app.models.galeria import GaleriaAlbum, GaleriaFoto
from app.rbac.roles import Role
from app.repositories.evento_repository import EventoRepository
from tests.integration.conftest import cria_usuario

pytestmark = pytest.mark.integration

IMAGEM = f"{settings.SUPABASE_URL}/storage/v1/object/public/imagens/eventos/foto.webp"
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
    with patch("app.services.evento_service.remove_file", new_callable=AsyncMock) as remove:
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


NOVA = IMAGEM.replace("foto", "nova")


async def envia_imagem(client: AsyncClient, rota: str, login):
    with patch("app.services.evento_service.upload_file", return_value=NOVA):
        return await client.post(
            f"{rota}/image", files={"file": ("a.png", b"imagem", "image/png")}, headers=login
        )


async def test_enviar_outra_imagem_grava_a_nova_e_apaga_a_antiga(
    client: AsyncClient, db_session: AsyncSession, login, rota, remove_file
):
    resposta = await envia_imagem(client, rota, login)

    assert resposta.status_code == 200, resposta.text
    assert await gravado(db_session, Evento.imagem) == [(NOVA,)]
    remove_file.assert_awaited_once_with("eventos/foto.webp")


@pytest.mark.parametrize("imagem", [NOVA, None])
async def test_trocar_a_imagem_ao_editar_apaga_a_antiga(
    client: AsyncClient, login, rota, remove_file, imagem
):
    assert (await client.put(rota, json={"imagem": imagem}, headers=login)).status_code == 200

    remove_file.assert_awaited_once_with("eventos/foto.webp")


async def test_editar_sem_trocar_a_imagem_mantem_o_arquivo(client: AsyncClient, login, rota, remove_file):
    corpo = {"horario": "20:00", "imagem": IMAGEM}
    assert (await client.put(rota, json=corpo, headers=login)).status_code == 200

    remove_file.assert_not_awaited()


async def test_excluir_o_evento_apaga_a_imagem(
    client: AsyncClient, db_session: AsyncSession, login, rota, remove_file
):
    assert (await client.delete(rota, headers=login)).status_code == 204

    remove_file.assert_awaited_once_with("eventos/foto.webp")
    assert await gravado(db_session, Evento.id) == []


@pytest.mark.parametrize("acao", ["envia", "edita", "exclui_imagem", "exclui_evento"])
@pytest.mark.parametrize(
    "caso",
    ["outro_evento", "descricao", "galeria", "contribuinte", "outro_projeto", "outra_pasta"],
)
async def test_arquivo_em_uso_ou_de_outro_lugar_nao_e_apagado(
    client: AsyncClient, db_session: AsyncSession, login, rota, remove_file, acao, caso
):
    if caso == "outro_evento":
        db_session.add(Evento(**{**EVENTO, "nome": "Outro"}, slug="outro", imagem=IMAGEM))
    elif caso == "descricao":
        db_session.add(Evento(**{**EVENTO, "nome": "Outro"}, slug="outro", descricao=f"![]({IMAGEM})"))
    elif caso == "galeria":
        db_session.add(GaleriaAlbum(fotos=[GaleriaFoto(url=IMAGEM)]))
    elif caso == "contribuinte":
        db_session.add(Contribuinte(nome="C", github_username="c", avatar_url=IMAGEM, github_url="g"))
    else:
        outra = {
            "outro_projeto": IMAGEM.replace(settings.SUPABASE_URL, "https://exemplo.supabase.co"),
            "outra_pasta": IMAGEM.replace("/eventos/", "/galeria/"),
        }[caso]
        await db_session.execute(update(Evento).values(imagem=outra))
    await db_session.commit()

    if acao == "envia":
        resposta = await envia_imagem(client, rota, login)
    elif acao == "edita":
        resposta = await client.put(rota, json={"imagem": None}, headers=login)
    else:
        resposta = await client.delete(rota + ("/image" if acao == "exclui_imagem" else ""), headers=login)

    assert resposta.status_code in (200, 204), resposta.text
    remove_file.assert_not_awaited()


async def test_se_o_banco_recusar_a_troca_a_imagem_antiga_continua(
    client: AsyncClient, db_session: AsyncSession, login, rota, remove_file
):
    with (
        patch.object(AsyncSession, "commit", side_effect=SQLAlchemyError("falha")),
        pytest.raises(SQLAlchemyError),
    ):
        await envia_imagem(client, rota, login)

    remove_file.assert_not_awaited()
    assert await gravado(db_session, Evento.imagem) == [(IMAGEM,)]


async def test_se_o_storage_falhar_a_troca_continua_valendo(
    client: AsyncClient, db_session: AsyncSession, login, rota, remove_file
):
    remove_file.side_effect = RuntimeError("storage fora do ar")

    assert (await envia_imagem(client, rota, login)).status_code == 200
    assert await gravado(db_session, Evento.imagem) == [(NOVA,)]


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
