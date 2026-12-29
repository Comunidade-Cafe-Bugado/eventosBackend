"""Prepara o ambiente local: tabelas, revisoes do Alembic, contas de teste e dados ficticios.

Serve tambem para o Supabase de desenvolvimento, usado pelos previews. Como ele fica na
internet, la as contas usam a senha de SENHA_CONTAS_TESTE, e nao a senha publica do local.

Pode rodar quantas vezes for preciso: so cria o que falta.
"""

import asyncio
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

import asyncpg
import httpx

PASTA = Path(__file__).parent
DATABASE_URL = os.environ["DATABASE_URL"].replace("+asyncpg", "")
SUPABASE_URL = os.environ["SUPABASE_URL"].rstrip("/")
BUCKET = os.environ.get("SUPABASE_STORAGE_BUCKET", "imagens")
CHAVE = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
SENHA_LOCAL = "cafebugado"
SENHA = os.environ.get("SENHA_CONTAS_TESTE", SENHA_LOCAL)
PROJETO_DEV = "pjpfrjdgymobrhjdkblr"

# (id, email, papel, nome, sobrenome)
CONTAS = [
    ("33333333-3333-4333-8333-000000000001", "admin@example.com", "super_admin", "Ada", "Admin"),
    ("33333333-3333-4333-8333-000000000002", "moderador@example.com", "moderador", "Milo", "Moderador"),
    (
        "33333333-3333-4333-8333-000000000003",
        "participante@example.com",
        "participante",
        "Paz",
        "Participante",
    ),
]


def confere_destino() -> bool:
    """Trava: este script grava dados, entao so aceita o ambiente local ou o Supabase de dev.

    Devolve True quando o destino e o Supabase de desenvolvimento.
    """
    banco, supabase = urlsplit(DATABASE_URL), urlsplit(SUPABASE_URL)
    if {banco.hostname, supabase.hostname} <= {"db", "supabase.localhost", "localhost", "127.0.0.1"}:
        return False

    direto = banco.hostname == f"db.{PROJETO_DEV}.supabase.co"
    pooler = (banco.hostname or "").endswith(".pooler.supabase.com") and (
        banco.username == f"postgres.{PROJETO_DEV}"
    )
    if SUPABASE_URL != f"https://{PROJETO_DEV}.supabase.co" or not (direto or pooler):
        sys.exit("ERRO: o setup so roda no ambiente local ou no Supabase de desenvolvimento.")
    if SENHA == SENHA_LOCAL or len(SENHA) < 12:
        sys.exit("ERRO: defina SENHA_CONTAS_TESTE com 12 caracteres ou mais. A senha local e publica.")
    return True


async def cria_tabelas(conexao: asyncpg.Connection) -> None:
    if await conexao.fetchval("SELECT to_regclass('public.eventos')") is None:
        print("Criando as tabelas...")
        async with conexao.transaction():
            await conexao.execute((PASTA / "db" / "schema.sql").read_text(encoding="utf-8"))


async def bloqueia_acesso_direto(conexao: asyncpg.Connection) -> None:
    """Liga o RLS sem nenhuma regra: so a API, que entra como dona das tabelas, le e grava.

    Sem isso, o Supabase exporia as tabelas na internet pela API REST dele.
    """
    tabelas = await conexao.fetch("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
    async with conexao.transaction():
        for (tabela,) in tabelas:
            await conexao.execute(f'ALTER TABLE public."{tabela}" ENABLE ROW LEVEL SECURITY')


async def cria_bucket(cliente: httpx.AsyncClient) -> None:
    if (await cliente.get(f"/storage/v1/bucket/{BUCKET}")).status_code == 200:
        return
    print("Criando a pasta de imagens...")
    dados = {"id": BUCKET, "name": BUCKET, "public": True}
    (await cliente.post("/storage/v1/bucket", json=dados)).raise_for_status()


async def cria_contas(cliente: httpx.AsyncClient, conexao: asyncpg.Connection) -> None:
    for user_id, email, papel, nome, sobrenome in CONTAS:
        if await conexao.fetchval("SELECT 1 FROM auth.users WHERE email = $1", email):
            continue
        print(f"Criando a conta {email}...")
        dados = {"id": user_id, "email": email, "password": SENHA, "email_confirm": True}
        resposta = await cliente.post("/auth/v1/admin/users", json=dados)
        resposta.raise_for_status()
        async with conexao.transaction():
            await conexao.execute(
                "INSERT INTO user_profiles (user_id, nome, sobrenome, provider) VALUES ($1, $2, $3, 'email')",
                resposta.json()["id"],
                nome,
                sobrenome,
            )
            await conexao.execute(
                "INSERT INTO user_roles (user_id, role) VALUES ($1, $2)", resposta.json()["id"], papel
            )


async def cria_dados(conexao: asyncpg.Connection) -> None:
    if await conexao.fetchval("SELECT EXISTS (SELECT 1 FROM eventos) OR EXISTS (SELECT 1 FROM tags)"):
        return
    print("Colocando os dados ficticios...")
    async with conexao.transaction():
        await conexao.execute((PASTA / "db" / "dados.sql").read_text(encoding="utf-8"))


async def main() -> None:
    dev = confere_destino()
    # Sem cache de comandos, porque o pooler do Supabase pode nao aceitar.
    conexao = await asyncpg.connect(DATABASE_URL, statement_cache_size=0)
    try:
        await cria_tabelas(conexao)
        ambiente = {**os.environ, "DATABASE_URL": DATABASE_URL.replace("://", "+asyncpg://", 1)}
        await asyncio.to_thread(subprocess.run, ["alembic", "upgrade", "head"], check=True, env=ambiente)
        if dev:
            await bloqueia_acesso_direto(conexao)
        cabecalhos = {"apikey": CHAVE, "Authorization": f"Bearer {CHAVE}"}
        async with httpx.AsyncClient(base_url=SUPABASE_URL, headers=cabecalhos, timeout=30) as cliente:
            await cria_bucket(cliente)
            await cria_contas(cliente, conexao)
        await cria_dados(conexao)
    finally:
        await conexao.close()
    senha = "de SENHA_CONTAS_TESTE" if dev else SENHA
    print(f"Pronto. Entre no painel com admin@example.com e a senha {senha}.")


if __name__ == "__main__":
    asyncio.run(main())
