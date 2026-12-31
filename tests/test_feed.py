import xml.etree.ElementTree as ET
from datetime import UTC, datetime, timedelta

import pytest

from app.models.evento import Evento
from app.models.evento_tag import EventoTag
from app.models.tag import Tag

pytestmark = pytest.mark.asyncio

SITE = "https://eventos.cafebugado.com.br"
INICIO = datetime(2026, 12, 1, 12, tzinfo=UTC)


def _evento(slug: str, **campos) -> Evento:
    dados = {
        "nome": slug,
        "slug": slug,
        "data_evento": "15/01/2027",
        "horario": "19:00",
        "dia_semana": "Sexta",
        "periodo": "Noturno",
        "link": "https://example.com",
        "status": "publicado",
        "created_at": INICIO,
        "updated_at": INICIO,
    }
    return Evento(**{**dados, **campos})


async def _canal(client) -> ET.Element:
    resposta = await client.get("/feed.xml")
    assert resposta.status_code == 200
    canal = ET.fromstring(resposta.content).find("channel")
    assert canal is not None
    return canal


async def test_feed_e_rss_com_cache_de_dez_minutos(client, db_session):
    db_session.add(_evento("meetup", updated_at=INICIO + timedelta(days=1)))
    await db_session.commit()

    resposta = await client.get("/feed.xml?x=1")

    assert resposta.headers["content-type"] == "application/rss+xml; charset=utf-8"
    assert resposta.headers["cache-control"] == "public, max-age=600, s-maxage=600"
    raiz = ET.fromstring(resposta.content)
    assert (raiz.tag, raiz.get("version")) == ("rss", "2.0")
    assert raiz.findtext("channel/title") == "Agenda de Eventos — Café Bugado"
    assert raiz.findtext("channel/language") == "pt-BR"
    assert raiz.findtext("channel/lastBuildDate").startswith("Wed, 02 Dec 2026 12:00:00")
    assert raiz.find("channel/{http://www.w3.org/2005/Atom}link").get("href") == "http://test/feed.xml"


async def test_feed_sem_eventos_continua_valido(client):
    canal = await _canal(client)

    assert canal.findall("item") == []
    assert canal.find("lastBuildDate") is None


async def test_feed_so_tem_eventos_publicados(client, db_session):
    status = ("publicado", "rascunho", "arquivado", "em_analise", "recusado")
    db_session.add_all([_evento(nome, status=nome) for nome in status])
    await db_session.commit()

    assert [item.findtext("title") for item in (await _canal(client)).findall("item")] == ["publicado"]


async def test_feed_traz_os_50_mais_recentes(client, db_session):
    db_session.add_all([_evento(f"e{n}", created_at=INICIO + timedelta(hours=n)) for n in range(52)])
    await db_session.commit()

    titulos = [item.findtext("title") for item in (await _canal(client)).findall("item")]

    assert titulos == [f"e{n}" for n in range(51, 1, -1)]


async def test_item_do_feed(client, db_session):
    evento = _evento(
        "python-e-cafe",
        nome="Python & Café <ao vivo>",
        descricao="Linha 1\r\nUse <b> & divirta-se\x0b",
        modalidade="Presencial",
        cidade="Campinas",
        estado="SP",
        imagem="https://example.com/capa.WEBP?v=1&w=2",
    )
    tags = [Tag(nome="Web"), Tag(nome="C & C++"), Tag(nome="De outro evento")]
    outro = _evento("outro", created_at=INICIO - timedelta(days=1))
    db_session.add_all([evento, outro, *tags])
    await db_session.flush()
    db_session.add_all(
        [
            EventoTag(evento_id=evento.id, tag_id=tags[0].id),
            EventoTag(evento_id=evento.id, tag_id=tags[1].id),
            EventoTag(evento_id=outro.id, tag_id=tags[2].id),
        ]
    )
    await db_session.commit()

    item = (await _canal(client)).findall("item")[0]

    assert item.findtext("title") == "Python & Café <ao vivo>"
    assert item.findtext("link") == f"{SITE}/eventos/python-e-cafe"
    assert item.findtext("guid") == f"{SITE}/eventos/{evento.id}"
    assert item.findtext("description") == (
        "15/01/2027 | 19:00 | Presencial | Campinas/SP<br><br>Linha 1<br>Use &lt;b&gt; &amp; divirta-se"
    )
    assert item.findtext("pubDate").startswith("Tue, 01 Dec 2026 12:00:00")
    assert [c.text for c in item.findall("category")] == ["C & C++", "Web"]
    assert item.find("enclosure").attrib == {
        "url": "https://example.com/capa.WEBP?v=1&w=2",
        "length": "0",
        "type": "image/webp",
    }


@pytest.mark.parametrize("imagem", [None, "", "https://example.com/imagem", "/capa.png"])
async def test_feed_omite_imagem_sem_tipo_ou_endereco_completo(client, db_session, imagem):
    db_session.add(_evento("sem-imagem", imagem=imagem))
    await db_session.commit()

    assert (await _canal(client)).find("item/enclosure") is None
