import uuid
from collections.abc import AsyncGenerator

import asyncpg
import pytest
import pytest_asyncio

from app.core.config import settings
from scripts import remover_imagens_orfas as script

pytestmark = pytest.mark.integration

URL = "https://x.supabase.co/storage/v1/object/public/imagens/"
USADOS = [
    "eventos/evento.webp",
    "eventos/na descrição.png",
    "galeria/a/foto.webp",
    "avatares/contribuinte.png",
    "avatares/perfil.png",
]


class BucketFalso:
    def __init__(self, tamanho: int = 10):
        self.tamanho, self.apagados = tamanho, []

    def from_(self, _nome: str):
        return self

    def download(self, _nome: str) -> bytes:
        return b"x" * self.tamanho

    def remove(self, nomes: list[str]) -> list[dict]:
        self.apagados += nomes
        return [{"name": nome} for nome in nomes]


@pytest_asyncio.fixture
async def conexao(banco_url: str, db_session) -> AsyncGenerator[asyncpg.Connection, None]:
    banco = await asyncpg.connect(banco_url.replace("+asyncpg", ""))
    # Em producao, esta tabela e criada pelo Supabase.
    await banco.execute(
        "CREATE SCHEMA storage; CREATE TABLE storage.objects "
        "(bucket_id text, name text, metadata jsonb, created_at timestamptz)"
    )
    await banco.execute(
        "INSERT INTO eventos "
        "(nome, slug, data_evento, horario, dia_semana, periodo, link, imagem, descricao) "
        "VALUES ('E', 'e', '25/12/2099', '19:00', 'Sexta', 'Noturno', 'https://example.com', $1, $2)",
        URL + USADOS[0],
        f"![foto]({URL}eventos/na%20descri%C3%A7%C3%A3o.png)",
    )
    album = await banco.fetchval(
        "INSERT INTO galeria_albuns (id, evento_id) SELECT $1, id FROM eventos RETURNING id", uuid.uuid4()
    )
    await banco.execute(
        "INSERT INTO galeria_fotos (id, album_id, url) VALUES ($1, $2, $3)",
        uuid.uuid4(),
        album,
        URL + USADOS[2],
    )
    await banco.execute(
        "INSERT INTO contribuintes (id, nome, github_username, avatar_url, github_url) "
        "VALUES ($1, 'C', 'c', $2, 'https://github.com/c')",
        uuid.uuid4(),
        URL + USADOS[3],
    )
    usuario = uuid.uuid4()
    await banco.execute("INSERT INTO auth.users (id, email) VALUES ($1, 'a@example.com')", usuario)
    await banco.execute(
        "INSERT INTO user_profiles (user_id, nome, sobrenome, provider, avatar_url) "
        "VALUES ($1, 'A', 'B', 'email', $2)",
        usuario,
        URL + USADOS[4],
    )
    # So aparece na auditoria: a imagem antiga do evento.
    await banco.execute("UPDATE eventos SET imagem = $1", URL + "eventos/antiga.webp")
    await banco.execute("UPDATE eventos SET imagem = $1", URL + USADOS[0])
    for nome, idade in [
        *((nome, 30) for nome in USADOS),
        ("eventos/antiga.webp", 30),
        ("galeria/a/solta.png", 30),
        ("eventos/recente.webp", 1),
        ("galeria/.emptyFolderPlaceholder", 30),
    ]:
        await banco.execute(
            "INSERT INTO storage.objects VALUES "
            "('imagens', $1, '{\"size\": 10}', now() - make_interval(days => $2))",
            nome,
            idade,
        )
    yield banco
    await banco.execute("DROP SCHEMA storage CASCADE")
    await banco.close()


@pytest.fixture
def bucket(banco_url: str, monkeypatch) -> BucketFalso:
    falso = BucketFalso()
    monkeypatch.setattr(settings, "DATABASE_URL", banco_url)
    monkeypatch.setattr(settings, "SUPABASE_URL", "http://127.0.0.1:55421")
    monkeypatch.setattr(script, "get_supabase_client", lambda: type("Cliente", (), {"storage": falso}))
    return falso


SEM_USO = ["eventos/antiga.webp", "galeria/a/solta.png"]


async def test_lista_so_o_que_nenhuma_tabela_usa(conexao: asyncpg.Connection):
    orfaos, em_uso, total = await script.lista_orfaos(conexao, "imagens", 7)

    assert sorted(arquivo.nome for arquivo in orfaos) == SEM_USO
    assert (em_uso, total) == (5, 8)


async def test_sem_apply_nada_e_apagado(conexao, bucket, tmp_path):
    await script.main(False, tmp_path, 7)

    assert bucket.apagados == [] and not list(tmp_path.iterdir())


async def test_apply_guarda_a_copia_e_apaga(conexao, bucket, tmp_path, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _: "2")

    await script.main(True, tmp_path, 7)

    assert sorted(bucket.apagados) == SEM_USO
    assert all((tmp_path / nome).read_bytes() == b"x" * 10 for nome in SEM_USO)


async def test_confirmacao_errada_cancela(conexao, bucket, tmp_path, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _: "sim")

    with pytest.raises(SystemExit, match="Cancelado"):
        await script.main(True, tmp_path, 7)
    assert bucket.apagados == []


async def test_apply_para_se_nenhum_arquivo_estiver_em_uso(conexao, bucket, tmp_path):
    await conexao.execute("DELETE FROM storage.objects WHERE name = ANY($1::text[])", USADOS)

    with pytest.raises(SystemExit, match="nenhum arquivo aparece em uso"):
        await script.main(True, tmp_path, 7)
    assert bucket.apagados == []


async def test_copia_incompleta_nao_apaga(conexao, bucket, tmp_path):
    bucket.tamanho = 9

    with pytest.raises(SystemExit, match="incompleta"):
        await script.main(True, tmp_path, 7)
    assert bucket.apagados == []


async def test_arquivo_que_voltou_a_ser_usado_nao_e_apagado(
    conexao, bucket, tmp_path, monkeypatch, banco_url
):
    original = script.lista_orfaos
    chamadas = []

    async def lista(*args):
        if chamadas:
            await conexao.execute("UPDATE eventos SET descricao = $1", URL + SEM_USO[1])
        chamadas.append(1)
        return await original(*args)

    monkeypatch.setattr(script, "lista_orfaos", lista)
    monkeypatch.setattr("builtins.input", lambda _: "2")

    with pytest.raises(SystemExit, match="a lista mudou"):
        await script.main(True, tmp_path, 7)
    assert bucket.apagados == []


async def test_para_se_o_usuario_nao_ve_todas_as_linhas(conexao: asyncpg.Connection):
    async with conexao.transaction():
        await conexao.execute("ALTER TABLE eventos ENABLE ROW LEVEL SECURITY")
        await conexao.execute(
            "DO $$ BEGIN CREATE ROLE leitor_teste; EXCEPTION WHEN duplicate_object THEN NULL; END $$"
        )
        await conexao.execute("GRANT USAGE ON SCHEMA public, storage TO leitor_teste")
        await conexao.execute("GRANT SELECT ON ALL TABLES IN SCHEMA public, storage TO leitor_teste")
        await conexao.execute("SET LOCAL ROLE leitor_teste")
        with pytest.raises(SystemExit, match="nao ve todas as linhas"):
            await script.lista_orfaos(conexao, "imagens", 7)
        await conexao.execute("RESET ROLE")
        await conexao.execute("ALTER TABLE eventos DISABLE ROW LEVEL SECURITY")
