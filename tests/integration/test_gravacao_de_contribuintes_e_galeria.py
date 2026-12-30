"""O servico confirma a gravacao uma vez, antes de responder: ou grava tudo, ou nada.

Aqui a API e o teste usam sessoes diferentes. Sem o commit, o teste nao encontra os dados.
"""

import uuid
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.comunidade import Comunidade
from app.models.contribuinte import Contribuinte
from app.models.galeria import GaleriaAlbum, GaleriaFoto
from app.rbac.roles import Role
from app.repositories.contribuinte_repository import ContribuinteRepository
from app.repositories.galeria_repository import GaleriaRepository
from tests.integration.conftest import cria_usuario

pytestmark = pytest.mark.integration

ARQUIVO = "galeria/album/foto.webp"
CONTRIBUINTE = {
    "github_username": "octocat",
    "nome": "Octocat",
    "avatar_url": "https://example.com/octocat.png",
    "github_url": "https://github.com/octocat",
}


@pytest.fixture
async def login(db_session: AsyncSession) -> dict[str, str]:
    cabecalho, _ = await cria_usuario(db_session, Role.SUPER_ADMIN, "dona@example.com")
    return cabecalho


@pytest.fixture
async def rotas(db_session: AsyncSession) -> dict[str, str]:
    """Album com uma foto guardada no Storage. Devolve a rota de cada um."""
    album = GaleriaAlbum()
    db_session.add(album)
    await db_session.flush()
    foto = GaleriaFoto(album_id=album.id, url="https://example.com/foto.webp", storage_path=ARQUIVO)
    db_session.add(foto)
    await db_session.commit()
    return {"album": f"/gallery/albums/{album.id}", "foto": f"/gallery/photos/{foto.id}"}


@pytest.fixture
def remove_file():
    with patch("app.services.galeria_service.remove_file", new_callable=AsyncMock) as remove:
        yield remove


async def lista(db_session: AsyncSession, coluna) -> list:
    return list(await db_session.scalars(select(coluna)))


async def test_contribuinte_criado_editado_e_excluido_fica_gravado(
    client: AsyncClient, db_session: AsyncSession, login
):
    criado = await client.post("/contributors", json=CONTRIBUINTE, headers=login)
    assert criado.status_code == 201, criado.text
    assert await lista(db_session, Contribuinte.nome) == ["Octocat"]

    item = f"/contributors/{criado.json()['id']}"
    editado = await client.put(item, json={"nome": "Mona"}, headers=login)
    assert editado.status_code == 200, editado.text
    assert editado.json()["nome"] == "Mona"
    assert await lista(db_session, Contribuinte.nome) == ["Mona"]

    assert (await client.delete(item, headers=login)).status_code == 204
    assert await lista(db_session, Contribuinte.nome) == []


async def test_dois_cadastros_ao_mesmo_tempo_do_mesmo_contribuinte_respondem_409(
    client: AsyncClient, db_session: AsyncSession, login
):
    # Os dois passam pela consulta antes de gravar: quem barra o segundo e o banco.
    with patch.object(ContribuinteRepository, "get_by_github_username", return_value=None):
        for esperado in (201, 409):
            resposta = await client.post("/contributors", json=CONTRIBUINTE, headers=login)
            assert resposta.status_code == esperado, resposta.text

    assert await lista(db_session, Contribuinte.nome) == ["Octocat"]


async def test_album_e_foto_criados_e_editados_ficam_gravados(
    client: AsyncClient, db_session: AsyncSession, login
):
    comunidade = Comunidade(nome="Cafe Bugado")
    db_session.add(comunidade)
    await db_session.commit()

    criado = await client.post("/gallery/albums", json={}, headers=login)
    assert criado.status_code == 201, criado.text
    assert criado.json()["fotos"] == []
    album = f"/gallery/albums/{criado.json()['id']}"
    assert await lista(db_session, GaleriaAlbum.id) == [uuid.UUID(criado.json()["id"])]

    editado = await client.put(album, json={"comunidade_id": str(comunidade.id)}, headers=login)
    assert editado.status_code == 200, editado.text
    assert await lista(db_session, GaleriaAlbum.comunidade_id) == [comunidade.id]

    por_url = {"url": "https://example.com/foto.png", "legenda": "Antes"}
    foto = await client.post(f"{album}/photos/url", json=por_url, headers=login)
    assert foto.status_code == 201, foto.text
    assert await lista(db_session, GaleriaFoto.legenda) == ["Antes"]

    rota = f"/gallery/photos/{foto.json()['id']}"
    assert (await client.put(rota, json={"legenda": "Depois"}, headers=login)).status_code == 200
    assert await lista(db_session, GaleriaFoto.legenda) == ["Depois"]


@pytest.mark.parametrize("alvo", ["album", "foto"])
async def test_excluir_apaga_do_banco_e_do_storage(
    client: AsyncClient, db_session: AsyncSession, login, rotas, remove_file, alvo
):
    assert (await client.delete(rotas[alvo], headers=login)).status_code == 204

    remove_file.assert_awaited_once_with(ARQUIVO)
    assert await lista(db_session, GaleriaFoto.storage_path) == []
    assert len(await lista(db_session, GaleriaAlbum.id)) == (0 if alvo == "album" else 1)


@pytest.mark.parametrize("alvo", ["album", "foto"])
async def test_se_o_banco_recusar_a_exclusao_o_arquivo_continua(
    client: AsyncClient, db_session: AsyncSession, login, rotas, remove_file, alvo
):
    with (
        patch.object(GaleriaRepository, f"delete_{alvo}", side_effect=SQLAlchemyError("falha")),
        pytest.raises(SQLAlchemyError),
    ):
        await client.delete(rotas[alvo], headers=login)

    remove_file.assert_not_awaited()
    assert await lista(db_session, GaleriaFoto.storage_path) == [ARQUIVO]


@pytest.mark.parametrize("alvo", ["album", "foto"])
async def test_se_o_storage_falhar_a_foto_continua_e_da_para_repetir(
    client: AsyncClient, db_session: AsyncSession, login, rotas, remove_file, alvo
):
    remove_file.side_effect = RuntimeError("storage fora do ar")
    with pytest.raises(RuntimeError):
        await client.delete(rotas[alvo], headers=login)
    assert await lista(db_session, GaleriaFoto.storage_path) == [ARQUIVO]

    remove_file.side_effect = None
    assert (await client.delete(rotas[alvo], headers=login)).status_code == 204
    assert await lista(db_session, GaleriaFoto.storage_path) == []
