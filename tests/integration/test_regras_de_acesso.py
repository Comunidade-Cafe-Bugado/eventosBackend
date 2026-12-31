"""A migration 0011 fecha as regras abertas que existiam so em producao."""

import asyncpg
import pytest
import pytest_asyncio
from sqlalchemy import make_url

from tests.integration.conftest import alembic

pytestmark = pytest.mark.integration

REGRAS_ANTIGAS = """
DO $$ BEGIN
  IF to_regrole('anon') IS NULL THEN CREATE ROLE anon; END IF;
  IF to_regrole('authenticated') IS NULL THEN CREATE ROLE authenticated; END IF;
END $$;
ALTER TABLE public.comunidades ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.eventos ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_log ENABLE ROW LEVEL SECURITY;
GRANT USAGE ON SCHEMA public, auth TO anon, authenticated;
GRANT ALL ON public.comunidades, public.eventos, public.audit_log TO anon, authenticated;
CREATE FUNCTION public.has_role(cargos public.app_role[]) RETURNS boolean
  LANGUAGE sql STABLE SECURITY DEFINER SET search_path TO 'public'
  AS 'SELECT EXISTS (SELECT 1 FROM user_roles WHERE user_id = auth.uid() AND role = ANY(cargos))';
CREATE FUNCTION public.get_user_role(user_uuid uuid) RETURNS public.app_role
  LANGUAGE sql STABLE SECURITY DEFINER SET search_path TO 'public'
  AS 'SELECT role FROM user_roles WHERE user_id = user_uuid';
CREATE POLICY "Usuários autenticados podem criar comunidades" ON public.comunidades
  FOR INSERT WITH CHECK (true);
CREATE POLICY "Usuários autenticados podem atualizar comunidades" ON public.comunidades
  FOR UPDATE USING (true);
CREATE POLICY "Usuários autenticados podem deletar comunidades" ON public.comunidades
  FOR DELETE USING (true);
CREATE POLICY audit_log_insert_bypass ON public.audit_log FOR INSERT WITH CHECK (true);
CREATE POLICY audit_log_select ON public.audit_log FOR SELECT USING (true);
CREATE POLICY "Eventos publicados são públicos para leitura" ON public.eventos FOR SELECT USING (true);
"""

LIMPEZA = """
DROP POLICY IF EXISTS audit_log_select ON public.audit_log;
DROP POLICY IF EXISTS "Eventos publicados são públicos para leitura" ON public.eventos;
DROP FUNCTION public.get_user_role(uuid);
DROP FUNCTION public.has_role(public.app_role[]);
ALTER TABLE public.comunidades DISABLE ROW LEVEL SECURITY;
ALTER TABLE public.eventos DISABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_log DISABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.comunidades, public.eventos, public.audit_log FROM anon, authenticated;
"""

CRIA_COMUNIDADE = "INSERT INTO public.comunidades (nome) VALUES ('invasora')"
CRIA_AUDITORIA = "INSERT INTO public.audit_log (action, entity, entity_id) VALUES ('INSERT', 'falso', '1')"
LE_CARGO = "SELECT public.get_user_role(gen_random_uuid())"


@pytest_asyncio.fixture
async def conexao(banco_url):
    banco = await asyncpg.connect(
        make_url(banco_url).set(drivername="postgresql").render_as_string(hide_password=False)
    )
    assert alembic(banco_url, "downgrade", "0010").returncode == 0
    await banco.execute(REGRAS_ANTIGAS)
    try:
        yield banco
    finally:
        assert alembic(banco_url, "upgrade", "head").returncode == 0
        await banco.execute(LIMPEZA)
        await banco.close()


async def _consegue(banco: asyncpg.Connection, papel: str, comando: str) -> bool:
    transacao = banco.transaction()
    await transacao.start()
    try:
        await banco.execute(f"SET LOCAL ROLE {papel}")
        await banco.execute(comando)
        return True
    except asyncpg.InsufficientPrivilegeError:
        return False
    finally:
        await transacao.rollback()


async def test_conta_sem_cargo_perde_o_acesso_direto(conexao, banco_url):
    comandos = (CRIA_COMUNIDADE, CRIA_AUDITORIA, LE_CARGO)
    for comando in comandos:
        assert await _consegue(conexao, "authenticated", comando)

    resultado = alembic(banco_url, "upgrade", "head")
    assert resultado.returncode == 0, resultado.stderr

    for papel in ("anon", "authenticated"):
        for comando in comandos:
            assert not await _consegue(conexao, papel, comando), (papel, comando)


async def test_conta_sem_cargo_so_le_eventos_publicados(conexao, banco_url):
    assert alembic(banco_url, "upgrade", "head").returncode == 0

    async with conexao.transaction():
        for status in ("publicado", "rascunho", "recusado"):
            await conexao.execute(
                "INSERT INTO public.eventos (nome, data_evento, horario, dia_semana, periodo, link,"
                " slug, status) VALUES ('regra', '10/01/2027', '19:00', 'Domingo', 'Noturno', 'x', $1, $2)",
                f"regra-{status}",
                status,
            )
        await conexao.execute("SET LOCAL ROLE authenticated")
        lidos = await conexao.fetch("SELECT status FROM public.eventos WHERE nome = 'regra'")
        await conexao.execute("RESET ROLE")
        await conexao.execute("DELETE FROM public.eventos WHERE nome = 'regra'")

    assert [linha["status"] for linha in lidos] == ["publicado"]
