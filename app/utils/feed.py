import re
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from email.utils import format_datetime
from html import escape
from urllib.parse import urlsplit

from app.models.evento import Evento

_ATOM = "http://www.w3.org/2005/Atom"
_TIPOS_DE_IMAGEM = {
    "avif": "image/avif",
    "gif": "image/gif",
    "jpeg": "image/jpeg",
    "jpg": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
}
# Caracteres que o XML 1.0 proibe, mesmo escapados.
_PROIBIDOS = re.compile("[^\t\n\r\u0020-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")

ET.register_namespace("atom", _ATOM)


def _campo(pai: ET.Element, nome: str, valor: str, **atributos: str) -> None:
    ET.SubElement(pai, nome, atributos).text = _PROIBIDOS.sub("", valor)


def _descricao(evento: Evento) -> str:
    """Os leitores tratam a descricao como HTML, por isso o texto e escapado e as linhas viram <br>."""
    cidade = "/".join(parte for parte in (evento.cidade, evento.estado) if parte)
    resumo = " | ".join(
        parte for parte in (evento.data_evento, evento.horario, evento.modalidade, cidade) if parte
    )
    texto = "\n\n".join(parte for parte in (resumo, (evento.descricao or "").strip()) if parte)
    return escape(texto, quote=False).replace("\r\n", "\n").replace("\n", "<br>")


def _imagem(item: ET.Element, url: str | None) -> None:
    partes = urlsplit(url or "")
    tipo = _TIPOS_DE_IMAGEM.get(partes.path.rsplit(".", 1)[-1].lower())
    if url and tipo and partes.scheme in ("http", "https"):
        # O tamanho e obrigatorio no RSS; 0 indica que nao e conhecido.
        ET.SubElement(item, "enclosure", url=url, length="0", type=tipo)


def monta_feed(eventos: Sequence[tuple[Evento, list[str]]], *, site_url: str, feed_url: str) -> bytes:
    """Monta o RSS 2.0 dos eventos, cada um com os nomes das suas tags."""
    rss = ET.Element("rss", version="2.0")
    canal = ET.SubElement(rss, "channel")
    _campo(canal, "title", "Agenda de Eventos — Café Bugado")
    _campo(canal, "link", f"{site_url}/eventos")
    _campo(canal, "description", "Eventos de tecnologia publicados pela Comunidade Café Bugado.")
    _campo(canal, "language", "pt-BR")
    atualizados = [evento.updated_at for evento, _ in eventos if evento.updated_at]
    if atualizados:
        _campo(canal, "lastBuildDate", format_datetime(max(atualizados)))
    ET.SubElement(canal, f"{{{_ATOM}}}link", href=feed_url, rel="self", type="application/rss+xml")

    for evento, tags in eventos:
        item = ET.SubElement(canal, "item")
        _campo(item, "title", evento.nome)
        _campo(item, "link", f"{site_url}/eventos/{evento.slug}")
        # Com o id, e nao o slug, que muda quando o evento e renomeado e o faria parecer novo.
        _campo(item, "guid", f"{site_url}/eventos/{evento.id}", isPermaLink="true")
        _campo(item, "description", _descricao(evento))
        if evento.created_at:
            _campo(item, "pubDate", format_datetime(evento.created_at))
        for tag in tags:
            _campo(item, "category", tag)
        _imagem(item, evento.imagem)

    return ET.tostring(rss, encoding="utf-8", xml_declaration=True)
