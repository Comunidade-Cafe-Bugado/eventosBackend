# Banco de dados

Como mudar o banco (tabela, coluna, índice, gatilho) sem quebrar o ambiente de ninguém, os previews nem a produção.

**A regra principal:** toda mudança nasce em um arquivo de migração neste repositório. Não crie nem altere tabelas direto no painel do Supabase, porque os outros bancos não ficam sabendo.

## Os três bancos

| Banco | Quem usa | Dados | Como recebe a mudança |
|---|---|---|---|
| **Local** | Cada pessoa, no próprio Docker | Fictícios | Sozinho, no `docker compose up` |
| **`eventos-dev`** | Links de preview | Fictícios, compartilhados | À mão, pelo SQL Editor |
| **Produção** | Site, painel e aplicativo | Reais | À mão, pelo SQL Editor, **antes** do deploy |

O deploy não aplica migrações. Só quem tem acesso ao Supabase faz as etapas à mão.

## O caminho de uma mudança

1. Criar a migração e testar no banco local.
2. Abrir o PR para a `develop`.
3. Aplicar no `eventos-dev` e testar pelo link de preview.
4. Fazer o merge na `develop`.
5. Aplicar em produção e conferir.
6. Publicar o código na `main`.

## 1. No seu computador

### Criar a migração

Veja a última revisão:

```bash
docker compose run --rm setup alembic history -r -3:
```

Crie o arquivo seguinte em `alembic/versions`. Exemplo, com a última sendo a `0007`, em `0008_cria_patrocinadores.py`:

```python
"""Cria a tabela de patrocinadores

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0008"
down_revision: str | Sequence[str] | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "patrocinadores",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), primary_key=True),
        sa.Column("nome", sa.Text(), nullable=False),
    )
    op.execute("ALTER TABLE patrocinadores ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_table("patrocinadores")
```

Cuidados:

- **Tabela nova sempre com `ENABLE ROW LEVEL SECURITY`.** Sem isso, o Supabase pode expor a tabela na internet. A API continua lendo e gravando normalmente.
- **O `downgrade` desfaz o `upgrade`.** É ele que permite voltar atrás.
- **Não edite** o `docker/local/db/schema.sql` nem uma migração que já foi para a `develop`. Para corrigir, crie outra.
- **Só mudanças de estrutura.** Nunca coloque dados reais na migração: o repositório é público.

Crie ou ajuste também o model em `app/models`. Em uma tabela nova, inclua o model no `app/models/__init__.py` e no `alembic/env.py`.

### Aplicar e testar

```bash
docker compose up
```

A migração é aplicada, e os seus dados locais continuam lá. Se o ambiente já estiver ligado, rode `docker compose up -d` em outro terminal.

Teste a volta e aplique de novo:

```bash
docker compose run --rm setup alembic downgrade -1
docker compose run --rm setup alembic upgrade head
```

Confira se os models estão iguais ao banco. O resultado certo é `No new upgrade operations detected.`:

```bash
docker compose run --rm setup alembic check
```

O CI faz a mesma conferência e reprova o PR se houver diferença. O `alembic check` não compara valores padrão, regras `CHECK` nem gatilhos: para eles, escreva um teste em `tests/integration`.

Rode também os testes no Postgres, com o ambiente ligado:

```bash
# Linux, macOS e Git Bash
TEST_DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:55422/eventos_teste pytest -m integration
```

```powershell
# PowerShell
$env:TEST_DATABASE_URL = "postgresql+asyncpg://postgres:postgres@localhost:55422/eventos_teste"
pytest -m integration
```

Eles usam um banco separado, o `eventos_teste`, recriado a cada execução. Os seus dados locais não mudam.

Para ver o banco:

```bash
docker compose exec db psql -U postgres
```

Ou conecte um programa como o DBeaver em `127.0.0.1`, porta `55422`, com usuário, senha e banco `postgres`.

### Receber a mudança de outra pessoa

```bash
git pull
docker compose up
```

## 2. No pull request

Diga na descrição:

- que há migração, e qual é o número dela;
- se ela já foi aplicada no `eventos-dev`;
- o que precisa acontecer antes de publicar em produção.

## 3. No `eventos-dev`

O banco é compartilhado por todos os previews. Avise o time antes de aplicar.

**Gere o SQL** da migração, trocando `0007` pela revisão anterior à sua e `0008` pela sua:

```bash
docker compose run --rm setup alembic upgrade 0007:0008 --sql
```

O comando não acessa nenhum banco remoto e não precisa de credencial. Copie do `BEGIN;` até o `COMMIT;`.

No Supabase, abra o projeto **`eventos-dev`** e, no **SQL Editor**:

1. Confira a revisão atual. Ela precisa ser a anterior à sua (`0007`, no exemplo):

   ```sql
   SELECT version_num FROM alembic_version;
   ```

2. Cole o SQL gerado e execute.
3. Rode a consulta do item 1 de novo. Agora ela mostra a sua (`0008`).
4. Teste pelo link de preview do PR.

Não apague a linha `UPDATE alembic_version` do SQL. É ela que registra que a migração foi aplicada.

## 4. Em produção

Faça **antes** do merge na `main`. Se o código novo entrar primeiro, a API dá erro por falta da tabela ou da coluna.

- [ ] A migração já está na `develop` e foi testada no `eventos-dev`.
- [ ] Ela não quebra o código que está no ar (veja [Mudanças que quebram](#mudanças-que-quebram)).
- [ ] O site oficial e a API pública não são afetados (veja [Quem mais usa este banco](#quem-mais-usa-este-banco)).
- [ ] Há uma cópia de segurança recente, se a mudança altera ou apaga dados.
- [ ] O SQL de volta está guardado:

  ```bash
  docker compose run --rm setup alembic downgrade 0008:0007 --sql
  ```

Depois:

1. No Supabase, abra o projeto de **produção**. Confira o nome no topo da página.
2. Repita os itens 1 a 3 da etapa do `eventos-dev`, com o mesmo SQL.
3. Abra o [/health](https://v2.backendeventoscfb.cafebugado.com.br/health), o painel e o site, para ver se tudo continua funcionando com o código antigo.
4. Publique o código na `main` e teste a novidade.

Se houver mais de uma migração pendente, gere o SQL desde a revisão que está em produção, por exemplo `0007:0009`.

### Se der errado

- **O SQL deu erro:** nada foi aplicado, porque tudo roda em uma transação só. Rode `ROLLBACK;`, confira a revisão e corrija a migração.
- **Aplicou, mas algo quebrou:** execute o SQL de volta. Atenção: ele apaga a tabela ou a coluna nova, com os dados que já entraram.
- **O código novo falhou:** use o **Instant Rollback** na Vercel. Ele não desfaz mudanças no banco, e por isso a migração precisa funcionar também com o código anterior.

## Mudanças que quebram

Criar tabela, coluna opcional ou índice é seguro. Renomear, apagar ou tornar obrigatório quebra o código que está no ar. Faça em duas publicações:

| Quero | Primeira publicação | Segunda publicação |
|---|---|---|
| Apagar uma coluna | O código deixa de usá-la | A migração apaga a coluna |
| Renomear uma coluna | Cria a nova, copia os dados, e o código grava nas duas | O código usa só a nova, e a migração apaga a antiga |
| Tornar obrigatória | O código passa a preencher sempre, e os vazios são corrigidos | A migração adiciona o `NOT NULL` |

Na segunda publicação, quando a migração **apaga** algo, a ordem se inverte: publique primeiro o código que não usa mais a coluna e só depois aplique a migração.

## Quem mais usa este banco

| Projeto | Como acessa | O que conferir |
|---|---|---|
| [Site oficial](https://github.com/Comunidade-Cafe-Bugado/siteOficial) | Lê `eventos`, `evento_tags` e `tags` direto do Supabase | Se a mudança mexe nessas tabelas |
| [API pública](https://github.com/Comunidade-Cafe-Bugado/backendeventos-public-api) | Lê com um usuário próprio, só de leitura | Se a mudança mexe em eventos, tags, comunidades, contribuidores, galeria ou perfis. Uma tabela nova só fica visível para ela depois de liberar a leitura |

Combine com quem cuida desses projetos antes de aplicar em produção.

## Se algo não funcionar no ambiente local

**`service "setup" didn't complete successfully`:** a migração falhou. Veja o motivo:

```bash
docker compose logs setup
```

**`Can't locate revision`:** você trocou para uma branch que não tem a migração já aplicada no seu banco. Volte para a branch anterior e rode o `downgrade`, ou recomece do zero, o que **apaga os seus dados locais**:

```bash
docker compose down -v
docker compose up
```

**`Multiple head revisions are present`:** duas migrações partem da mesma revisão, em geral porque duas pessoas criaram uma ao mesmo tempo. Quem fez o merge por último renumera a sua, ajustando o nome do arquivo, o `revision` e o `down_revision`.

## Variáveis de ambiente

Para desenvolver, nenhuma. Na Vercel, cada ambiente aponta para o próprio banco:

| Variável | Preview | Production |
|---|---|---|
| `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `DATABASE_URL` | `eventos-dev` | Produção |
| `SUPABASE_STORAGE_BUCKET` | `imagens` | `imagens` |

Nos dois, a `DATABASE_URL` usa a porta **6543** do pooler. A 5432 aceita poucas conexões ao mesmo tempo e derruba a API com o erro `EMAXCONNSESSION`.
