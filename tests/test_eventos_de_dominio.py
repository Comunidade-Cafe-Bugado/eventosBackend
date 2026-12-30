import io
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession
from structlog.testing import capture_logs

from app.core.exceptions import ExternalServiceError, UnauthorizedError
from app.integrations import github, supabase_storage
from app.rbac.roles import Role
from app.services import auth_service, galeria_service
from app.services.role_service import RoleService
from tests.conftest import make_token, set_user_role

EVENTO = {
    "nome": "Evento de log",
    "data_evento": "25/12/2099",
    "horario": "19:00",
    "periodo": "Noturno",
    "dia_semana": "Sexta",
    "link": "https://example.com",
}


def _entrada(logs: list[dict], nome: str) -> dict:
    encontrados = [log for log in logs if log["event"] == nome]
    assert len(encontrados) == 1, logs
    return encontrados[0]


async def _admin(db_session: AsyncSession) -> dict[str, str]:
    token, user_id = make_token()
    await set_user_role(db_session, user_id, Role.SUPER_ADMIN)
    return {"Authorization": f"Bearer {token}"}


async def test_ciclo_do_evento(client: AsyncClient, db_session: AsyncSession):
    admin = await _admin(db_session)
    with capture_logs() as logs:
        evento_id = (await client.post("/events", json=EVENTO, headers=admin)).json()["id"]
        rota = f"/events/{evento_id}"
        await client.put(rota, json={"cidade": "Recife"}, headers=admin)
        await client.post(f"{rota}/publish", headers=admin)
        await client.post(f"{rota}/reject", json={"motivo": "texto livre"}, headers=admin)
        await client.post(f"{rota}/approve", headers=admin)
        await client.delete(rota, headers=admin)

    for nome in ("criado", "editado", "publicado", "recusado", "aprovado", "removido"):
        entrada = _entrada(logs, f"evento.{nome}")
        assert entrada["log_level"] == "info"
        assert entrada["evento_id"] == evento_id
    assert _entrada(logs, "evento.editado")["campos"] == ["cidade"]
    assert "texto livre" not in str(logs)


async def test_acao_recusada_nao_vira_evento(client: AsyncClient):
    with capture_logs() as logs:
        resposta = await client.post("/events", json=EVENTO)
    assert resposta.status_code == 401
    assert not [log for log in logs if log["event"].startswith("evento.")]


async def test_papel_alterado_e_removido(db_session: AsyncSession):
    alvo = uuid.uuid4()
    service = RoleService(db_session)
    with capture_logs() as logs:
        await service.assign_user_role(Role.SUPER_ADMIN, alvo, Role.MODERADOR)
        await service.remove_user_role(Role.SUPER_ADMIN, alvo)
        await service.remove_user_role(Role.SUPER_ADMIN, alvo)  # ja nao tem papel: nada a registrar

    alterado = _entrada(logs, "usuario.papel_alterado")
    assert (alterado["alvo_user_id"], alterado["papel"]) == (str(alvo), "moderador")
    assert _entrada(logs, "usuario.papel_removido")["alvo_user_id"] == str(alvo)


async def test_login_que_falhou_nao_mostra_o_email(client: AsyncClient, monkeypatch: pytest.MonkeyPatch):
    async def recusa(email: str, password: str) -> dict:
        raise UnauthorizedError("Credenciais invalidas")

    monkeypatch.setattr(auth_service, "sign_in_with_password", recusa)
    with capture_logs() as logs:
        resposta = await client.post("/auth/login", json={"email": "ana@example.com", "password": "errada"})

    assert resposta.status_code == 401
    assert _entrada(logs, "auth.login_falhou")["log_level"] == "warning"
    assert "ana@" not in str(logs)
    assert "errada" not in str(logs)


async def test_foto_enviada(client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch):
    async def envia(prefix: str, *_: object) -> str:
        return f"https://x/{prefix}/1.webp"

    monkeypatch.setattr(galeria_service, "upload_file", envia)
    admin = await _admin(db_session)
    evento = (await client.post("/events", json=EVENTO, headers=admin)).json()["id"]
    album = (await client.post("/gallery/albums", json={"evento_id": evento}, headers=admin)).json()["id"]
    with capture_logs() as logs:
        foto = await client.post(
            f"/gallery/albums/{album}/photos", files={"file": ("a.png", b"x", "image/png")}, headers=admin
        )

    entrada = _entrada(logs, "galeria.foto_enviada")
    assert (entrada["album_id"], entrada["foto_id"]) == (album, foto.json()["id"])


def test_upload_mostra_o_tamanho_antes_e_depois(monkeypatch: pytest.MonkeyPatch):
    bucket = MagicMock()
    cliente = SimpleNamespace(storage=SimpleNamespace(from_=lambda _: bucket))
    monkeypatch.setattr(supabase_storage, "get_supabase_client", lambda: cliente)
    arquivo = io.BytesIO()
    Image.new("RGB", (400, 400), "red").save(arquivo, "BMP")
    with capture_logs() as logs:
        supabase_storage._upload_file_sync("eventos/1", "a.bmp", arquivo.getvalue(), "image/bmp")

    entrada = _entrada(logs, "storage.upload")
    assert entrada["log_level"] == "debug"
    assert entrada["bytes_recebidos"] == len(arquivo.getvalue())
    assert entrada["bytes_enviados"] == len(bucket.upload.call_args.args[1])
    assert entrada["duration_ms"] >= 0


@pytest.mark.parametrize(
    ("caminho", "recurso"),
    [
        ("/repos/Comunidade-Cafe-Bugado/eventos", "/repos/Comunidade-Cafe-Bugado/eventos"),
        ("/users/ana", "/users"),
    ],
)
async def test_falha_do_github(caminho: str, recurso: str):
    transporte = httpx.MockTransport(lambda _: httpx.Response(500))
    async with httpx.AsyncClient(transport=transporte) as http:
        with capture_logs() as logs, pytest.raises(ExternalServiceError):
            await github._get(http, f"https://api.github.com{caminho}")

    entrada = _entrada(logs, "github.api_falhou")
    assert (entrada["log_level"], entrada["recurso"], entrada["status_code"]) == ("warning", recurso, 500)


def test_cache_do_github(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(github, "_cache", {})
    github._cache_set("commits:x:5", [1])
    with capture_logs() as logs:
        assert github._cache_get("commits:x:5") == [1]
        assert github._cache_get("outra") is None
    assert _entrada(logs, "github.cache_hit") == {
        "event": "github.cache_hit",
        "log_level": "debug",
        "chave": "commits:x:5",
    }
