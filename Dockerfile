# ============================================================
# Ponto Miro — imagem de producao
#
# Build:  docker build -t ponto-miro .
# Run:    docker run -p 8000:8000 --env-file .env ponto-miro
#
# No EasyPanel:
#   Builder      -> Dockerfile (Build Path "/")
#   Dominio      -> target port 8000 (mesmo valor de PORT)
#   Variaveis    -> DATABASE_URL, SECRET_KEY, MASTER_EMAIL,
#                   MASTER_SENHA, TRUST_PROXY=1, SMTP_* (opcional)
#   Storage      -> opcional: volume em /app/instance
# ============================================================

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    FLASK_ENV=production \
    PORT=8000 \
    GUNICORN_WORKERS=2 \
    GUNICORN_TIMEOUT=60 \
    INIT_DB=1

WORKDIR /app

# Dependencias primeiro: mantem o cache de camadas nas mudancas de codigo.
# psycopg2-binary ja traz o libpq, entao nao precisa de build-essential.
COPY requirements.txt ./

RUN pip install --no-cache-dir -r requirements.txt

# Codigo da aplicacao (o .dockerignore deixa de fora .env, .git, .python, etc.)
COPY . .

# gunicorn roda como usuario sem privilegios; instance/ recebe os CSV importados
RUN chmod +x /app/docker/entrypoint.sh \
    && useradd --uid 10000 --home-dir /app --no-create-home --shell /usr/sbin/nologin app \
    && mkdir -p /app/instance \
    && chown -R app:app /app

USER app

EXPOSE 8000

# Verifica a pagina de login (nao depende do banco de dados)
HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
    CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','8000')+'/login', timeout=4)"

ENTRYPOINT ["/app/docker/entrypoint.sh"]
