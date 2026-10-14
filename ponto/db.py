# -*- coding: utf-8 -*-
"""Conexao com o PostgreSQL.

`get_connection()` devolve um adaptador com a mesma API usada em todo o
projeto (`conexao.cursor(dictionary=True)`, `commit()`, `rollback()`),
por cima do psycopg2.
"""

import psycopg2
from psycopg2 import extras

from ponto.config import DATABASE_URL


class Conexao:
    """Adapta a conexao do psycopg2 a API usada pela aplicacao."""

    def __init__(self, conexao):
        self._conexao = conexao

    def cursor(self, dictionary=False, **kwargs):

        if dictionary:
            return self._conexao.cursor(
                cursor_factory=extras.RealDictCursor,
                **kwargs
            )

        return self._conexao.cursor(**kwargs)

    def commit(self):
        self._conexao.commit()

    def rollback(self):
        self._conexao.rollback()

    def close(self):
        self._conexao.close()

    def __getattr__(self, nome):
        return getattr(self._conexao, nome)


def get_connection():
    return Conexao(
        psycopg2.connect(
            DATABASE_URL,
            connect_timeout=10
        )
    )


def fechar_recursos(conexao=None, cursor=None):

    try:

        if cursor:

            cursor.close()

    except Exception:

        pass

    try:

        if conexao:

            conexao.close()

    except Exception:

        pass
