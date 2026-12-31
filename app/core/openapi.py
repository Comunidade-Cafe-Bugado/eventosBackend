"""Documentacao do Swagger (/docs). Nada daqui muda o funcionamento das rotas."""

from collections.abc import Iterable, Iterator
from typing import Any

from fastapi import APIRouter, FastAPI
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute
from pydantic import BaseModel, Field

from app.core.security import get_current_user
from app.rbac.roles import ROLE_HIERARCHY, Role

DESCRICAO = """
API da agenda de eventos da Comunidade Café Bugado. É usada pelo painel administrativo.

**Atenção:** esta página chama a API de verdade. Em produção, criar, editar e apagar mexe em dados reais.
Para testar à vontade, use o [ambiente local](https://github.com/Comunidade-Cafe-Bugado/eventosBackend#como-rodar).

### Como entrar

1. Abra `POST /auth/login`, clique em **Try it out** e envie seu e-mail e senha.
2. Copie o `access_token` da resposta.
3. Clique em **Authorize**, no topo da página, e cole o token.

O cadeado marca as rotas que usam o login. Cada rota diz, em **Acesso**, quem pode usá-la.

### Papéis

| Papel | Quem é |
|---|---|
| `super_admin` | Acesso total, inclusive aos papéis de todos |
| `admin` | Revisa eventos, vê o histórico e gerencia moderadores |
| `moderador` | Publica eventos e cuida de tags, comunidades e galeria |
| `participante` | Papel padrão: envia eventos para revisão |

### Erros

Os erros respondem `{"detail": "mensagem"}`. No `422`, `detail` pode ser uma lista com os campos inválidos.
"""

TAGS: list[dict[str, Any]] = [
    {"name": "meta", "description": "Saúde da API, sitemap, feed RSS e dados para compartilhamento."},
    {"name": "auth", "description": "Login, cadastro e senha."},
    {"name": "tags", "description": "Tags e a ligação delas com os eventos."},
    {"name": "events", "description": "Cadastro, revisão, publicação e números dos eventos."},
    {"name": "users", "description": "Papéis de acesso e perfil de quem está logado."},
    {"name": "communities", "description": "Comunidades que organizam os eventos."},
    {"name": "gallery", "description": "Álbuns e fotos dos eventos."},
    {"name": "contributors", "description": "Pessoas que contribuem com o projeto."},
    {"name": "audit", "description": "Histórico de quem criou, alterou ou apagou cada registro."},
    {
        "name": "github",
        "description": "Dados dos repositórios da comunidade, com cache de 5 minutos.",
    },
    {"name": "dashboard", "description": "Resumo da tela inicial do painel."},
]

_SEM_LOGIN = "Sem login, ou com o token vencido ou inválido."
_SEM_PERMISSAO = "Seu papel não tem acesso a esta rota."


class Erro(BaseModel):
    detail: str = Field(description="O que deu errado.", examples=["Evento nao encontrado"])


class ErroDeLimite(BaseModel):
    error: str = Field(
        description="Limite que foi passado.", examples=["Rate limit exceeded: 10 per 1 minute"]
    )


def erros(descricoes: dict[int, str]) -> dict[int | str, dict[str, Any]]:
    """Respostas de erro que so a propria rota conhece. O 401 e o 403 de permissao entram sozinhos."""
    return {
        codigo: {"model": ErroDeLimite if codigo == 429 else Erro, "description": descricao}
        for codigo, descricao in descricoes.items()
    }


def _dependencias(dependant: Dependant) -> Iterator[Any]:
    for filha in dependant.dependencies:
        yield filha.call
        yield from _dependencias(filha)


def papeis_da_rota(rota: APIRoute) -> set[Role] | None:
    """Papeis que podem usar a rota, lidos das dependencias dela. None quando ela e publica."""
    chamadas = list(_dependencias(rota.dependant))
    if get_current_user not in chamadas:
        return None
    papeis = set(Role)
    for chamada in chamadas:
        papeis &= getattr(chamada, "papeis", papeis)
    return papeis


def _documenta_acesso(operacao: dict[str, Any], papeis: set[Role] | None) -> None:
    if papeis is None:
        acesso = "público"
    elif papeis == set(Role):
        acesso = "qualquer conta logada"
    else:
        ordenados = sorted(papeis, key=lambda papel: ROLE_HIERARCHY[papel], reverse=True)
        acesso = ", ".join(f"`{papel}`" for papel in ordenados)
    operacao["description"] = "\n\n".join(
        parte for parte in (operacao.get("description"), f"**Acesso:** {acesso}.") if parte
    )

    padrao = {}
    if papeis is not None:
        padrao["401"] = _SEM_LOGIN
        if papeis != set(Role):
            padrao["403"] = _SEM_PERMISSAO
    respostas = operacao["responses"]
    for codigo, texto in padrao.items():
        proprio = respostas.get(codigo, {}).get("description")
        respostas[codigo] = {
            "description": f"{texto} {proprio}" if proprio else texto,
            "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Erro"}}},
        }
    operacao["responses"] = dict(sorted(respostas.items()))


def documenta_acesso(app: FastAPI, routers: Iterable[APIRouter]) -> None:
    """Escreve em cada rota quem pode usa-la, a partir das permissoes do codigo."""
    rotas = [rota for router in routers for rota in router.routes if isinstance(rota, APIRoute)]
    gera_schema = app.openapi

    def openapi() -> dict[str, Any]:
        if app.openapi_schema is None:
            schema = gera_schema()
            for rota in rotas:
                for metodo in rota.methods or ():
                    _documenta_acesso(schema["paths"][rota.path][metodo.lower()], papeis_da_rota(rota))
        return gera_schema()

    app.openapi = openapi  # type: ignore[method-assign]
