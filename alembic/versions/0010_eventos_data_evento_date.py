"""Adiciona em eventos a coluna data_evento_date, calculada pelo banco

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-30
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0010"
down_revision: str | Sequence[str] | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Desiste em vez de deixar a API esperando, se outra transacao estiver usando a tabela.
    op.execute("SET LOCAL lock_timeout = '5s'")
    # make_date so usa numeros, por isso o banco aceita a formula em uma coluna calculada.
    # to_date nao serve: ele depende da configuracao da conexao.
    op.execute(
        """
ALTER TABLE public.eventos ADD COLUMN data_evento_date date
GENERATED ALWAYS AS (
  CASE WHEN data_evento ~ '^[0-9]{2}/[0-9]{2}/[0-9]{4}$'
  THEN make_date(
    substr(data_evento, 7, 4)::int,
    substr(data_evento, 4, 2)::int,
    substr(data_evento, 1, 2)::int
  ) END
) STORED
"""
    )
    op.create_index("ix_eventos_status_data_evento_date", "eventos", ["status", "data_evento_date"])


def downgrade() -> None:
    op.drop_index("ix_eventos_status_data_evento_date", table_name="eventos")
    op.drop_column("eventos", "data_evento_date")
