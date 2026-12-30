"""Grava o autor de comunidades, tags, albuns e fotos

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-30
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0009"
down_revision: str | Sequence[str] | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Funcao do gatilho -> campo que guarda o autor.
FUNCOES = {
    "set_comunidade_created_by": "created_by",
    "set_galeria_album_created_by": "created_by",
    "set_galeria_foto_uploaded_by": "uploaded_by",
    "set_tag_created_by": "created_by",
}


def upgrade() -> None:
    # A ordem importa: quem entra direto pelo Supabase fica registrado pelo proprio login e nao
    # consegue informar outro autor. A API nao tem auth.uid(), entao usa o autor que ela enviou
    # ou o usuario da transacao (app/db/session.py).
    for funcao, campo in FUNCOES.items():
        op.execute(
            f"""
CREATE OR REPLACE FUNCTION public.{funcao}() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path TO 'public'
    AS $$
BEGIN
  NEW.{campo} := COALESCE(
    auth.uid(),
    NEW.{campo},
    NULLIF(current_setting('app.current_user_id', true), '')::uuid
  );
  RETURN NEW;
END;
$$
"""
        )


def downgrade() -> None:
    for funcao, campo in FUNCOES.items():
        op.execute(
            f"""
CREATE OR REPLACE FUNCTION public.{funcao}() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER
    AS $$
BEGIN
  NEW.{campo} := auth.uid();
  RETURN NEW;
END;
$$
"""
        )
