# -*- coding: utf-8 -*-
"""Tokens de recuperacao de senha."""

from datetime import timedelta
import secrets
from ponto.db import fechar_recursos, get_connection
from ponto.relogio import obter_horario_oficial

def obter_token_recuperacao(
    token
):

    conexao = None
    cursor = None

    try:

        token = (
            token or ""
        ).strip()

        if not token:
            return None

        try:

            agora_oficial = (
                obter_horario_oficial()
            )

        except Exception as erro:

            print(
                "Erro ao obter horário oficial "
                f"na recuperação: {erro}"
            )

            return None

        conexao = get_connection()

        cursor = conexao.cursor(
            dictionary=True
        )

        cursor.execute(
            """
            SELECT
                rs.id,
                rs.usuario_id,
                rs.token,
                rs.expira_em,
                rs.usado,

                u.nome,
                u.email,
                u.ativo

            FROM recuperacao_senha rs

            INNER JOIN usuarios u
                ON u.id = rs.usuario_id

            WHERE rs.token = %s
              AND rs.usado = 0
              AND rs.expira_em > %s

            LIMIT 1
            """,
            (
                token,
                agora_oficial
            )
        )

        return cursor.fetchone()

    except Exception as erro:

        print(
            "Erro ao validar token de "
            f"recuperação: {erro}"
        )

        return None

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def criar_token_recuperacao(
    email
):

    conexao = None
    cursor = None

    try:

        email = (
            email or ""
        ).strip().lower()

        if not email:

            return (
                False,
                None,
                None,
                "Informe o e-mail."
            )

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

            WHERE email = %s

            LIMIT 1
            """,
            (
                email,
            )
        )

        usuario = cursor.fetchone()

        # Não revelar ao usuário se o e-mail
        # existe ou não no sistema.
        if not usuario:

            return (
                True,
                None,
                None,
                "Solicitação processada."
            )

        if not usuario["ativo"]:

            return (
                True,
                None,
                None,
                "Solicitação processada."
            )

        agora_oficial = (
            obter_horario_oficial()
        )

        expira_em = (
            agora_oficial
            + timedelta(
                minutes=30
            )
        )

        # Invalida tokens anteriores.
        cursor.execute(
            """
            UPDATE recuperacao_senha

            SET
                usado = 1

            WHERE usuario_id = %s
              AND usado = 0
            """,
            (
                usuario["id"],
            )
        )

        token = secrets.token_urlsafe(
            48
        )

        cursor.execute(
            """
            INSERT INTO recuperacao_senha (
                usuario_id,
                token,
                expira_em,
                usado
            )

            VALUES (
                %s,
                %s,
                %s,
                0
            )
            """,
            (
                usuario["id"],
                token,
                expira_em
            )
        )

        conexao.commit()

        return (
            True,
            token,
            usuario,
            "Solicitação processada."
        )

    except Exception as erro:

        if conexao:

            conexao.rollback()

        print(
            "Erro ao criar token de "
            f"recuperação: {erro}"
        )

        return (
            False,
            None,
            None,
            "Não foi possível iniciar "
            "a recuperação de senha."
        )

    finally:

        fechar_recursos(
            conexao,
            cursor
        )
