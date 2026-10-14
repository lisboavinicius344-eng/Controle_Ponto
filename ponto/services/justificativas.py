# -*- coding: utf-8 -*-
"""Justificativas de ponto (funcionario e responsavel)."""

from ponto.auditoria import registrar_auditoria
from ponto.db import fechar_recursos, get_connection

def obter_justificativas_usuario(
    usuario_id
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
                j.id,
                j.usuario_id,
                j.data_referencia,
                j.tipo,
                j.descricao,
                j.status,
                j.analisado_por,
                j.analisado_em,
                j.observacao_analise,
                j.criado_em,
                j.atualizado_em,

                a.nome AS nome_analisador

            FROM justificativas j

            LEFT JOIN usuarios a
                ON a.id = j.analisado_por

            WHERE j.usuario_id = %s

            ORDER BY j.criado_em DESC
            """,
            (
                usuario_id,
            )
        )

        return cursor.fetchall()

    except Exception as erro:

        print(
            f"Erro ao buscar justificativas: {erro}"
        )

        return []

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def obter_justificativas_responsavel(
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
                j.id,
                j.usuario_id,
                j.data_referencia,
                j.tipo,
                j.descricao,
                j.status,
                j.analisado_por,
                j.analisado_em,
                j.observacao_analise,
                j.criado_em,
                j.atualizado_em,

                u.nome AS nome_funcionario,
                u.email AS email_funcionario,

                a.nome AS nome_analisador

            FROM justificativas j

            INNER JOIN usuarios u
                ON u.id = j.usuario_id

            INNER JOIN responsavel_funcionario rf
                ON rf.funcionario_id = j.usuario_id

            LEFT JOIN usuarios a
                ON a.id = j.analisado_por

            WHERE rf.responsavel_id = %s

            ORDER BY
                CASE
                    WHEN j.status = 'pendente'
                        THEN 0

                    WHEN j.status = 'aprovada'
                        THEN 1

                    ELSE 2
                END,

                j.criado_em DESC
            """,
            (
                responsavel_id,
            )
        )

        return cursor.fetchall()

    except Exception as erro:

        print(
            "Erro ao buscar justificativas "
            "do responsável: "
            f"{erro}"
        )

        return []

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def analisar_justificativa_banco(
    responsavel_id,
    justificativa_id,
    status,
    observacao
):

    conexao = None
    cursor = None

    try:

        if status not in (
            "aprovada",
            "rejeitada"
        ):

            return (
                False,
                "Status inválido."
            )

        conexao = get_connection()

        cursor = conexao.cursor(
            dictionary=True
        )

        cursor.execute(
            """
            SELECT
                j.*

            FROM justificativas j

            INNER JOIN responsavel_funcionario rf
                ON rf.funcionario_id = j.usuario_id

            WHERE j.id = %s
              AND rf.responsavel_id = %s

            LIMIT 1
            """,
            (
                justificativa_id,
                responsavel_id
            )
        )

        justificativa = cursor.fetchone()

        if not justificativa:

            return (
                False,
                "Justificativa não encontrada."
            )

        if justificativa[
            "status"
        ] != "pendente":

            return (
                False,
                "Esta justificativa já foi analisada."
            )

        cursor.execute(
            """
            UPDATE justificativas

            SET
                status = %s,
                analisado_por = %s,
                analisado_em = NOW(),
                observacao_analise = %s,
                atualizado_em = NOW()

            WHERE id = %s
            """,
            (
                status,
                responsavel_id,
                observacao,
                justificativa_id
            )
        )

        conexao.commit()

        registrar_auditoria(
            responsavel_id,
            "UPDATE",
            "justificativas",
            justificativa_id,
            {
                "status":
                    justificativa[
                        "status"
                    ],

                "analisado_por":
                    justificativa[
                        "analisado_por"
                    ],

                "observacao_analise":
                    justificativa[
                        "observacao_analise"
                    ]
            },
            {
                "status":
                    status,

                "analisado_por":
                    responsavel_id,

                "observacao_analise":
                    observacao
            },
            "Justificativa analisada pelo responsável."
        )

        return (
            True,
            "Justificativa analisada com sucesso."
        )

    except Exception as erro:

        if conexao:

            conexao.rollback()

        print(
            "Erro ao analisar justificativa: "
            f"{erro}"
        )

        return (
            False,
            "Não foi possível analisar a justificativa."
        )

    finally:

        fechar_recursos(
            conexao,
            cursor
        )
