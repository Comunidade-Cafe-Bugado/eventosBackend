# Guia de contribuicao

Este documento descreve o fluxo de branches, o padrao de commits e o checklist de
qualidade usados neste repositorio. Vale para qualquer pessoa do time e complementa o
[guia da organizacao](https://github.com/Comunidade-Cafe-Bugado/.github/blob/main/CONTRIBUTING.md).

## Fluxo de branches

- **`main`** — producao. So recebe merge vindo de `develop` (ou de um `hotfix/*` em caso
  de correcao urgente). Protegida: exige Pull Request, CI verde e 2 aprovacoes.
- **`develop`** — integracao e branch padrao. Base para novas features/correcoes. Tambem
  protegida: exige Pull Request, CI verde e 1 aprovacao.

Branches de trabalho sao criadas a partir de `develop` e usam um prefixo alinhado aos
tipos do Conventional Commits:

- **`feat/<nome-curto>`** — nova funcionalidade.
- **`fix/<nome-curto>`** — correcao de bug.
- **`refactor/<nome-curto>`** — refatoracao sem mudanca de comportamento.
- **`perf/<nome-curto>`** — melhoria de performance.
- **`test/<nome-curto>`** — criacao ou ajuste de testes.
- **`ci/<nome-curto>`** — pipeline de CI (GitHub Actions).
- **`docs/<nome-curto>`** — documentacao.
- **`chore/<nome-curto>`** — tarefas de manutencao (dependencias, configuracao).
- **`hotfix/<nome-curto>`** — correcao urgente em producao, criada a partir de `main` e
  mergeada de volta em `main` **e** em `develop` (para nao perder a correcao na proxima
  release).

O prefixo oficial para funcionalidades e `feat/`. Branches antigas com `feature/` continuam
validas, mas branches novas devem usar `feat/`.

Fluxo tipico:

```bash
git checkout develop
git pull origin develop
git checkout -b feat/nome-da-feature
# ... commits ...
git push -u origin feat/nome-da-feature
# abrir PR para develop
```

### PRs de fork nao sao aceitas

Contribuicoes sao feitas apenas por membros do time, a partir de branches do proprio
repositorio `Comunidade-Cafe-Bugado/eventosBackend`. **PRs abertas a partir de fork nao sao aceitas.**

Motivos:
- todos do time tem acesso de escrita, entao o fork nao e necessario;
- a Vercel nao gera o preview deployment de PRs de fork sem autorizacao manual de um
  membro do time;
- branches no repositorio principal seguem as mesmas regras de CI e de revisao do resto
  do fluxo.

Tres camadas garantem a regra:

1. **Issues e pull requests: Collaborators only** (*Settings > General > Features*): so
   quem tem acesso de escrita consegue abrir issue ou PR. Configuracao permanente.
2. **Interaction limits: Limit to repository collaborators** (*Settings > Moderation
   options > Interaction limits*): quem nao e colaborador nao consegue comentar, revisar,
   reagir nem abrir issue. Configuracao **temporaria**: a atual expira em **2027-06-10** e
   precisa ser renovada antes disso por um admin:

   ```bash
   gh api -X PUT repos/Comunidade-Cafe-Bugado/eventosBackend/interaction-limits \
     -f limit=collaborators_only -f expiry=six_months
   ```

   Depois de renovar, atualize a data acima.
3. **Job `same-repo` no CI** (check obrigatorio em `main` e `develop`): falha quando a PR
   vem de outro repositorio, e o merge fica bloqueado. O job nao faz checkout nem executa
   codigo da PR. E a barreira versionada no repositorio: cobre um colaborador abrindo PR a
   partir do proprio fork e o caso de as configuracoes acima serem desligadas por engano.

Para alguem novo contribuir (inclusive para revisar PRs), um lider do projeto precisa
primeiro inclui-lo no time `backend-python`. A organizacao exige verificacao em duas
etapas no GitHub.

Se o seu clone aponta para um fork, troque o `origin` para o repositorio principal:

```bash
git remote set-url origin https://github.com/Comunidade-Cafe-Bugado/eventosBackend.git
git fetch origin
```

Deploy: a Vercel esta conectada diretamente ao repositorio GitHub. Push em `main` gera
deploy de producao; PRs e outras branches geram preview deployments automaticos. Nao ha
step de deploy no GitHub Actions — o CI cuida apenas do quality gate (lint, type-check,
testes, build da imagem Docker).

## Padrao de commits (Conventional Commits)

Commits devem seguir o formato:

```
tipo(escopo opcional): descricao curta no imperativo
```

Tipos aceitos: `feat`, `fix`, `docs`, `style`, `refactor`, `perf`, `test`, `chore`, `ci`,
`build`.

Escreva a descricao em **portugues**, inclusive no titulo do Pull Request. O tipo (`feat`,
`fix`...) continua em ingles, porque faz parte do padrao. Os commits automaticos do Dependabot
sao a excecao. O CI confere so o formato, entao o idioma e conferido na revisao.

Exemplos (o historico do projeto ja segue esse padrao):

```
fix(rotas): corrige ordem de include_router que bloqueava /events/tags-map
feat(events): adiciona endpoints publicos de stats e galeria
chore(ci): adiciona job de validacao de commits
```

O CI valida automaticamente (job `commitlint`) que os commits de um Pull Request seguem
esse padrao, usando o [Commitizen](https://commitizen-tools.github.io/commitizen/). O check
`pr-title` confere o titulo do PR com os mesmos tipos: para corrigir, basta editar o titulo.

### Configurando localmente (recomendado)

O extra `dev` do projeto ja inclui `commitizen` e `pre-commit`:

```bash
pip install -e ".[dev]"
pre-commit install --hook-type commit-msg --hook-type pre-commit
```

Isso ativa dois hooks locais:
- `commit-msg`: valida a mensagem do commit antes de aceitar (mesmo padrao do CI).
- `pre-commit`: roda `ruff --fix` e `ruff format` nos arquivos alterados. Se algum arquivo
  for reformatado, o commit para: revise, faca `git add` de novo e commite.

Para escrever a mensagem de forma guiada (opcional), use `cz commit` no lugar de
`git commit`.

## Rota nova no Swagger

Toda rota precisa de `summary` no decorador e de `description` nos parametros: sem isso, os
testes reprovam. Declare em `responses=erros({...})` os erros da propria rota. Quem pode usar, o
`401` e o `403` de permissao aparecem sozinhos, a partir de `require_role` e `require_permission`.

## Versionamento e releases

As versoes sao criadas sozinhas pelo workflow `release.yml`: nao crie tags nem mude numero
de versao a mao. Quando o CI passa num push na `main`, ele le os commits desde a ultima tag
`vX.Y.Z` e decide a proxima versao:

| Commits desde a ultima tag | Nova versao |
|---|---|
| Algum com `!` ou rodape `BREAKING CHANGE:` | major (1.0.0 -> 2.0.0) |
| Algum `feat` | minor (1.0.0 -> 1.1.0) |
| Algum `fix`, `perf` ou `refactor` | patch (1.0.0 -> 1.0.1) |
| So `docs`, `chore`, `test`, `ci`, `style` ou `build` | nenhuma |

Depois ele cria a tag no commit testado e publica a GitHub Release com a lista de mudancas.
Por isso o tipo do commit importa: um `fix` escrito como `chore` nao gera versao. Na
`develop`, o que conta e o titulo do PR, que vira a mensagem do commit no squash. Mudanca
incompativel leva `!` no titulo (`feat!: ...`).

O `/docs` mostra o codigo do commit publicado, e nao o numero da versao. Localmente, mostra
`dev`. O `CHANGELOG.md` guarda so o historico ate a v1.0.0.

Um `hotfix/*` mergeado na `main` gera versao pela mesma regra.

## Dependabot

O Dependabot (`.github/dependabot.yml`) abre PRs de atualizacao toda segunda-feira, as
09h, sempre contra a `develop`:

- `pip`: `pyproject.toml` e `requirements.txt`;
- `github-actions`: actions usadas em `.github/workflows`;
- `docker`: imagem base do `Dockerfile`;
- `pre-commit`: `rev` dos hooks do `.pre-commit-config.yaml`.

Atualizacoes minor/patch de cada ecossistema vem agrupadas num PR so; atualizacoes major
vem em PRs separados. Os commits ja seguem o padrao (`chore(deps): ...`), entao passam no
`commitlint`.

Como tratar os PRs:

- Seguem a mesma revisao de qualquer PR: CI verde e 1 aprovacao. Em atualizacao major,
  leia as notas de versao que o Dependabot anexa ao PR antes de aprovar.
- **ruff**: a versao fica fixada em dois lugares (`pyproject.toml` e
  `.pre-commit-config.yaml`), entao o Dependabot abre dois PRs para ela. Mergeie os dois
  juntos, para o hook e o CI continuarem formatando igual.
- **Excecoes configuradas** (`ignore` no `dependabot.yml`): o Dependabot nao propoe o
  `httpx` 0.29, porque o `supabase` exige `httpx<0.29`. Ao resolver o motivo, remova a
  excecao.
- **Imagem `python` do `Dockerfile`**: o Dependabot nao propoe outra versao do Python. A
  troca de `python:3.12-slim` e feita num PR proprio, junto com o `python-version` do CI.

Alertas de seguranca aparecem em *Security > Dependabot*. Os PRs automaticos de seguranca
estao desligados: a correcao vem pela `develop` (ou por um `hotfix/*`, se for urgente).

## Segredos e credenciais

O repositorio e publico: um segredo commitado fica no historico mesmo que seja apagado
depois. Por isso:

- Credenciais reais ficam so nas variaveis da Vercel. O ambiente local (`docker compose up`)
  usa chaves proprias, publicas, que nao abrem nada fora do seu computador.
- O `.gitignore` ignora `.env` e `.env.*` (exceto `.env.example`, que so tem valores locais).
- O **gitleaks** procura credenciais em duas etapas, com a mesma configuracao
  (`.gitleaks.toml`): as regras padrao dele (chaves de API, tokens etc.) mais uma regra
  para connection string do Postgres com senha (`DATABASE_URL`), que as regras padrao nao
  pegam.
  - **No commit** (hook do pre-commit): bloqueia o commit que contem um segredo. A
    primeira execucao demora alguns minutos, porque o pre-commit compila o gitleaks.
  - **No CI** (job `gitleaks`): repete a checagem no historico da branch, porque o hook local
    pode ser pulado com `--no-verify`.
- No GitHub, o **secret scanning** e o **push protection** tambem estao ativos: o push
  com um segredo de provedor conhecido e recusado.

Se o gitleaks acusar um segredo **real**, considere-o comprometido: troque a credencial no
servico de origem e atualize a Vercel. So remover do commit nao basta se ele ja foi
enviado. Se for um falso positivo (um valor de exemplo), ajuste a lista de valores
permitidos no `.gitleaks.toml` no proprio PR.

### Trava de configuracao

Em `preview` e `production`, a API nao sobe se `DATABASE_URL`, `SUPABASE_URL` ou
`SUPABASE_SERVICE_ROLE_KEY` estiver vazia ou com valor do ambiente local. Em `production`,
`CORS_ORIGINS` e `OAUTH_REDIRECT_URL` tambem nao podem apontar para o `localhost`. O log da
Vercel mostra quais variaveis corrigir, sem mostrar os valores.

O deploy pode aparecer como **Ready** mesmo assim, com todas as rotas respondendo 500. Por isso,
abra o `/health` depois de mexer nas variaveis. A regra fica em `app/core/ambiente.py`.

Criou uma variavel obrigatoria? Cadastre na Vercel **antes** do merge e inclua na trava.

### Como trocar uma credencial de producao

Uma por vez, por quem tem acesso a Vercel:

1. Crie a credencial nova no servico de origem, sem apagar a antiga.
2. Atualize a variavel de **Production** na Vercel, com o tipo **Secret**, e faca o
   **Redeploy** de Production. Sem o redeploy, o valor novo nao entra.
3. Teste a API e o login no painel.
4. Confira no servico de origem se a nova mostra uso recente. So entao apague a antiga e
   teste de novo.

Dois cuidados:

- **Senha do banco:** a antiga para de valer na hora, entao a API fica fora ate o redeploy
  terminar. Salve o endereco novo na Vercel antes de trocar a senha no Supabase. Depois
  disso, o **Instant Rollback** para um deploy anterior nao funciona: ele usa a senha antiga.
- **Chaves do Supabase:** apague so a `sb_secret_` antiga. Nao desative as chaves legadas
  (`eyJ...`): o site oficial ainda le os eventos com uma delas.

## Gravacao no banco

O repositorio so prepara a gravacao, com `flush()`. O servico confirma com
`await self.db.commit()`, uma vez, depois de todas as mudancas e antes de responder. Assim, se
algo falhar no meio, nada fica gravado pela metade. Um teste reprova `commit()` em
`app/repositories/`.

Ao excluir algo que tem arquivo no Storage, siga esta ordem: `flush()`, apagar o arquivo,
`commit()`. Ao trocar um arquivo por outro, apague o antigo depois do `commit()`, para nao perder
a imagem se o banco recusar a troca. Nos dois casos, confira antes se mais nada usa o arquivo.

## Checklist antes de abrir um Pull Request

- [ ] `ruff check app tests` sem erros.
- [ ] `ruff format --check app tests` sem erros (corrija com `ruff format app tests`).
- [ ] `mypy app` sem erros.
- [ ] `pytest --cov=app --cov-report=term-missing` passando (cobertura minima: 65%).
- [ ] Se mexeu em banco, models ou repositories, `pytest -m integration` passando
      ([como configurar](docs/BANCO_DE_DADOS.md#aplicar-e-testar)).
- [ ] Se houve mudanca de schema, incluir a revisao Alembic correspondente. Nao edite
      `docker/local/db/schema.sql`: o ambiente local aplica as revisoes novas sozinho. O
      passo a passo ate a producao esta em [Banco de dados](docs/BANCO_DE_DADOS.md).
- [ ] Commits seguem Conventional Commits.
- [ ] Branch criada no `Comunidade-Cafe-Bugado/eventosBackend` com um dos prefixos acima (nao em fork).
- [ ] Titulo da PR no padrao Conventional Commits (ex.:
      `refactor(tags): injeta services via Depends (T08)`).
- [ ] PR aponta para `develop` (ou `main`, apenas em `hotfix/*`).
- [ ] Descricao do PR explica o que mudou e por que (o template do PR guia isso).
- [ ] Issue referenciada com `Refs #N` quando a PR resolve so parte dela, ou `Closes #N`
      quando resolve a issue inteira.

## Regras das branches (referencia)

As regras ficam em *Settings > Rules > Rulesets* ("Proteger develop" e "Proteger main"):

| Regra | `develop` | `main` |
|---|---|---|
| Aprovacoes | 1 | 2 |
| Forma de merge | squash | merge commit |
| De onde vem o PR | branches de trabalho | `develop` ou `hotfix/*` |

Nas duas, os checks `Vercel`, `test`, `docker-build`, `commitlint`, `pr-title`, `same-repo`,
`gitleaks`, `ambiente-local` e `integration` precisam estar verdes, e push forcado e exclusao da
branch sao bloqueados. Os administradores do repositorio podem dispensar as regras; use so quando for necessario.

O workflow `origem-pr.yml` confere de onde vem cada PR para a `main`.

Cada release cria na `main` um commit de merge que nao existe na `develop`. Isso e esperado
e nao altera nenhum arquivo. Ja **todo hotfix precisa ser levado tambem para a `develop`**
(veja "Fluxo de branches").
