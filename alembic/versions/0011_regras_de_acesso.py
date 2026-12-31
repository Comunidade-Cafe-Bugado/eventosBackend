"""Restringe as regras de acesso direto ao banco

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-31
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0011"
down_revision: str | Sequence[str] | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REMOVIDAS = {
    "comunidades": (
        "Usuários autenticados podem criar comunidades",
        "Usuários autenticados podem atualizar comunidades",
        "Usuários autenticados podem deletar comunidades",
    ),
    # O gatilho fn_audit_log grava como dono da tabela e nao precisa desta regra.
    "audit_log": ("audit_log_insert_bypass",),
}


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    for tabela, regras in REMOVIDAS.items():
        for regra in regras:
            op.execute(f'DROP POLICY IF EXISTS "{regra}" ON public.{tabela}')
    # As regras e estas funcoes existem so em producao; no banco local e no eventos-dev nao ha o que mudar.
    op.execute(
        """
DO $do$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'audit_log'
             AND policyname = 'audit_log_select') THEN
    ALTER POLICY audit_log_select ON public.audit_log
      USING ((SELECT public.has_role(ARRAY['super_admin', 'admin']::public.app_role[])));
  END IF;

  IF EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'public' AND tablename = 'eventos'
             AND policyname = 'Eventos publicados são públicos para leitura') THEN
    ALTER POLICY "Eventos publicados são públicos para leitura" ON public.eventos
      USING (
        status = 'publicado'
        OR created_by = (SELECT auth.uid())
        OR (SELECT public.has_role(ARRAY['super_admin', 'admin', 'moderador']::public.app_role[]))
      );
  END IF;

  IF to_regprocedure('public.get_user_role(uuid)') IS NOT NULL THEN
    REVOKE EXECUTE ON FUNCTION public.get_user_role(uuid) FROM PUBLIC, anon, authenticated;
  END IF;
END
$do$
"""
    )


def downgrade() -> None:
    """Nao recria as regras antigas, porque elas liberavam acesso demais."""
