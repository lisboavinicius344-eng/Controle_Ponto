# -*- coding: utf-8 -*-
"""Registro e consulta de auditoria."""

import json
from ponto.db import fechar_recursos, get_connection

def registrar_auditoria(
    usuario_id,
    acao,
    tabela,
    registro_id=None,
    dados_anteriores=None,
    dados_novos=None,
    descricao=None
):
    

    conexao = None
    cursor = None

    try:

        conexao = get_connection()

        cursor = conexao.cursor()

        anteriores_json = None
        novos_json = None

        if dados_anteriores is not None:

            anteriores_json = json.dumps(
                dados_anteriores,
                ensure_ascii=False,
                default=str
            )

        if dados_novos is not None:

            novos_json = json.dumps(
                dados_novos,
                ensure_ascii=False,
                default=str
            )

        cursor.execute(
            """
            INSERT INTO auditoria (
                usuario_id,
                acao,
                tabela,
                registro_id,
                dados_anteriores,
                dados_novos,
                descricao
            )
            VALUES (
                %s,
                %s,
                %s,
                %s,
                %s,
                %s,
                %s
            )
            """,
            (
                usuario_id,
                acao,
                tabela,
                registro_id,
                anteriores_json,
                novos_json,
                descricao
            )
        )

        conexao.commit()

    except Exception as erro:

        print(
            f"Erro ao registrar auditoria: {erro}"
        )

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def registrar_auditoria_transacional(
    cursor,
    usuario_id,
    acao,
    tabela,
    registro_id=None,
    dados_anteriores=None,
    dados_novos=None,
    descricao=None
):

    anteriores_json = None
    novos_json = None

    if dados_anteriores is not None:

        anteriores_json = json.dumps(
            dados_anteriores,
            ensure_ascii=False,
            default=str
        )

    if dados_novos is not None:

        novos_json = json.dumps(
            dados_novos,
            ensure_ascii=False,
            default=str
        )

    cursor.execute(
        """
        INSERT INTO auditoria (
            usuario_id,
            acao,
            tabela,
            registro_id,
            dados_anteriores,
            dados_novos,
            descricao
        )
        VALUES (
            %s,
            %s,
            %s,
            %s,
            %s,
            %s,
            %s
        )
        """,
        (
            usuario_id,
            acao,
            tabela,
            registro_id,
            anteriores_json,
            novos_json,
            descricao
        )
    )


def obter_auditoria(
    acao=None,
    tabela=None
):

    conexao = None
    cursor = None

    try:

        conexao = get_connection()

        cursor = conexao.cursor(
            dictionary=True
        )

        consulta = """
            SELECT
                a.id,
                a.usuario_id,
                a.acao,
                a.tabela,
                a.registro_id,
                a.dados_anteriores,
                a.dados_novos,
                a.descricao,
                a.criado_em,

                u.nome AS usuario_nome,
                u.email AS usuario_email

            FROM auditoria a

            LEFT JOIN usuarios u
                ON u.id = a.usuario_id

            WHERE 1 = 1
        """

        parametros = []

        acoes_validas = {
            "INSERT",
            "UPDATE",
            "DELETE",
            "LOGIN",
            "LOGOUT"
        }

        if (
            acao
            and acao in acoes_validas
        ):

            consulta += """
                AND a.acao = %s
            """

            parametros.append(
                acao
            )

        if tabela:

            consulta += """
                AND a.tabela LIKE %s
            """

            parametros.append(
                f"%{tabela.strip()}%"
            )

        consulta += """
            ORDER BY a.criado_em DESC
            LIMIT 300
        """

        cursor.execute(
            consulta,
            tuple(parametros)
        )

        registros = cursor.fetchall()

        for registro in registros:

            if registro[
                "dados_anteriores"
            ]:

                try:

                    dados = registro[
                        "dados_anteriores"
                    ]

                    if isinstance(
                        dados,
                        str
                    ):

                        dados = json.loads(
                            dados
                        )

                    registro[
                        "dados_anteriores"
                    ] = json.dumps(
                        dados,
                        ensure_ascii=False,
                        indent=2,
                        default=str
                    )

                except Exception:

                    registro[
                        "dados_anteriores"
                    ] = str(
                        registro[
                            "dados_anteriores"
                        ]
                    )

            if registro[
                "dados_novos"
            ]:

                try:

                    dados = registro[
                        "dados_novos"
                    ]

                    if isinstance(
                        dados,
                        str
                    ):

                        dados = json.loads(
                            dados
                        )

                    registro[
                        "dados_novos"
                    ] = json.dumps(
                        dados,
                        ensure_ascii=False,
                        indent=2,
                        default=str
                    )

                except Exception:

                    registro[
                        "dados_novos"
                    ] = str(
                        registro[
                            "dados_novos"
                        ]
                    )

        return registros

    except Exception as erro:

        print(
            f"Erro ao buscar auditoria: {erro}"
        )

        return []

    finally:

        fechar_recursos(
            conexao,
            cursor
        )
