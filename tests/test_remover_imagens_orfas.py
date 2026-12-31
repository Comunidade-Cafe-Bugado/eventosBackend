import pytest

from scripts.remover_imagens_orfas import projeto

DEV, PROD = "https://aaaa.supabase.co", "https://bbbb.supabase.co"


@pytest.mark.parametrize(
    ("banco", "supabase", "esperado"),
    [
        ("postgresql+asyncpg://postgres:s@127.0.0.1:55422/postgres", "http://127.0.0.1:55421", "local"),
        ("postgresql+asyncpg://postgres:s@db.aaaa.supabase.co:5432/postgres", DEV, "aaaa"),
        ("postgresql+asyncpg://postgres.aaaa:s@aws-1-x.pooler.supabase.com:6543/postgres", DEV, "aaaa"),
    ],
)
def test_reconhece_o_projeto(banco: str, supabase: str, esperado: str):
    assert projeto(banco, supabase) == esperado


@pytest.mark.parametrize(
    ("banco", "supabase"),
    [
        ("postgresql+asyncpg://postgres.aaaa:s@aws-1-x.pooler.supabase.com:6543/postgres", PROD),
        ("postgresql+asyncpg://postgres:s@db.aaaa.supabase.co:5432/postgres", PROD),
        ("postgresql+asyncpg://postgres:s@127.0.0.1:55422/postgres", PROD),
        ("postgresql+asyncpg://postgres:s@exemplo.com:5432/postgres", PROD),
    ],
)
def test_para_se_os_projetos_forem_diferentes(banco: str, supabase: str):
    with pytest.raises(SystemExit, match="mesmo projeto"):
        projeto(banco, supabase)
