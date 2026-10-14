# -*- coding: utf-8 -*-
"""Registros de ponto do dia e por funcionario."""

from datetime import datetime
from ponto.calculos import formatar_tipo_registro
from ponto.db import fechar_recursos, get_connection
from ponto.relogio import obter_horario_oficial

def obter_registros_hoje(
    usuario_id,
    data_referencia=None
):

    if data_referencia is None:

        data_referencia = (
            obter_horario_oficial().date()
        )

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
                usuario_id,
                tipo,
                registrado_em,
                observacao,
                criado_em

            FROM registros_ponto

            WHERE usuario_id = %s

              AND DATE(registrado_em)
                  = %s

            ORDER BY registrado_em ASC
            """,
            (
                usuario_id,
                data_referencia
            )
        )

        registros = cursor.fetchall()

        for registro in registros:

            descricao = (
                formatar_tipo_registro(
                    registro["tipo"]
                )
            )

            registro[
                "tipo_formatado"
            ] = descricao

            registro[
                "descricao"
            ] = descricao

        return registros

    except Exception as erro:

        print(
            f"Erro ao buscar registros de hoje: {erro}"
        )

        return []

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def obter_registros_funcionario_responsavel(
    responsavel_id,
    funcionario_id,
    data_referencia=None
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
            SELECT id

            FROM responsavel_funcionario

            WHERE responsavel_id = %s
              AND funcionario_id = %s

            LIMIT 1
            """,
            (
                responsavel_id,
                funcionario_id
            )
        )

        vinculo = cursor.fetchone()

        if not vinculo:

            return None

        cursor.execute(
            """
            SELECT
                id,
                nome,
                email,
                tipo,
                ativo

            FROM usuarios

            WHERE id = %s
              AND tipo = 'funcionario'

            LIMIT 1
            """,
            (
                funcionario_id,
            )
        )

        funcionario = cursor.fetchone()

        if not funcionario:

            return None

        if data_referencia is None:

            data_referencia = (
                datetime.now().date()
            )

        cursor.execute(
            """
            SELECT
                rp.id,
                rp.usuario_id,
                rp.tipo,
                rp.registrado_em,
                rp.observacao,
                rp.criado_em

            FROM registros_ponto rp

            WHERE rp.usuario_id = %s
              AND DATE(rp.registrado_em) = %s

            ORDER BY rp.registrado_em ASC
            """,
            (
                funcionario_id,
                data_referencia
            )
        )

        registros = cursor.fetchall()

        for registro in registros:

            descricao = (
                formatar_tipo_registro(
                    registro["tipo"]
                )
            )

            registro[
                "tipo_formatado"
            ] = descricao

            registro[
                "descricao"
            ] = descricao

        return {
            "funcionario":
                funcionario,

            "registros":
                registros
        }

    except Exception as erro:

        print(
            "Erro ao buscar registros "
            "do funcionário para o responsável: "
            f"{erro}"
        )

        return None

    finally:

        fechar_recursos(
            conexao,
            cursor
        )
