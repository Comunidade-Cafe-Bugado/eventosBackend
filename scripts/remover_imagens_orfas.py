"""Lista os arquivos do Supabase Storage que nenhuma tabela usa e, se pedido, apaga.

Uso (a partir da raiz do projeto):
    python -m scripts.remover_imagens_orfas                          # so lista
    python -m scripts.remover_imagens_orfas --apply --copia PASTA    # guarda uma copia e apaga

O arquivo so entra na lista se o nome dele nao aparecer em nenhuma coluna das tabelas do schema
public, fora o historico da auditoria. Arquivos com menos de --dias dias ficam de fora.

A exclusao nao tem volta. Por isso o --apply baixa todos os arquivos para a pasta da copia antes
de apagar o primeiro, e pede para digitar a quantidade.
"""

import argparse
import asyncio
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import NamedTuple
from urllib.parse import quote, urlsplit

import asyncpg

from app.core.config import settings
from app.integrations.supabase_client import get_supabase_client

# A auditoria guarda o endereco de imagens antigas, mas ninguem as abre por la.
TABELAS_IGNORADAS = ["audit_log", "alembic_version"]
LOCAL = {"db", "supabase.localhost", "localhost", "127.0.0.1"}
LOTE = 100


class Arquivo(NamedTuple):
    nome: str
    tamanho: int
    criado_em: datetime


def projeto(database_url: str, supabase_url: str) -> str:
    """Devolve o projeto das duas URLs. Para se forem de projetos diferentes: a lista sairia de um
    banco e a exclusao aconteceria no outro."""
    banco, supabase = urlsplit(database_url), urlsplit(supabase_url)
    if {banco.hostname, supabase.hostname} <= LOCAL:
        return "local"
    do_supabase = re.fullmatch(r"([a-z0-9]+)\.supabase\.co", supabase.hostname or "")
    do_banco = re.fullmatch(r"db\.([a-z0-9]+)\.supabase\.co", banco.hostname or "")
    if do_banco is None and (banco.hostname or "").endswith(".pooler.supabase.com"):
        do_banco = re.fullmatch(r"[^.]+\.([a-z0-9]+)", banco.username or "")
    if do_supabase is None or do_banco is None or do_supabase[1] != do_banco[1]:
        sys.exit("ERRO: DATABASE_URL e SUPABASE_URL precisam ser do mesmo projeto.")
    return do_supabase[1]


async def lista_orfaos(conexao: asyncpg.Connection, bucket: str, dias: int) -> tuple[list[Arquivo], int, int]:
    """Devolve os arquivos sem uso, quantos estao em uso e o total do bucket."""
    linhas = await conexao.fetch(
        """
        SELECT name, coalesce((metadata->>'size')::bigint, 0) AS tamanho, created_at,
               created_at > now() - make_interval(days => $2) AS recente
        FROM storage.objects
        WHERE bucket_id = $1 AND name NOT LIKE '%.emptyFolderPlaceholder'
        ORDER BY created_at, name
        """,
        bucket,
        dias,
    )
    # Procura so o nome do arquivo, como esta e como fica em uma URL.
    procurados: dict[str, set[str]] = {}
    for linha in linhas:
        nome = linha["name"].rsplit("/", 1)[-1]
        for forma in (nome, quote(nome)):
            procurados.setdefault(forma, set()).add(linha["name"])

    em_uso: set[str] = set()
    tabelas = await conexao.fetch(
        """
        SELECT format('%I.%I', schemaname, tablename) AS nome,
               row_security_active(format('%I.%I', schemaname, tablename)) AS filtrada
        FROM pg_tables WHERE schemaname = 'public' AND tablename <> ALL($1::text[])
        """,
        TABELAS_IGNORADAS,
    )
    for tabela in tabelas:
        if tabela["filtrada"]:
            # Sem ver todas as linhas, um arquivo em uso pareceria sem uso.
            sys.exit(f"ERRO: este usuario do banco nao ve todas as linhas de {tabela['nome']}.")
        achados = await conexao.fetch(
            f"SELECT n FROM unnest($1::text[]) n "
            f"WHERE EXISTS (SELECT 1 FROM {tabela['nome']} t WHERE position(n IN t::text) > 0)",
            list(procurados),
        )
        for achado in achados:
            em_uso |= procurados[achado["n"]]

    orfaos = [
        Arquivo(linha["name"], linha["tamanho"], linha["created_at"])
        for linha in linhas
        if linha["name"] not in em_uso and not linha["recente"]
    ]
    return orfaos, len(em_uso), len(linhas)


def guarda_copia(bucket, arquivos: list[Arquivo], pasta: Path) -> None:
    for arquivo in arquivos:
        destino = (pasta / arquivo.nome).resolve()
        if not destino.is_relative_to(pasta.resolve()):
            sys.exit(f"ERRO: nome de arquivo inesperado: {arquivo.nome}. Nada foi apagado.")
        conteudo = bucket.download(arquivo.nome)
        if len(conteudo) != arquivo.tamanho:
            sys.exit(f"ERRO: a copia de {arquivo.nome} veio incompleta. Nada foi apagado.")
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(conteudo)


def apaga(bucket, arquivos: list[Arquivo]) -> int:
    nomes = [arquivo.nome for arquivo in arquivos]
    return sum(len(bucket.remove(nomes[i : i + LOTE])) for i in range(0, len(nomes), LOTE))


async def main(aplicar: bool, copia: Path | None, dias: int) -> None:
    destino = projeto(settings.DATABASE_URL, settings.SUPABASE_URL)
    dsn = settings.DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")
    # Sem cache de comandos, porque o pooler do Supabase pode nao aceitar.
    conexao = await asyncpg.connect(dsn, statement_cache_size=0, timeout=20)
    try:
        nome_bucket = settings.SUPABASE_STORAGE_BUCKET
        orfaos, em_uso, total = await lista_orfaos(conexao, nome_bucket, dias)
        print(f"Projeto: {destino} | bucket: {nome_bucket} | {total} arquivos, {em_uso} em uso")
        for arquivo in orfaos:
            print(f"{arquivo.criado_em:%d/%m/%Y}  {arquivo.tamanho / 1024:8.0f} kB  {arquivo.nome}")
        print(f"\nSem uso: {len(orfaos)} arquivos, {sum(a.tamanho for a in orfaos) / 1024**2:.1f} MB")

        if not aplicar or not orfaos:
            print("Nada foi apagado.")
            return
        if copia is None:
            sys.exit("ERRO: o --apply precisa de --copia PASTA.")
        if em_uso == 0:
            sys.exit("ERRO: nenhum arquivo aparece em uso. Confira o banco e o bucket. Nada foi apagado.")

        bucket = get_supabase_client().storage.from_(nome_bucket)
        guarda_copia(bucket, orfaos, copia)
        print(f"Copia guardada em {copia.resolve()}")
        if input(f"Para apagar de {destino}, digite {len(orfaos)}: ").strip() != str(len(orfaos)):
            sys.exit("Cancelado. Nada foi apagado.")

        # Alguem pode ter voltado a usar um arquivo durante a copia.
        ainda, _, _ = await lista_orfaos(conexao, nome_bucket, dias)
        if not set(orfaos) <= set(ainda):
            sys.exit("ERRO: a lista mudou durante a copia. Rode de novo. Nada foi apagado.")
        apagados = apaga(bucket, orfaos)
        print(f"Apagados: {apagados} de {len(orfaos)}")
        if apagados != len(orfaos):
            sys.exit("ERRO: nem todos foram apagados. Rode de novo para ver os que faltam.")
    finally:
        await conexao.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--apply", action="store_true", help="guarda a copia e apaga")
    parser.add_argument("--copia", type=Path, help="pasta da copia, fora do repositorio")
    parser.add_argument("--dias", type=int, default=7, help="idade minima do arquivo (padrao: 7)")
    args = parser.parse_args()
    if args.apply and args.copia is None:
        parser.error("o --apply precisa de --copia PASTA")
    asyncio.run(main(args.apply, args.copia, args.dias))
