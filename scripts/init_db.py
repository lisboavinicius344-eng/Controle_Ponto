# -*- coding: utf-8 -*-
"""Aplica o schema do banco (db/schema.sql) no PostgreSQL configurado.

Uso:
    python scripts/init_db.py

O script e idempotente: usa CREATE ... IF NOT EXISTS e apenas ADICIONA
estruturas que ainda nao existem. Ele nunca altera nem apaga dados.
"""

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(RAIZ))

import psycopg2  # noqa: E402

from ponto.config import DATABASE_URL  # noqa: E402

SCHEMA = RAIZ / "db" / "schema.sql"


def inicializar_banco():
    """Conecta no PostgreSQL e aplica o schema."""

    if not SCHEMA.exists():

        raise SystemExit(
            f"Arquivo de schema nao encontrado: {SCHEMA}"
        )

    sql = SCHEMA.read_text(encoding="utf-8")

    print("Conectando no PostgreSQL...")

    conexao = psycopg2.connect(DATABASE_URL, connect_timeout=10)

    try:

        with conexao:

            with conexao.cursor() as cursor:

                cursor.execute(sql)

        print("Schema aplicado com sucesso.")

        with conexao.cursor() as cursor:

            cursor.execute(
                """
                SELECT table_name

                FROM information_schema.tables

                WHERE table_schema = 'public'

                ORDER BY table_name
                """
            )

            tabelas = [linha[0] for linha in cursor.fetchall()]

        print(
            "Tabelas disponiveis (%d): %s"
            % (len(tabelas), ", ".join(tabelas))
        )

    finally:

        conexao.close()

    return tabelas


if __name__ == "__main__":

    try:

        inicializar_banco()

    except Exception as erro:

        print(f"Falha ao inicializar o banco: {erro}")

        sys.exit(1)
