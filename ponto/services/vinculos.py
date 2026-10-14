# -*- coding: utf-8 -*-
"""Vinculos responsavel<->funcionario e vinculos de jornada."""

from datetime import datetime
from datetime import timedelta
from flask import session
from ponto.auditoria import registrar_auditoria, registrar_auditoria_transacional
from ponto.db import fechar_recursos, get_connection

def obter_vinculos():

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
                rf.id,
                rf.responsavel_id,
                rf.funcionario_id,
                rf.criado_em,

                r.nome AS responsavel_nome,
                r.email AS responsavel_email,

                f.nome AS funcionario_nome,
                f.email AS funcionario_email

            FROM responsavel_funcionario rf

            INNER JOIN usuarios r
                ON r.id = rf.responsavel_id

            INNER JOIN usuarios f
                ON f.id = rf.funcionario_id

            ORDER BY rf.criado_em DESC
            """
        )

        return cursor.fetchall()

    except Exception as erro:

        print(
            f"Erro ao buscar vínculos: {erro}"
        )

        return []

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def criar_vinculo_banco(
    responsavel_id,
    funcionario_id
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
                id,
                nome,
                tipo,
                ativo

            FROM usuarios

            WHERE id = %s

            LIMIT 1
            """,
            (
                responsavel_id,
            )
        )

        responsavel = cursor.fetchone()

        if not responsavel:

            return (
                False,
                "Responsável não encontrado."
            )

        if responsavel[
            "tipo"
        ] != "responsavel":

            return (
                False,
                "O usuário selecionado não é um responsável."
            )

        if not responsavel[
            "ativo"
        ]:

            return (
                False,
                "O responsável está desativado."
            )

        cursor.execute(
            """
            SELECT
                id,
                nome,
                tipo,
                ativo

            FROM usuarios

            WHERE id = %s

            LIMIT 1
            """,
            (
                funcionario_id,
            )
        )

        funcionario = cursor.fetchone()

        if not funcionario:

            return (
                False,
                "Funcionário não encontrado."
            )

        if funcionario[
            "tipo"
        ] != "funcionario":

            return (
                False,
                "O usuário selecionado não é um funcionário."
            )

        if not funcionario[
            "ativo"
        ]:

            return (
                False,
                "O funcionário está desativado."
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

        existente = cursor.fetchone()

        if existente:

            return (
                False,
                "Este vínculo já existe."
            )

        cursor.execute(
            """
            INSERT INTO responsavel_funcionario (
                responsavel_id,
                funcionario_id
            )
            VALUES (
                %s,
                %s
            )
            RETURNING id
            """,
            (
                responsavel_id,
                funcionario_id
            )
        )

        vinculo_id = (
            cursor.fetchone()[0]
        )

        conexao.commit()

        registrar_auditoria(
            session.get(
                "usuario_id"
            ),
            "INSERT",
            "responsavel_funcionario",
            vinculo_id,
            None,
            {
                "responsavel_id":
                    responsavel_id,

                "funcionario_id":
                    funcionario_id
            },
            "Novo vínculo entre responsável e funcionário criado."
        )

        return (
            True,
            "Vínculo criado com sucesso."
        )

    except Exception as erro:

        if conexao:

            conexao.rollback()

        print(
            f"Erro ao criar vínculo: {erro}"
        )

        return (
            False,
            "Não foi possível criar o vínculo."
        )

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def remover_vinculo_banco(
    vinculo_id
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
                id,
                responsavel_id,
                funcionario_id

            FROM responsavel_funcionario

            WHERE id = %s

            LIMIT 1
            """,
            (
                vinculo_id,
            )
        )

        vinculo = cursor.fetchone()

        if not vinculo:

            return (
                False,
                "Vínculo não encontrado."
            )

        cursor.execute(
            """
            DELETE FROM responsavel_funcionario

            WHERE id = %s
            """,
            (
                vinculo_id,
            )
        )

        conexao.commit()

        registrar_auditoria(
            session.get(
                "usuario_id"
            ),
            "DELETE",
            "responsavel_funcionario",
            vinculo_id,
            {
                "responsavel_id":
                    vinculo[
                        "responsavel_id"
                    ],

                "funcionario_id":
                    vinculo[
                        "funcionario_id"
                    ]
            },
            None,
            "Vínculo entre responsável e funcionário removido."
        )

        return (
            True,
            "Vínculo removido com sucesso."
        )

    except Exception as erro:

        if conexao:

            conexao.rollback()

        print(
            f"Erro ao remover vínculo: {erro}"
        )

        return (
            False,
            "Não foi possível remover o vínculo."
        )

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def obter_vinculos_jornada():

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
                uj.id,
                uj.usuario_id,
                uj.jornada_id,
                uj.data_inicio,
                uj.data_fim,

                u.nome AS funcionario_nome,
                u.email AS funcionario_email,

                j.nome AS jornada_nome,
                j.carga_diaria_minutos

            FROM usuario_jornadas uj

            INNER JOIN usuarios u
                ON u.id = uj.usuario_id

            INNER JOIN jornadas j
                ON j.id = uj.jornada_id

            WHERE u.tipo = 'funcionario'

            ORDER BY
                u.nome ASC,
                uj.data_inicio DESC
            """
        )

        return cursor.fetchall()

    except Exception as erro:

        print(
            "Erro ao buscar vínculos de jornada: "
            f"{erro}"
        )

        return []

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def criar_vinculo_jornada_banco(
    usuario_id,
    jornada_id,
    data_inicio,
    data_fim=None
):

    conexao = None
    cursor = None

    try:

        try:
            data_inicio_obj = datetime.strptime(
                data_inicio,
                "%Y-%m-%d"
            ).date()

        except (
            ValueError,
            TypeError
        ):

            return (
                False,
                "A data de início é inválida."
            )

        data_fim_obj = None

        if data_fim:

            try:
                data_fim_obj = datetime.strptime(
                    data_fim,
                    "%Y-%m-%d"
                ).date()

            except (
                ValueError,
                TypeError
            ):

                return (
                    False,
                    "A data de término é inválida."
                )

            if data_fim_obj < data_inicio_obj:

                return (
                    False,
                    "A data de término não pode ser anterior à data de início."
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
                tipo,
                ativo

            FROM usuarios

            WHERE id = %s

            LIMIT 1
            """,
            (
                usuario_id,
            )
        )

        funcionario = cursor.fetchone()

        if not funcionario:

            return (
                False,
                "Funcionário não encontrado."
            )

        if funcionario["tipo"] != "funcionario":

            return (
                False,
                "O usuário selecionado não é um funcionário."
            )

        if not funcionario["ativo"]:

            return (
                False,
                "O funcionário está desativado."
            )

        cursor.execute(
            """
            SELECT
                id,
                nome,
                ativo

            FROM jornadas

            WHERE id = %s

            LIMIT 1
            """,
            (
                jornada_id,
            )
        )

        jornada = cursor.fetchone()

        if not jornada:

            return (
                False,
                "Jornada não encontrada."
            )

        if not jornada["ativo"]:

            return (
                False,
                "A jornada selecionada está desativada."
            )

        cursor.execute(
            """
            SELECT
                id,
                jornada_id,
                data_inicio,
                data_fim

            FROM usuario_jornadas

            WHERE usuario_id = %s

              AND data_inicio <= %s

              AND (
                    data_fim IS NULL
                    OR data_fim >= %s
                  )

            LIMIT 1
            """,
            (
                usuario_id,
                data_fim_obj or data_inicio_obj,
                data_inicio_obj
            )
        )

        if cursor.fetchone():

            return (
                False,
                (
                    "Já existe uma jornada vinculada ao "
                    "funcionário no período informado."
                )
            )

        cursor.execute(
            """
            SELECT
                id

            FROM usuario_jornadas

            WHERE usuario_id = %s

              AND jornada_id = %s

              AND data_inicio = %s

            LIMIT 1
            """,
            (
                usuario_id,
                jornada_id,
                data_inicio_obj
            )
        )

        if cursor.fetchone():

            return (
                False,
                "Este vínculo já existe."
            )

        cursor.execute(
            """
            INSERT INTO usuario_jornadas (
                usuario_id,
                jornada_id,
                data_inicio,
                data_fim
            )

            VALUES (
                %s,
                %s,
                %s,
                %s
            )
            RETURNING id
            """,
            (
                usuario_id,
                jornada_id,
                data_inicio_obj,
                data_fim_obj
            )
        )

        vinculo_id = cursor.fetchone()[0]

        conexao.commit()

        registrar_auditoria(
            session.get(
                "usuario_id"
            ),
            "INSERT",
            "usuario_jornadas",
            vinculo_id,
            None,
            {
                "usuario_id":
                    usuario_id,

                "jornada_id":
                    jornada_id,

                "data_inicio":
                    data_inicio_obj,

                "data_fim":
                    data_fim_obj
            },
            (
                "Vínculo de jornada criado "
                f"para o funcionário '{funcionario['nome']}'."
            )
        )

        return (
            True,
            "Vínculo de jornada criado com sucesso."
        )

    except Exception as erro:

        if conexao:

            conexao.rollback()

        print(
            "Erro ao criar vínculo de jornada: "
            f"{erro}"
        )

        return (
            False,
            "Não foi possível criar o vínculo de jornada."
        )

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def encerrar_vinculo_jornada_banco(
    vinculo_id,
    data_fim
):

    conexao = None
    cursor = None

    try:

        try:
            data_fim_obj = datetime.strptime(
                data_fim,
                "%Y-%m-%d"
            ).date()

        except (
            ValueError,
            TypeError
        ):

            return (
                False,
                "A data de término é inválida."
            )

        conexao = get_connection()

        cursor = conexao.cursor(
            dictionary=True
        )

        cursor.execute(
            """
            SELECT
                uj.id,
                uj.usuario_id,
                uj.jornada_id,
                uj.data_inicio,
                uj.data_fim,

                u.nome AS funcionario_nome,
                j.nome AS jornada_nome

            FROM usuario_jornadas uj

            INNER JOIN usuarios u
                ON u.id = uj.usuario_id

            INNER JOIN jornadas j
                ON j.id = uj.jornada_id

            WHERE uj.id = %s

            LIMIT 1
            """,
            (
                vinculo_id,
            )
        )

        vinculo = cursor.fetchone()

        if not vinculo:

            return (
                False,
                "Vínculo de jornada não encontrado."
            )

        if vinculo["data_fim"] is not None:

            return (
                False,
                "Este vínculo já possui uma data de término."
            )

        if data_fim_obj < vinculo["data_inicio"]:

            return (
                False,
                (
                    "A data de término não pode ser anterior "
                    "à data de início do vínculo."
                )
            )

        cursor.execute(
            """
            UPDATE usuario_jornadas

            SET data_fim = %s

            WHERE id = %s
            """,
            (
                data_fim_obj,
                vinculo_id
            )
        )

        conexao.commit()

        registrar_auditoria(
            session.get(
                "usuario_id"
            ),
            "UPDATE",
            "usuario_jornadas",
            vinculo_id,
            {
                "usuario_id":
                    vinculo["usuario_id"],

                "jornada_id":
                    vinculo["jornada_id"],

                "data_inicio":
                    vinculo["data_inicio"],

                "data_fim":
                    None
            },
            {
                "usuario_id":
                    vinculo["usuario_id"],

                "jornada_id":
                    vinculo["jornada_id"],

                "data_inicio":
                    vinculo["data_inicio"],

                "data_fim":
                    data_fim_obj
            },
            (
                "Vínculo de jornada encerrado "
                f"para o funcionário "
                f"'{vinculo['funcionario_nome']}'."
            )
        )

        return (
            True,
            "Vínculo de jornada encerrado com sucesso."
        )

    except Exception as erro:

        if conexao:

            conexao.rollback()

        print(
            "Erro ao encerrar vínculo "
            f"de jornada: {erro}"
        )

        return (
            False,
            "Não foi possível encerrar o vínculo."
        )

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def trocar_vinculo_jornada_banco(
    usuario_id,
    nova_jornada_id,
    nova_data_inicio
):

    conexao = None
    cursor = None

    try:

        try:

            data_inicio_obj = datetime.strptime(
                nova_data_inicio,
                "%Y-%m-%d"
            ).date()

        except (
            ValueError,
            TypeError
        ):

            return (
                False,
                "A data de início da nova jornada é inválida."
            )

        conexao = get_connection()

        cursor = conexao.cursor(
            dictionary=True
        )

        # ====================================================
        # FUNCIONÁRIO
        # ====================================================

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

            LIMIT 1
            """,
            (
                usuario_id,
            )
        )

        funcionario = cursor.fetchone()

        if not funcionario:

            return (
                False,
                "Funcionário não encontrado."
            )

        if funcionario["tipo"] != "funcionario":

            return (
                False,
                "O usuário selecionado não é um funcionário."
            )

        if not funcionario["ativo"]:

            return (
                False,
                "O funcionário está desativado."
            )

        # ====================================================
        # NOVA JORNADA
        # ====================================================

        cursor.execute(
            """
            SELECT
                id,
                nome,
                carga_diaria_minutos,
                ativo

            FROM jornadas

            WHERE id = %s

            LIMIT 1
            """,
            (
                nova_jornada_id,
            )
        )

        nova_jornada = cursor.fetchone()

        if not nova_jornada:

            return (
                False,
                "Jornada não encontrada."
            )

        if not nova_jornada["ativo"]:

            return (
                False,
                "A nova jornada está desativada."
            )

        # ====================================================
        # JORNADA ATUAL
        # ====================================================

        cursor.execute(
            """
            SELECT
                uj.id,
                uj.usuario_id,
                uj.jornada_id,
                uj.data_inicio,
                uj.data_fim,

                j.nome AS jornada_nome

            FROM usuario_jornadas uj

            INNER JOIN jornadas j
                ON j.id = uj.jornada_id

            WHERE uj.usuario_id = %s

              AND uj.data_fim IS NULL

            ORDER BY uj.data_inicio DESC

            LIMIT 1

            FOR UPDATE
            """,
            (
                usuario_id,
            )
        )

        jornada_atual = cursor.fetchone()

        if not jornada_atual:

            return (
                False,
                "O funcionário não possui uma jornada vigente."
            )

        if (
            jornada_atual["jornada_id"]
            == nova_jornada_id
        ):

            return (
                False,
                "A nova jornada é igual à jornada atual."
            )

        if (
            data_inicio_obj
            <= jornada_atual["data_inicio"]
        ):

            return (
                False,
                (
                    "A nova jornada deve começar depois "
                    "do início da jornada atual."
                )
            )

        # ====================================================
        # VERIFICA SOBREPOSIÇÃO COM OUTROS VÍNCULOS
        # ====================================================

        cursor.execute(
            """
            SELECT
                id,
                jornada_id,
                data_inicio,
                data_fim

            FROM usuario_jornadas

            WHERE usuario_id = %s

              AND id <> %s

              AND data_inicio <= %s

              AND (
                    data_fim IS NULL
                    OR data_fim >= %s
                  )

            LIMIT 1
            """,
            (
                usuario_id,
                jornada_atual["id"],
                data_inicio_obj,
                data_inicio_obj
            )
        )

        conflito = cursor.fetchone()

        if conflito:

            return (
                False,
                (
                    "Já existe outro vínculo de jornada "
                    "que entra em conflito com a data informada."
                )
            )

        # ====================================================
        # ENCERRA JORNADA ATUAL
        # ====================================================

        data_fim_atual = (
            data_inicio_obj
            - timedelta(days=1)
        )

        cursor.execute(
            """
            UPDATE usuario_jornadas

            SET
                data_fim = %s

            WHERE id = %s
            """,
            (
                data_fim_atual,
                jornada_atual["id"]
            )
        )

        # ====================================================
        # CRIA NOVA JORNADA
        # ====================================================

        cursor.execute(
            """
            INSERT INTO usuario_jornadas (
                usuario_id,
                jornada_id,
                data_inicio,
                data_fim
            )

            VALUES (
                %s,
                %s,
                %s,
                NULL
            )
            RETURNING id
            """,
            (
                usuario_id,
                nova_jornada_id,
                data_inicio_obj
            )
        )

        novo_vinculo_id = (
            cursor.fetchone()[0]
        )

        # ====================================================
        # AUDITORIA NA MESMA TRANSAÇÃO
        # ====================================================

        registrar_auditoria_transacional(
            cursor,
            session.get(
                "usuario_id"
            ),
            "UPDATE",
            "usuario_jornadas",
            novo_vinculo_id,
            {
                "usuario_id":
                    usuario_id,

                "jornada_anterior_id":
                    jornada_atual["jornada_id"],

                "jornada_anterior_nome":
                    jornada_atual["jornada_nome"],

                "data_inicio_anterior":
                    jornada_atual["data_inicio"],

                "data_fim_anterior":
                    None
            },
            {
                "usuario_id":
                    usuario_id,

                "nova_jornada_id":
                    nova_jornada_id,

                "nova_jornada_nome":
                    nova_jornada["nome"],

                "data_inicio":
                    data_inicio_obj,

                "data_fim":
                    None
            },
            (
                "Jornada do funcionário "
                f"'{funcionario['nome']}' alterada "
                f"de '{jornada_atual['jornada_nome']}' "
                f"para '{nova_jornada['nome']}'."
            )
        )

        # ====================================================
        # COMMIT ÚNICO
        # ====================================================

        conexao.commit()

        return (
            True,
            (
                "Jornada alterada com sucesso."
            )
        )

    except Exception as erro:

        if conexao:

            conexao.rollback()

        print(
            "Erro ao trocar vínculo de jornada: "
            f"{erro}"
        )

        return (
            False,
            "Não foi possível alterar a jornada."
        )

    finally:

        fechar_recursos(
            conexao,
            cursor
        )
