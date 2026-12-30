"""Confere o ambiente local ponta a ponta, com a API ligada.

Uso: docker compose exec api python docker/local/verificar.py
Tudo o que ele cria, ele apaga no fim (menos os registros de auditoria).
"""

import io
import os
import sys
import uuid
from collections.abc import Callable
from urllib.parse import urlsplit

import httpx
from PIL import Image

API = os.environ.get("API_URL", "http://localhost:8000")
SENHA = "cafebugado"
falhas = 0


def confere(nome: str, ok: bool, detalhe: object = "") -> None:
    global falhas
    falhas += not ok
    print(f"{'ok   ' if ok else 'FALHA'} {nome}" + ("" if ok else f" -> {detalhe}"))


def entra(api: httpx.Client, email: str, senha: str = SENHA) -> dict[str, str]:
    r = api.post("/auth/login", json={"email": email, "password": senha})
    confere(f"login de {email}", r.status_code == 200, r.text[:200])
    return {"Authorization": f"Bearer {r.json().get('access_token')}"} if r.status_code == 200 else {}


def foto() -> dict[str, tuple[str, bytes, str]]:
    arquivo = io.BytesIO()
    Image.new("RGB", (64, 64), "#2563eb").save(arquivo, "PNG")
    return {"file": ("foto.png", arquivo.getvalue(), "image/png")}


def imagem_abre(url: str) -> bool:
    r = httpx.get(url, timeout=10)
    return r.status_code == 200 and r.headers["content-type"].startswith("image/")


def main() -> None:
    if urlsplit(API).hostname not in {"localhost", "127.0.0.1", "api"}:
        sys.exit("ERRO: a verificacao cria e apaga dados, entao so roda na API local.")

    api = httpx.Client(base_url=API, timeout=20)
    r = api.get("/health")
    r2 = api.get("/health", headers={"Origin": "http://localhost:4200"})
    confere("painel local liberado no CORS", "access-control-allow-origin" in r2.headers)
    confere("API e banco", r.json() == {"status": "ok", "database": "ok"}, r.text)

    admin = entra(api, "admin@example.com")
    moderador = entra(api, "moderador@example.com")
    participante = entra(api, "participante@example.com")
    r = api.post("/auth/login", json={"email": "admin@example.com", "password": "errada"})
    confere("senha errada e recusada", r.status_code == 401, r.status_code)
    confere("papel do admin", api.get("/auth/me", headers=admin).json().get("role") == "super_admin")

    ids = {
        "admin": api.get("/auth/me", headers=admin).json().get("id"),
        "moderador": api.get("/auth/me", headers=moderador).json().get("id"),
        "participante": api.get("/auth/me", headers=participante).json().get("id"),
    }

    leituras: list[tuple[str, dict[str, str]]] = [
        ("/events/published", {}), ("/events/upcoming", {}), ("/events/tags-map", {}), ("/tags", {}),
        ("/communities", {}), ("/contributors", {}), ("/gallery/albums/public", {}),
        ("/events?page=1&page_size=10", admin), ("/events/stats", admin), ("/events/metrics", admin),
        ("/dashboard/summary", admin), ("/gallery/albums", admin), ("/users", admin),
        ("/users/moderators", admin), ("/users/me/profile", admin), ("/audit-logs", admin),
    ]  # fmt: skip
    for rota, quem in leituras:
        r = api.get(rota, headers=quem)
        confere(f"GET {rota}", r.status_code == 200 and bool(r.json()), f"{r.status_code} {r.text[:150]}")
    confere("lista de usuarios exige login", api.get("/users").status_code == 401)
    confere(
        "participante nao ve a auditoria", api.get("/audit-logs", headers=participante).status_code == 403
    )

    limpeza: list[Callable[[], httpx.Response]] = []
    marca = uuid.uuid4().hex[:8]
    try:
        novo = {
            "nome": f"Verificacao {marca}", "data_evento": "25/12/2099", "horario": "19:00",
            "dia_semana": "Sexta-feira", "periodo": "Noturno", "link": "https://example.com",
        }  # fmt: skip
        r = api.post("/events", json={**novo, "periodo": None}, headers=participante)
        confere("evento sem periodo e recusado", r.status_code == 422, r.text[:200])
        r = api.post("/events", json=novo, headers=participante)
        confere(
            "participante envia evento para analise", r.json().get("status") == "em_analise", r.text[:200]
        )
        evento = r.json().get("id")
        limpeza.append(lambda: api.delete(f"/events/{evento}", headers=admin))

        r = api.post(f"/events/{evento}/approve", headers=participante)
        confere("participante nao aprova evento", r.status_code == 403, r.status_code)
        r = api.post(f"/events/{evento}/approve", headers=admin)
        confere("admin aprova evento", r.json().get("status") == "publicado", r.text[:200])
        publicados = [e["id"] for e in api.get("/events/published").json()]
        confere("evento aprovado aparece no site", evento in publicados)
        mudanca = {"cidade": "Recife"}
        r = api.put(f"/events/{evento}", json=mudanca, headers=moderador)
        confere("moderador nao edita evento de outra pessoa", r.status_code == 403, r.status_code)
        r = api.put(f"/events/{evento}", json=mudanca, headers=admin)
        confere("admin edita evento", r.json().get("cidade") == "Recife", r.text[:200])

        r = api.post(f"/events/{evento}/image", files=foto(), headers=admin)
        url = r.json().get("imagem") or ""
        confere("envia imagem do evento", r.status_code == 200 and bool(url), r.text[:200])
        confere("imagem do evento abre pelo link", bool(url) and imagem_abre(url), url)

        r = api.post("/communities", json={"nome": f"Comunidade {marca}"}, headers=admin)
        confere("cria comunidade", r.status_code == 201, r.text[:200])
        comunidade = r.json().get("id")
        limpeza.append(lambda: api.delete(f"/communities/{comunidade}", headers=admin))

        r = api.post("/tags", json={"nome": f"Tag {marca}", "cor": "#111111"}, headers=moderador)
        confere("cria tag", r.status_code == 201, r.text[:200])
        tag = r.json().get("id")
        limpeza.append(lambda: api.delete(f"/tags/{tag}", headers=admin))
        r = api.put(f"/events/{evento}/tags", json={"tag_ids": [tag]}, headers=admin)
        confere("liga tag ao evento", r.status_code == 200 and len(r.json()) == 1, r.text[:200])

        r = api.post("/gallery/albums", json={"evento_id": evento}, headers=moderador)
        confere("cria album", r.status_code == 201, r.text[:200])
        album = r.json().get("id")
        limpeza.append(lambda: api.delete(f"/gallery/albums/{album}", headers=admin))
        r = api.post(f"/gallery/albums/{album}/photos", files=foto(), headers=moderador)
        confere("envia foto ao album", r.status_code == 201 and imagem_abre(r.json()["url"]), r.text[:200])
        foto_id = r.json().get("id")

        # A tag nao mostra o autor na API, entao confere o que ficou gravado no banco.
        for tabela, registro, campo, autor in [
            ("comunidades", comunidade, "created_by", ids["admin"]),
            ("tags", tag, "created_by", ids["moderador"]),
            ("galeria_albuns", album, "created_by", ids["moderador"]),
            ("galeria_fotos", foto_id, "uploaded_by", ids["moderador"]),
        ]:
            filtro = {"entity": tabela, "action": "INSERT", "page_size": 100}
            itens = api.get("/audit-logs", params=filtro, headers=admin).json()["items"]
            gravado = [i["changes"]["new_record"][campo] for i in itens if i["entity_id"] == registro]
            confere(f"autor gravado em {tabela}", gravado == [autor], gravado)

        r = api.get("/audit-logs", params={"entity": "eventos", "page_size": 100}, headers=admin)
        # O participante criou; todas as mudancas seguintes foram do admin.
        autores = {(i["action"], i["user_id"]) for i in r.json()["items"] if i["entity_id"] == evento}
        certo = {("INSERT", ids["participante"]), ("UPDATE", ids["admin"])}
        confere("auditoria registra quem fez", autores == certo, autores)
        r = api.get("/audit-logs/users", headers=admin)
        confere("GET /audit-logs/users", r.status_code == 200, r.text[:200])
    finally:
        for apaga in reversed(limpeza):
            r = apaga()
            confere(f"apaga {r.request.url.path}", r.status_code == 204, f"{r.status_code} {r.text[:150]}")

    print(f"\n{falhas} falha(s)." if falhas else "\nTudo certo.")
    sys.exit(1 if falhas else 0)


if __name__ == "__main__":
    main()
