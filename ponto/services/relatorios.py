# -*- coding: utf-8 -*-
"""Relatorio consolidado de funcionario."""

from datetime import timedelta
from ponto.calculos import formatar_minutos
from ponto.db import fechar_recursos, get_connection

def obter_relatorio_funcionario(
    funcionario_id,
    data_inicio,
    data_fim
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
                email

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

        cursor.execute(
            """
            SELECT
                id,
                tipo,
                registrado_em,
                observacao

            FROM registros_ponto

            WHERE usuario_id = %s

              AND DATE(registrado_em)
                  BETWEEN %s AND %s

            ORDER BY registrado_em ASC
            """,
            (
                funcionario_id,
                data_inicio,
                data_fim
            )
        )

        registros = cursor.fetchall()

        registros_por_data = {}

        for registro in registros:

            data_registro = (
                registro[
                    "registrado_em"
                ].date()
            )

            if (
                data_registro
                not in registros_por_data
            ):

                registros_por_data[
                    data_registro
                ] = []

            registros_por_data[
                data_registro
            ].append(
                registro
            )

        dias = []

        total_carga = 0

        total_trabalhado = 0

        total_dias_previstos = 0

        data_atual = data_inicio

        while data_atual <= data_fim:

            cursor.execute(
                """
                SELECT
                    uj.id AS usuario_jornada_id,
                    uj.jornada_id,
                    uj.data_inicio,
                    uj.data_fim,

                    j.nome AS jornada_nome,
                    j.carga_diaria_minutos

                FROM usuario_jornadas uj

                INNER JOIN jornadas j
                    ON j.id = uj.jornada_id

                WHERE uj.usuario_id = %s

                  AND uj.data_inicio <= %s

                  AND (
                        uj.data_fim IS NULL
                        OR uj.data_fim >= %s
                      )

                  AND j.ativo = 1

                ORDER BY uj.data_inicio DESC

                LIMIT 1
                """,
                (
                    funcionario_id,
                    data_atual,
                    data_atual
                )
            )

            jornada = cursor.fetchone()

            jornada_do_dia = None

            carga_prevista = 0

            if jornada:

                dia_semana = (
                    data_atual.isoweekday()
                )

                cursor.execute(
                    """
                    SELECT
                        dia_semana,
                        hora_entrada,
                        hora_saida,
                        inicio_intervalo,
                        fim_intervalo,
                        ativo

                    FROM jornada_dias

                    WHERE jornada_id = %s
                      AND dia_semana = %s
                      AND ativo = 1

                    LIMIT 1
                    """,
                    (
                        jornada[
                            "jornada_id"
                        ],
                        dia_semana
                    )
                )

                jornada_do_dia = (
                    cursor.fetchone()
                )

                if jornada_do_dia:

                    carga_prevista = (
                        jornada[
                            "carga_diaria_minutos"
                        ]
                    )

                    total_dias_previstos += 1

            registros_dia = (
                registros_por_data.get(
                    data_atual,
                    []
                )
            )

            entrada = None
            inicio_intervalo = None
            fim_intervalo = None
            saida = None

            entrada_datetime = None
            inicio_intervalo_datetime = None
            fim_intervalo_datetime = None
            saida_datetime = None

            for registro in registros_dia:

                tipo = registro["tipo"]

                horario = registro[
                    "registrado_em"
                ]

                horario_formatado = (
                    horario.strftime(
                        "%H:%M"
                    )
                )

                if tipo == "entrada":

                    entrada = (
                        horario_formatado
                    )

                    entrada_datetime = (
                        horario
                    )

                elif tipo == "inicio_intervalo":

                    inicio_intervalo = (
                        horario_formatado
                    )

                    inicio_intervalo_datetime = (
                        horario
                    )

                elif tipo == "fim_intervalo":

                    fim_intervalo = (
                        horario_formatado
                    )

                    fim_intervalo_datetime = (
                        horario
                    )

                elif tipo == "saida":

                    saida = (
                        horario_formatado
                    )

                    saida_datetime = (
                        horario
                    )

            minutos_trabalhados = 0

            if entrada_datetime:

                if inicio_intervalo_datetime:

                    fim_primeiro_periodo = (
                        inicio_intervalo_datetime
                    )

                elif saida_datetime:

                    fim_primeiro_periodo = (
                        saida_datetime
                    )

                else:

                    fim_primeiro_periodo = None

                if fim_primeiro_periodo:

                    diferenca = (
                        fim_primeiro_periodo
                        - entrada_datetime
                    )

                    minutos_trabalhados += max(
                        0,
                        int(
                            diferenca.total_seconds()
                            / 60
                        )
                    )

            if (
                fim_intervalo_datetime
                and saida_datetime
            ):

                diferenca = (
                    saida_datetime
                    - fim_intervalo_datetime
                )

                minutos_trabalhados += max(
                    0,
                    int(
                        diferenca.total_seconds()
                        / 60
                    )
                )

            saldo = (
                minutos_trabalhados
                - carga_prevista
            )

            total_carga += (
                carga_prevista
            )

            total_trabalhado += (
                minutos_trabalhados
            )

            dias.append(
                {
                    "data":
                        data_atual,

                    "data_formatada":
                        data_atual.strftime(
                            "%d/%m/%Y"
                        ),

                    "entrada":
                        entrada,

                    "inicio_intervalo":
                        inicio_intervalo,

                    "fim_intervalo":
                        fim_intervalo,

                    "saida":
                        saida,

                    "carga_prevista":
                        carga_prevista,

                    "carga_prevista_formatada":
                        formatar_minutos(
                            carga_prevista
                        ),

                    "horas_trabalhadas":
                        minutos_trabalhados,

                    "horas_trabalhadas_formatadas":
                        formatar_minutos(
                            minutos_trabalhados
                        ),

                    "saldo":
                        saldo,

                    "saldo_formatado":
                        formatar_minutos(
                            saldo
                        ),

                    "dia_previsto":
                        jornada_do_dia
                        is not None
                }
            )

            data_atual += timedelta(
                days=1
            )

        saldo_total = (
            total_trabalhado
            - total_carga
        )

        return {

            "funcionario":
                funcionario,

            "dias":
                dias,

            "total_dias":
                total_dias_previstos,

            "total_dias_periodo":
                len(dias),

            "carga_prevista":
                total_carga,

            "carga_prevista_formatada":
                formatar_minutos(
                    total_carga
                ),

            "horas_trabalhadas":
                total_trabalhado,

            "horas_trabalhadas_formatadas":
                formatar_minutos(
                    total_trabalhado
                ),

            "saldo_total":
                saldo_total,

            "saldo_formatado":
                formatar_minutos(
                    saldo_total
                )
        }

    except Exception as erro:

        print(
            f"Erro ao gerar relatório: {erro}"
        )

        return None

    finally:

        fechar_recursos(
            conexao,
            cursor
        )
