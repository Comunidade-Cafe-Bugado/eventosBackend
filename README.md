# API de Eventos

[![CI](https://github.com/Comunidade-Cafe-Bugado/eventosBackend/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Comunidade-Cafe-Bugado/eventosBackend/actions/workflows/ci.yml)
[![Licença: MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-blue.svg)](LICENSE)

API que concentra as regras de negócio da agenda de eventos da Comunidade Café Bugado. É usada pelo [painel administrativo](https://github.com/Comunidade-Cafe-Bugado/eventosPainelAdminAngular).

**Documentação interativa: [v2.backendeventoscfb.cafebugado.com.br/docs](https://v2.backendeventoscfb.cafebugado.com.br/docs)**

## Funcionalidades

- Cadastro, revisão e publicação de eventos
- Tags, comunidades, contribuidores e galeria de fotos
- [Feed RSS](https://v2.backendeventoscfb.cafebugado.com.br/feed.xml) com os últimos 50 eventos publicados
- Login por senha, GitHub e Google
- Quatro papéis de acesso, com permissões próprias
- Histórico de alterações e resumo para o painel

## Tecnologias

Python, FastAPI, SQLAlchemy, Alembic, Supabase (banco, login e arquivos), Pytest, Sentry e OpenTelemetry.

## Como rodar

Você só precisa do [Docker](https://www.docker.com/products/docker-desktop/). Banco, login, arquivos e dados fictícios já vêm prontos, sem credenciais e sem contato com a produção.

```bash
git clone https://github.com/Comunidade-Cafe-Bugado/eventosBackend.git
cd eventosBackend
docker compose up
```

A primeira vez demora alguns minutos, por causa dos downloads. Quando terminar, abra http://localhost:8000/docs. Mudanças na pasta `app` são recarregadas sozinhas.

| Conta de teste | Papel |
|---|---|
| `admin@example.com` | Super admin |
| `moderador@example.com` | Moderador |
| `participante@example.com` | Participante |

A senha das três é `cafebugado`. Elas só existem no seu computador.

Para usar o [painel](https://github.com/Comunidade-Cafe-Bugado/eventosPainelAdminAngular) com esta API, deixe-a ligada e rode `pnpm start` nele. O login com GitHub e Google não funciona no ambiente local.

## Comandos

| Comando | O que faz |
|---|---|
| `docker compose up` | Inicia tudo |
| `docker compose down` | Desliga e guarda os dados |
| `docker compose down -v` | Desliga e apaga os dados locais, para recomeçar do zero |
| `docker compose exec api python docker/local/verificar.py` | Testa o ambiente de ponta a ponta |
| `pytest` | Roda os testes, sem precisar de credenciais |
| `pytest -m integration` | Roda os testes no Postgres ([como configurar](docs/BANCO_DE_DADOS.md#aplicar-e-testar)) |
| `pytest --cov=app` | Roda os testes com relatório de cobertura |
| `ruff check app tests` | Verifica o código |
| `ruff format app tests` | Formata o código |
| `mypy app` | Verifica os tipos |

Para rodar a API fora do Docker, ligue só os serviços com `docker compose up -d gateway setup` e rode `uvicorn app.main:app --reload`. Não precisa de `.env`.

Os comandos de teste e verificação do código pedem o [Python](https://www.python.org/) 3.12 e `pip install -e ".[dev]"`.

## Documentação

A [wiki](https://github.com/Comunidade-Cafe-Bugado/eventosBackend/wiki) tem a arquitetura, as permissões, o fluxo de aprovação dos eventos, o modelo de dados, a lista de rotas e as limitações conhecidas.

Vai criar ou mudar uma tabela? Siga o guia de [banco de dados](docs/BANCO_DE_DADOS.md), do seu computador até a produção.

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
