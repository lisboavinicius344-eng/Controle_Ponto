# -*- coding: utf-8 -*-
"""Consulta e criacao de usuarios."""

from flask import session
from werkzeug.security import generate_password_hash
from ponto.auditoria import registrar_auditoria
from ponto.calculos import email_valido
from ponto.db import fechar_recursos, get_connection

def obter_usuarios():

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
                tipo,
                ativo,
                criado_em,
                atualizado_em

            FROM usuarios

            ORDER BY nome ASC
            """
        )

        return cursor.fetchall()

    except Exception as erro:

        print(
            f"Erro ao buscar usuários: {erro}"
        )

        return []

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def criar_usuario_banco(
    nome,
    email,
    senha,
    tipo
):

    conexao = None
    cursor = None

    try:

        tipos_validos = {
            "funcionario",
            "responsavel",
            "admin"
        }

        if tipo not in tipos_validos:

            return (
                False,
                "Tipo de usuário inválido."
            )

        nome = nome.strip()

        email = (
            email
            .strip()
            .lower()
        )

        if not nome:

            return (
                False,
                "Informe o nome."
            )

        if not email:

            return (
                False,
                "Informe o e-mail."
            )
        if not email_valido(email):

            return (
            False,
            "Informe um e-mail válido."
            )

        if not senha:

            return (
                False,
                "Informe a senha."
            )

        if len(senha) < 6:

            return (
                False,
                "A senha deve possuir pelo menos 6 caracteres."
            )

        conexao = get_connection()

        cursor = conexao.cursor(
            dictionary=True
        )

        cursor.execute(
            """
            SELECT id

            FROM usuarios

            WHERE email = %s

            LIMIT 1
            """,
            (
                email,
            )
        )

        existente = cursor.fetchone()

        if existente:

            return (
                False,
                "Este e-mail já está cadastrado."
            )

        senha_hash = (
            generate_password_hash(
                senha
            )
        )

        cursor.execute(
            """
            INSERT INTO usuarios (
                nome,
                email,
                senha,
                tipo,
                ativo
            )
            VALUES (
                %s,
                %s,
                %s,
                %s,
                1
            )
            RETURNING id
            """,
            (
                nome,
                email,
                senha_hash,
                tipo
            )
        )

        usuario_id = (
            cursor.fetchone()[0]
        )

        conexao.commit()

        registrar_auditoria(
            session.get(
                "usuario_id"
            ),
            "INSERT",
            "usuarios",
            usuario_id,
            None,
            {
                "nome":
                    nome,

                "email":
                    email,

                "tipo":
                    tipo,

                "ativo":
                    1
            },
            "Novo usuário criado pelo administrador."
        )

        return (
            True,
            "Usuário criado com sucesso."
        )

    except Exception as erro:

        if conexao:

            conexao.rollback()

        print(
            f"Erro ao criar usuário: {erro}"
        )

        return (
            False,
            "Não foi possível criar o usuário."
        )

    finally:

        fechar_recursos(
            conexao,
            cursor
        )
