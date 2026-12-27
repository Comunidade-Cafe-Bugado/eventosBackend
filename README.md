# API de Eventos

[![CI](https://github.com/Comunidade-Cafe-Bugado/eventosBackend/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Comunidade-Cafe-Bugado/eventosBackend/actions/workflows/ci.yml)
[![Licença: MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-blue.svg)](LICENSE)

API que concentra as regras de negócio da agenda de eventos da Comunidade Café Bugado. É usada pelo [painel administrativo](https://github.com/Comunidade-Cafe-Bugado/eventosPainelAdminAngular).

**Documentação interativa: [v2.backendeventoscfb.cafebugado.com.br/docs](https://v2.backendeventoscfb.cafebugado.com.br/docs)**

## Funcionalidades

- Cadastro, revisão e publicação de eventos
- Tags, comunidades, contribuidores e galeria de fotos
- Login por senha, GitHub e Google
- Quatro papéis de acesso, com permissões próprias
- Histórico de alterações e resumo para o painel

## Tecnologias

Python, FastAPI, SQLAlchemy, Alembic, Supabase (banco, login e arquivos), Pytest, Sentry e OpenTelemetry.

## Como rodar

Você precisa do [Python](https://www.python.org/) 3.12 e das credenciais de desenvolvimento, que você pede a quem lidera o projeto.

```bash
git clone https://github.com/Comunidade-Cafe-Bugado/eventosBackend.git
cd eventosBackend
python -m venv .venv
source .venv/bin/activate   # no Windows: .venv\Scripts\activate
pip install -e ".[dev]"
./scripts/fetch-env.sh      # no Windows: ./scripts/fetch-env.ps1
uvicorn app.main:app --reload
```

Abra http://localhost:8000/docs. As variáveis de ambiente estão descritas no [`.env.example`](.env.example). Para usar o Docker, rode `docker compose up --build`.

## Comandos

| Comando | O que faz |
|---|---|
| `uvicorn app.main:app --reload` | Inicia a API em modo de desenvolvimento |
| `pytest` | Roda os testes, sem precisar de credenciais |
| `pytest --cov=app` | Roda os testes com relatório de cobertura |
| `ruff check app tests` | Verifica o código |
| `ruff format app tests` | Formata o código |
| `mypy app` | Verifica os tipos |

## Documentação

A [wiki](https://github.com/Comunidade-Cafe-Bugado/eventosBackend/wiki) tem a arquitetura, as permissões, o fluxo de aprovação dos eventos, o modelo de dados, a lista de rotas e as limitações conhecidas.

## Contribuição

Para participar, chame um dos [líderes do projeto](https://github.com/Comunidade-Cafe-Bugado/.github/blob/main/CONTRIBUTING.md#líderes). Depois, crie sua branch a partir da `develop` e abra o pull request para ela. O passo a passo está no [guia deste projeto](CONTRIBUTING.md).

Encontrou um problema? Quem é do time pode abrir uma [issue](https://github.com/Comunidade-Cafe-Bugado/eventosBackend/issues). Para falhas de segurança, use o [relato privado](https://github.com/Comunidade-Cafe-Bugado/eventosBackend/security/advisories/new).

## Autores

- Dario Reis ([@darioreisjr](https://github.com/darioreisjr), [@darioreispro](https://github.com/darioreispro))
- Julia Krisnarane ([@krisnarane](https://github.com/krisnarane)), líder do projeto
- Medeiros ([@LMed3ir0s](https://github.com/LMed3ir0s))
- Raiza Cunha ([@raizacunhaa](https://github.com/raizacunhaa))
- Jessica Pereira ([@jessiepsx](https://github.com/jessiepsx))
- Vitória ([@vihari2](https://github.com/vihari2))
- Yago Pereira ([@YagoSantoss](https://github.com/YagoSantoss))
- Café Bugado ([@cafebugado](https://github.com/cafebugado))
- Ingrid Xisto ([@Ingridxisto](https://github.com/Ingridxisto))

Veja também [todas as pessoas que contribuíram](https://github.com/Comunidade-Cafe-Bugado/eventosBackend/graphs/contributors).

## Licença

Distribuído sob a licença [MIT](LICENSE). Feito pela [Comunidade Café Bugado](https://cafebugado.com.br).
