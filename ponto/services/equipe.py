# -*- coding: utf-8 -*-
"""Responsaveis e funcionarios vinculados."""

from ponto.db import fechar_recursos, get_connection

def obter_funcionarios_responsavel(
    responsavel_id
):

    conexao = None
    cursor = None

    try:

        conexao = get_connection()

        cursor = conexao.cursor(
            dictionary=True
        )

        cursor.execute(
            """
            SELECT
                u.id,
                u.nome,
                u.email,
                u.ativo

            FROM responsavel_funcionario rf

            INNER JOIN usuarios u
                ON u.id = rf.funcionario_id

            WHERE rf.responsavel_id = %s
              AND u.tipo = 'funcionario'

            ORDER BY u.nome ASC
            """,
            (
                responsavel_id,
            )
        )

        return cursor.fetchall()

    except Exception as erro:

        print(
            "Erro ao buscar funcionários "
            "do responsável: "
            f"{erro}"
        )

        return []

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def obter_responsaveis():

    conexao = None
    cursor = None

    try:

        conexao = get_connection()

        cursor = conexao.cursor(
            dictionary=True
        )

        cursor.execute(
            """
            SELECT
                id,
                nome,
                email,
                ativo

            FROM usuarios

            WHERE tipo = 'responsavel'
              AND ativo = 1

            ORDER BY nome ASC
            """
        )

        return cursor.fetchall()

    except Exception as erro:

        print(
            f"Erro ao buscar responsáveis: {erro}"
        )

        return []

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def obter_funcionarios_admin():

    conexao = None
    cursor = None

    try:

        conexao = get_connection()

        cursor = conexao.cursor(
            dictionary=True
        )

        cursor.execute(
            """
            SELECT
                id,
                nome,
                email,
                ativo

            FROM usuarios

            WHERE tipo = 'funcionario'
              AND ativo = 1

            ORDER BY nome ASC
            """
        )

        return cursor.fetchall()

    except Exception as erro:

        print(
            f"Erro ao buscar funcionários: {erro}"
        )

        return []

    finally:

        fechar_recursos(
            conexao,
            cursor
        )
