from datetime import datetime
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.db.session import get_db
from app.services.evento_service import EventoService
from app.utils.feed import monta_feed

router = APIRouter(tags=["meta"])

_BASE_URL = "https://eventos.cafebugado.com.br"
_FEED_LIMIT = 50


@router.get(
    "/health",
    summary="Verifica se a API e o banco estão no ar",
    responses={503: {"description": "O banco não respondeu."}},
)
async def health(db: AsyncSession = Depends(get_db)) -> JSONResponse:
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(status_code=503, content={"status": "error", "database": "unreachable"})
    return JSONResponse(content={"status": "ok", "database": "ok"})


@router.get("/og", summary="Mostra os dados de compartilhamento de uma página")
async def get_og_tags(
    path: str = Query(description="Caminho da página no site.", examples=["/eventos/meetup-python"]),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Título, descrição e imagem usados quando o link de um evento é compartilhado. Para outros endereços,
    ou se o evento não existir, devolve os dados padrão da agenda.
    """
    default = {
        "title": "Agenda de Eventos",
        "description": "Confira os proximos eventos de tecnologia.",
        "image": f"{_BASE_URL}/og-default.png",
        "url": f"{_BASE_URL}{path}",
    }

    prefix = "/eventos/"
    if not path.startswith(prefix):
        return default

    slug = path[len(prefix) :].strip("/")
    if not slug:
        return default

    service = EventoService(db)
    try:
        evento = await service.get_event_by_slug_or_id(slug)
    except NotFoundError:
        return default

    return {
        "title": evento.nome,
        "description": evento.descricao or default["description"],
        "image": evento.imagem or default["image"],
        "url": f"{_BASE_URL}{path}",
    }


@router.get("/sitemap.xml", summary="Gera o sitemap do site de eventos")
async def get_sitemap(db: AsyncSession = Depends(get_db)) -> Response:
    """XML com as páginas fixas e uma entrada para cada evento publicado."""
    service = EventoService(db)
    eventos = await service.get_published_events()

    static_paths = ["/", "/eventos", "/sobre", "/galeria", "/contato"]
    now = datetime.utcnow().strftime("%Y-%m-%d")

    urls = []
    for path in static_paths:
        urls.append(f"<url><loc>{escape(_BASE_URL + path)}</loc><lastmod>{now}</lastmod></url>")

    for evento in eventos:
        loc = f"{_BASE_URL}/eventos/{evento.slug}"
        lastmod = evento.updated_at.strftime("%Y-%m-%d")
        urls.append(f"<url><loc>{escape(loc)}</loc><lastmod>{lastmod}</lastmod></url>")

    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + "".join(urls) + "</urlset>"
    )
    return Response(content=xml, media_type="application/xml")


@router.get(
    "/feed.xml",
    response_class=Response,
    responses={200: {"description": "RSS 2.0", "content": {"application/rss+xml": {}}}},
    summary="Gera o feed RSS dos eventos",
)
async def get_feed(request: Request, db: AsyncSession = Depends(get_db)) -> Response:
    """RSS 2.0 com os 50 últimos eventos publicados, com tags e imagem. A resposta fica guardada por 10
    minutos.
    """
    eventos = await EventoService(db).get_feed_events(_FEED_LIMIT)
    feed_url = str(request.url.replace(query="", fragment=""))
    return Response(
        content=monta_feed(eventos, site_url=_BASE_URL, feed_url=feed_url),
        media_type="application/rss+xml; charset=utf-8",
        # s-maxage guarda a resposta na borda da Vercel, sem consultar o banco a cada leitor.
        headers={"Cache-Control": "public, max-age=600, s-maxage=600"},
    )
