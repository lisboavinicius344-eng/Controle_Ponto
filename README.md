# Ponto Miro — Controle de Ponto

Sistema de controle de jornadas, registros de ponto, justificativas e
relatórios, com perfis de **funcionário**, **responsável**, **admin** e
um usuário **master** definido no ambiente.

## Estrutura do projeto

```
ponto/                      aplicacao Flask (application factory)
├── __init__.py             create_app() - monta a app e registra os blueprints
├── config.py               toda a configuracao vem do ambiente (.env)
├── db.py                   conexao PostgreSQL (psycopg2) + fechar_recursos
├── seguranca.py            CSRF, sessao, rate limiting, permissoes, master
├── relogio.py              horario oficial (API externa) com cache
├── email.py                envio de e-mail de recuperacao de senha
├── recuperacao.py          tokens de recuperacao de senha
├── calculos.py             funcoes puras de jornada, CPF e e-mail
├── auditoria.py            registro e consulta de auditoria
├── services/               regras de negocio e acesso a dados
│   ├── jornadas.py         jornadas e dias/horarios
│   ├── vinculos.py         vinculos responsavel<->funcionario e de jornada
│   ├── registros.py        registros de ponto
│   ├── usuarios.py         consulta e criacao de usuarios
│   ├── justificativas.py   justificativas de ponto
│   ├── importacao.py       importacao de funcionarios por CSV
│   ├── equipe.py           responsaveis e funcionarios
│   └── relatorios.py       relatorio consolidado do funcionario
└── routes/                 rotas (blueprints)
    ├── auth.py             login, logout, recuperacao de senha
    ├── funcionario.py      painel do funcionario
    ├── responsavel.py      painel do responsavel
    ├── admin_*.py          painel administrativo
    └── erros.py            handlers de erro (403/404)

db/schema.sql               schema do PostgreSQL (idempotente)
scripts/init_db.py          aplica o schema no banco configurado
templates/                  paginas Jinja2
static/                     CSS, manifest e assets da marca
tests/                      testes unitarios da logica pura

Dockerfile                  imagem de producao (python slim + gunicorn)
docker/entrypoint.sh        aplica o schema e inicia o gunicorn
docker-compose.yml          teste local (aplicacao + PostgreSQL descartavel)
```

## Como rodar localmente

```bash
pip install -r requirements.txt

cp .env.example .env       # e preencher os valores

python scripts/init_db.py  # cria as tabelas (idempotente)

python run.py              # http://localhost:5000
```

## Variáveis de ambiente (.env)

| Variavel | Obrigatoria | Descricao |
| --- | --- | --- |
| `DATABASE_URL` | sim | URL do PostgreSQL |
| `SECRET_KEY` | sim (producao) | chave de sessao |
| `MASTER_EMAIL` | sim (producao) | e-mail do usuario master |
| `MASTER_SENHA` | sim (producao) | senha do usuario master |
| `MASTER_NOME` | nao | nome exibido do master (padrao: Master) |
| `FLASK_ENV` | nao | `production` (padrao) ou `development` |
| `TRUST_PROXY` | sim (atras de proxy) | `1` quando houver proxy reverso (EasyPanel) |
| `SESSION_COOKIE_SECURE` | nao | `1` em producao com HTTPS |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USUARIO` / `SMTP_SENHA` / `EMAIL_REMETENTE` | nao | necessarios para recuperacao de senha por e-mail |

## Usuário master

O master **não fica no banco**: ele autentica apenas com as credenciais
`MASTER_EMAIL` / `MASTER_SENHA` do `.env` e entra com permissão de
administrador. É ele quem cria os novos usuários (funcionário,
responsável e admin) pelo painel em *Usuários*.

## Banco de dados (PostgreSQL)

A conexão é feita inteiramente por `DATABASE_URL`:

```
DATABASE_URL=postgres://USUARIO:SENHA@HOST:5432/BANCO?sslmode=disable
```

As tabelas são criadas por [db/schema.sql](db/schema.sql), um script
idempotente (nunca altera nem apaga dados):

```bash
python scripts/init_db.py
```

## Testes

```bash
python -m unittest discover -s tests -v
```

## Produção

```bash
gunicorn -w 2 -b 0.0.0.0:8000 --timeout 60 run:app
```

Requisitos: HTTPS na frente do gunicorn (proxy reverso), variáveis do
`.env` preenchidas e o IP do servidor liberado no firewall do PostgreSQL.

## Docker / EasyPanel

O [Dockerfile](Dockerfile) sobe a aplicação como usuário sem privilégios,
com gunicorn na porta **8000** e aplicação automática do schema no boot.

### Testar localmente antes de publicar

```bash
docker compose up --build      # http://localhost:8000
```

O [docker-compose.yml](docker-compose.yml) sobe um PostgreSQL descartável
junto da aplicação — só para teste local, com credenciais de exemplo.

### Passo a passo no EasyPanel

1. **Create Service → App**, aponte para este repositório, deixe o **Build
   Path** em `/` e escolha **Dockerfile** como builder — o EasyPanel já
   detecta o `Dockerfile` da raiz automaticamente.
2. **Domain → Target port**: `8000`, que é a porta em que o gunicorn escuta
   dentro do container (`0.0.0.0:8000`). O campo *Ports* do painel serve
   para tráfego TCP/UDP que não é HTTP — não é o caso aqui. Se quiser outra
   porta, ajuste `PORT` e o target do domínio para o **mesmo** valor.
3. **Environment** — cadastre as variáveis:

   | Variável | Valor |
   | --- | --- |
   | `FLASK_ENV` | `production` |
   | `SECRET_KEY` | chave gerada com `python -c "import secrets; print(secrets.token_hex(32))"` |
   | `DATABASE_URL` | `postgres://usuario:senha@nome-do-servico-do-banco:5432/banco` |
   | `MASTER_EMAIL` / `MASTER_SENHA` | credenciais do usuário master |
   | `SESSION_COOKIE_SECURE` | `1` (o EasyPanel publica em HTTPS) |
   | `TRUST_PROXY` | `1` (a aplicação fica atrás do proxy do EasyPanel) |
   | `SMTP_*` / `EMAIL_REMETENTE` | opcional, só para recuperação de senha |

4. Caso use o banco do próprio EasyPanel, copie o **hostname interno** do
   serviço de PostgreSQL (não use o IP público) na `DATABASE_URL`.
5. **Deploy**. No boot o container aplica [db/schema.sql](db/schema.sql)
   (idempotente: cria apenas o que falta, nunca altera dados) e sobe o
   gunicorn. Se o banco ainda não responder, ele tenta novamente antes de
   desistir — a aplicação inicia de qualquer forma para não travar o painel.

### Variáveis extras do container

| Variável | Padrão | Descrição |
| --- | --- | --- |
| `PORT` | `8000` | porta do gunicorn |
| `GUNICORN_WORKERS` | `2` | número de processos |
| `GUNICORN_TIMEOUT` | `60` | timeout em segundos |
| `INIT_DB` | `1` | aplica o schema no boot (`0` desativa) |
| `INIT_DB_TENTATIVAS` | `5` | tentativas de conexão antes de desistir |

### Health check

O `HEALTHCHECK` da imagem consulta `GET /login` (não depende do banco). O
EasyPanel não documenta um health check próprio para serviços do tipo App,
então é este que reporta o estado do container.

### Storage (opcional)

As prévias de importação de CSV ficam em `instance/`, dentro do container
(que é recriado a cada deploy). Para mantê-las, use a aba **Storage**:

- **Volume** (recomendado): ao montar um volume novo sobre `/app/instance`,
  o Docker copia a pasta da imagem junto com o dono (`uid 10000`) e a
  aplicação grava normalmente.
- **Bind** (pasta do servidor): rode `chown 10000:10000` no caminho do host
  antes — a aplicação roda sem privilégios e não escreve em pasta de root.

O [docker-compose.yml](docker-compose.yml) já demonstra esse volume no
teste local.

### Aplicar o schema na mão

O container aplica o schema no boot (`INIT_DB=1`). Se preferir fazer
manualmente, abra **Shell** no painel do serviço e rode:

```bash
python scripts/init_db.py
```

### Variáveis e o build

O EasyPanel repassa as variáveis do serviço também como *build args* do
Docker. Este `Dockerfile` de propósito não declara nenhum `ARG` — assim
nenhum valor sensível entra em camada da imagem — e o `.dockerignore` mantém
o `.env` fora do contexto de build. Não use *build args* para segredos.

Para inspecionar o container, o entrypoint aceita um comando alternativo:

```bash
docker run --rm --env-file .env ponto-miro sh
```
