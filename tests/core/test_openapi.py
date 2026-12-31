"""O Swagger e a referencia de quem usa a API: rota nova sem documentacao reprova aqui."""

import pytest
from fastapi.routing import APIRoute

from app.core.openapi import papeis_da_rota
from app.main import ROUTERS, app
from app.rbac.roles import Role

ROTAS = [
    pytest.param(rota, metodo.lower(), id=f"{metodo} {rota.path}")
    for router in ROUTERS
    for rota in router.routes
    if isinstance(rota, APIRoute)
    for metodo in sorted(rota.methods)
]
COM_LOGIN_OPCIONAL = {"/events/slug/{slug_or_id}"}


def _operacao(rota, metodo):
    return app.openapi()["paths"][rota.path][metodo]


def test_todas_as_rotas_sao_conferidas():
    no_swagger = {(c, m) for c, metodos in app.openapi()["paths"].items() for m in metodos}
    assert {(p.values[0].path, p.values[1]) for p in ROTAS} == no_swagger


@pytest.mark.parametrize(("rota", "metodo"), ROTAS)
def test_rota_tem_resumo_e_parametros_descritos(rota, metodo):
    assert rota.summary, "falta o summary no decorador da rota"
    sem_descricao = [
        p["name"] for p in _operacao(rota, metodo).get("parameters", []) if "description" not in p
    ]
    assert not sem_descricao


@pytest.mark.parametrize(("rota", "metodo"), ROTAS)
def test_rota_mostra_quem_pode_usar(rota, metodo):
    operacao, papeis = _operacao(rota, metodo), papeis_da_rota(rota)

    assert "**Acesso:**" in operacao["description"]
    assert ("401" in operacao["responses"] and "security" in operacao) or papeis is None
    if papeis is None and rota.path not in COM_LOGIN_OPCIONAL:
        assert "security" not in operacao
    if papeis is not None and papeis != set(Role):
        assert "403" in operacao["responses"]


def test_toda_tag_usada_tem_descricao():
    schema = app.openapi()
    usadas = {tag for metodos in schema["paths"].values() for op in metodos.values() for tag in op["tags"]}
    assert usadas == {tag["name"] for tag in schema["tags"] if tag["description"]}


@pytest.mark.parametrize(
    ("caminho", "metodo", "acesso"),
    [
        ("/events/published", "get", "público"),
        ("/auth/me", "get", "qualquer conta logada"),
        ("/events/{event_id}", "delete", "`super_admin`, `admin`, `moderador`"),
        ("/users", "get", "`super_admin`"),
    ],
)
def test_acesso_vem_das_permissoes_do_codigo(caminho, metodo, acesso):
    assert app.openapi()["paths"][caminho][metodo]["description"].endswith(f"**Acesso:** {acesso}.")


def test_gerar_duas_vezes_nao_repete_o_acesso():
    app.openapi()
    assert app.openapi()["paths"]["/events"]["get"]["description"].count("**Acesso:**") == 1
