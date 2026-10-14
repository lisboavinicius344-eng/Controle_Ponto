#!/bin/sh
# ============================================================
# Entrada do container.
#
# 1) aplica o schema (db/schema.sql) quando INIT_DB=1;
# 2) inicia o gunicorn na porta $PORT.
#
# Aceita comando alternativo:  docker run ... ponto-miro sh
# ============================================================

set -e

PORT="${PORT:-8000}"
GUNICORN_WORKERS="${GUNICORN_WORKERS:-2}"
GUNICORN_TIMEOUT="${GUNICORN_TIMEOUT:-60}"

echo "[entrypoint] iniciando Ponto Miro em 0.0.0.0:${PORT}"

# ------------------------------------------------------------
# SCHEMA DO BANCO (idempotente: so cria o que falta)
# ------------------------------------------------------------

if [ "${INIT_DB:-1}" = "1" ]; then

    tentativa=1
    maximo="${INIT_DB_TENTATIVAS:-5}"

    while true; do

        if python scripts/init_db.py; then
            break
        fi

        if [ "$tentativa" -ge "$maximo" ]; then
            echo "[entrypoint] AVISO: nao foi possivel aplicar o schema."
            echo "[entrypoint] Verifique DATABASE_URL e o firewall do PostgreSQL."
            echo "[entrypoint] A aplicacao vai iniciar mesmo assim."
            break
        fi

        tentativa=$((tentativa + 1))

        echo "[entrypoint] banco indisponivel; nova tentativa ${tentativa}/${maximo} em ${INIT_DB_ESPERA:-3}s"

        sleep "${INIT_DB_ESPERA:-3}"

    done

else

    echo "[entrypoint] INIT_DB=${INIT_DB} — schema nao sera aplicado."

fi

# ------------------------------------------------------------
# COMANDO ALTERNATIVO (ex.: shell para inspecionar o container)
# ------------------------------------------------------------

if [ "$#" -gt 0 ]; then

    echo "[entrypoint] executando: $*"

    exec "$@"

fi

# ------------------------------------------------------------
# SERVIDOR
# ------------------------------------------------------------

exec gunicorn \
    --workers "${GUNICORN_WORKERS}" \
    --bind "0.0.0.0:${PORT}" \
    --timeout "${GUNICORN_TIMEOUT}" \
    --access-logfile - \
    --error-logfile - \
    --forwarded-allow-ips '*' \
    run:app
