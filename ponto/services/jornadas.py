# -*- coding: utf-8 -*-
"""Consultas e mutacoes de jornadas e seus dias."""

from datetime import datetime, time, timedelta
from flask import session
from ponto.auditoria import registrar_auditoria_transacional
from ponto.calculos import formatar_minutos
from ponto.db import fechar_recursos, get_connection
from ponto.relogio import obter_horario_oficial


def _para_hora(valor):
    """Converte um horário vindo do banco em `datetime.time`.

    Aceita `time` (PostgreSQL), `timedelta` (MySQL) e texto "HH:MM".
    """

    if isinstance(valor, time):

        return valor

    if isinstance(valor, timedelta):

        total_segundos = (
            int(valor.total_seconds())
            % (24 * 3600)
        )

        return time(
            total_segundos // 3600,
            (total_segundos % 3600) // 60,
            total_segundos % 60
        )

    texto = str(valor).strip()

    for formato in ("%H:%M:%S", "%H:%M"):

        try:

            return datetime.strptime(
                texto,
                formato
            ).time()

        except ValueError:

            continue

    raise ValueError(
        f"Horário inválido: {valor}"
    )


def obter_jornada_atual(
    usuario_id,
    agora=None
):

    if agora is None:

        agora = obter_horario_oficial()

    data_referencia = agora.date()
    dia_semana = agora.isoweekday()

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
                j.nome,
                j.descricao,
                j.carga_diaria_minutos,
                uj.data_inicio,
                uj.data_fim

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
                usuario_id,
                data_referencia,
                data_referencia
            )
        )

        jornada = cursor.fetchone()

        if not jornada:

            print(
                "Nenhuma jornada ativa "
                "encontrada para o usuário."
            )

            return None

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
                jornada["id"],
                dia_semana
            )
        )

        dia = cursor.fetchone()

        if not dia:

            print(
                "Nenhum horário encontrado "
                f"para a jornada "
                f"{jornada['id']} "
                f"no dia {dia_semana}."
            )

            return None

        jornada.update(
            dia
        )

        return jornada

    except Exception as erro:

        print(
            f"Erro ao buscar jornada atual: {erro}"
        )

        return None

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def obter_jornada_completa(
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
                j.nome,
                j.descricao,
                j.carga_diaria_minutos,
                uj.data_inicio,
                uj.data_fim

            FROM usuario_jornadas uj

            INNER JOIN jornadas j
                ON j.id = uj.jornada_id

            WHERE uj.usuario_id = %s

              AND uj.data_inicio <= CURRENT_DATE

              AND (
                    uj.data_fim IS NULL
                    OR uj.data_fim >= CURRENT_DATE
                  )

              AND j.ativo = 1

            ORDER BY uj.data_inicio DESC

            LIMIT 1
            """,
            (
                usuario_id,
            )
        )

        jornada = cursor.fetchone()

        if not jornada:

            return None

        cursor.execute(
            """
            SELECT
                id,
                dia_semana,
                hora_entrada,
                hora_saida,
                inicio_intervalo,
                fim_intervalo,
                ativo

            FROM jornada_dias

            WHERE jornada_id = %s
              AND ativo = 1

            ORDER BY dia_semana
            """,
            (
                jornada["id"],
            )
        )

        dias = cursor.fetchall()

        nomes_dias = {

            1: "Segunda-feira",
            2: "Terça-feira",
            3: "Quarta-feira",
            4: "Quinta-feira",
            5: "Sexta-feira",
            6: "Sábado",
            7: "Domingo"
        }

        for dia in dias:

            dia[
                "nome_dia"
            ] = nomes_dias.get(
                dia["dia_semana"],
                str(
                    dia["dia_semana"]
                )
            )

        jornada["dias"] = dias

        jornada[
            "carga_formatada"
        ] = formatar_minutos(
            jornada[
                "carga_diaria_minutos"
            ]
        )

        return jornada

    except Exception as erro:

        print(
            f"Erro ao buscar jornada completa: {erro}"
        )

        return None

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def obter_jornadas():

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
                descricao,
                carga_diaria_minutos,
                ativo,
                criado_em,
                atualizado_em

            FROM jornadas

            ORDER BY nome ASC
            """
        )

        jornadas = cursor.fetchall()

        for jornada in jornadas:

            jornada[
                "carga_formatada"
            ] = formatar_minutos(
                jornada[
                    "carga_diaria_minutos"
                ]
            )

        return jornadas

    except Exception as erro:

        print(
            f"Erro ao buscar jornadas: {erro}"
        )

        return []

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def _validar_nova_jornada(
    nome,
    descricao,
    carga_diaria,
    dados_dias
):
    """Valida e normaliza os dados de uma nova jornada.

    Devolve (True, dados_normalizados) ou (False, mensagem_de_erro).
    """

    nome = (
        nome or ""
    ).strip()

    descricao = (
        descricao or ""
    ).strip()

    if not nome:

        return (
            False,
            "Informe o nome da jornada."
        )

    if not carga_diaria:

        return (
            False,
            "Informe a carga diária."
        )

    try:

        carga_horas = float(
            carga_diaria
        )

    except (
        ValueError,
        TypeError
    ):

        return (
            False,
            "A carga diária deve ser um número válido."
        )

    # ====================================================
    # VALIDAÇÃO DA CARGA DIÁRIA
    # ====================================================

    if carga_horas < 0.5:

        return (
            False,
            "A carga diária deve ser de pelo menos 0,5 hora."
        )

    if carga_horas > 24:

        return (
            False,
            "A carga diária não pode ultrapassar 24 horas."
        )

    carga_minutos = int(
        carga_horas * 60
    )

    if carga_minutos <= 0:

        return (
            False,
            "A carga diária deve ser maior que zero."
        )

    # ====================================================
    # DIAS DA JORNADA
    # ====================================================

    if not dados_dias:

        return (
            False,
            "Ative pelo menos um dia da jornada."
        )

    # ====================================================
    # VALIDAÇÃO DOS DIAS E HORÁRIOS
    # ====================================================

    dias_validos = set()

    for dia in dados_dias:

        dia_semana = dia.get(
            "dia_semana"
        )

        hora_entrada = (
            dia.get(
                "hora_entrada",
                ""
            )
            or ""
        ).strip()

        hora_saida = (
            dia.get(
                "hora_saida",
                ""
            )
            or ""
        ).strip()

        inicio_intervalo = (
            dia.get(
                "inicio_intervalo",
                ""
            )
            or ""
        ).strip()

        fim_intervalo = (
            dia.get(
                "fim_intervalo",
                ""
            )
            or ""
        ).strip()

        # -----------------------------------------------
        # Dia da semana
        # -----------------------------------------------

        if dia_semana not in range(1, 8):

            return (
                False,
                "Dia da semana inválido."
            )

        if dia_semana in dias_validos:

            return (
                False,
                "O mesmo dia da semana foi informado mais de uma vez."
            )

        dias_validos.add(
            dia_semana
        )

        # -----------------------------------------------
        # Entrada e saída
        # -----------------------------------------------

        if (
            not hora_entrada
            or not hora_saida
        ):

            return (
                False,
                (
                    "Informe entrada e saída "
                    f"para o dia {dia_semana}."
                )
            )

        try:

            entrada = datetime.strptime(
                hora_entrada,
                "%H:%M"
            ).time()

            saida = datetime.strptime(
                hora_saida,
                "%H:%M"
            ).time()

        except ValueError:

            return (
                False,
                (
                    "Informe horários válidos "
                    f"para o dia {dia_semana}."
                )
            )

        # -----------------------------------------------
        # Intervalo
        # -----------------------------------------------

        if (
            (
                inicio_intervalo
                and not fim_intervalo
            )
            or
            (
                fim_intervalo
                and not inicio_intervalo
            )
        ):

            return (
                False,
                (
                    "Informe os dois horários do intervalo "
                    f"para o dia {dia_semana}."
                )
            )

        inicio = None
        fim = None

        if inicio_intervalo and fim_intervalo:

            try:

                inicio = datetime.strptime(
                    inicio_intervalo,
                    "%H:%M"
                ).time()

                fim = datetime.strptime(
                    fim_intervalo,
                    "%H:%M"
                ).time()

            except ValueError:

                return (
                    False,
                    (
                        "Informe horários válidos para "
                        f"o intervalo do dia {dia_semana}."
                    )
                )

        # -----------------------------------------------
        # Ordem cronológica
        # -----------------------------------------------

        if entrada >= saida:

            return (
                False,
                (
                    "A hora de entrada deve ser anterior "
                    f"à hora de saída no dia {dia_semana}."
                )
            )

        if inicio is not None and fim is not None:

            if inicio <= entrada:

                return (
                    False,
                    (
                        "O início do intervalo deve ocorrer "
                        f"depois da entrada no dia {dia_semana}."
                    )
                )

            if fim <= inicio:

                return (
                    False,
                    (
                        "O fim do intervalo deve ocorrer "
                        f"depois do início do intervalo "
                        f"no dia {dia_semana}."
                    )
                )

            if fim >= saida:

                return (
                    False,
                    (
                        "O fim do intervalo deve ocorrer "
                        f"antes da saída no dia {dia_semana}."
                    )
                )

    return (
        True,
        {
            "nome":
                nome,

            "descricao":
                descricao,

            "carga_minutos":
                carga_minutos,

            "dados_dias":
                dados_dias
        }
    )


def criar_jornada_banco(
    nome,
    descricao,
    carga_diaria,
    dados_dias
):

    conexao = None
    cursor = None

    try:

        valido, resultado = _validar_nova_jornada(
            nome,
            descricao,
            carga_diaria,
            dados_dias
        )

        if not valido:

            return (
                False,
                resultado
            )

        nome = resultado["nome"]

        descricao = resultado["descricao"]

        carga_minutos = resultado["carga_minutos"]

        dados_dias = resultado["dados_dias"]


        # ====================================================
        # CRIAÇÃO DA JORNADA
        # ====================================================

        conexao = get_connection()

        cursor = conexao.cursor()

        cursor.execute(
            """
            INSERT INTO jornadas (
                nome,
                descricao,
                carga_diaria_minutos,
                ativo
            )
            VALUES (
                %s,
                %s,
                %s,
                1
            )
            RETURNING id
            """,
            (
                nome,
                descricao
                if descricao
                else None,
                carga_minutos
            )
        )

        jornada_id = (
            cursor.fetchone()[0]
        )

        # ====================================================
        # CRIAÇÃO DOS HORÁRIOS
        # ====================================================

        for dia in dados_dias:

            cursor.execute(
                """
                INSERT INTO jornada_dias (
                    jornada_id,
                    dia_semana,
                    hora_entrada,
                    hora_saida,
                    inicio_intervalo,
                    fim_intervalo,
                    ativo
                )
                VALUES (
                    %s,
                    %s,
                    %s,
                    %s,
                    %s,
                    %s,
                    1
                )
                """,
                (
                    jornada_id,
                    dia["dia_semana"],
                    dia["hora_entrada"],
                    dia["hora_saida"],
                    dia["inicio_intervalo"]
                    if dia["inicio_intervalo"]
                    else None,
                    dia["fim_intervalo"]
                    if dia["fim_intervalo"]
                    else None
                )
            )

        # ====================================================
        # AUDITORIA
        # ====================================================

        registrar_auditoria_transacional(
            cursor,
            session.get(
                "usuario_id"
            ),
            "INSERT",
            "jornadas",
            jornada_id,
            None,
            {
                "nome":
                    nome,

                "descricao":
                    descricao,

                "carga_diaria_minutos":
                    carga_minutos,

                "dias":
                    dados_dias
            },
            "Nova jornada criada pelo administrador."
        )

        # ====================================================
        # COMMIT ÚNICO
        # ====================================================

        conexao.commit()

        return (
            True,
            "Jornada criada com sucesso."
        )

    except Exception as erro:

        if conexao:

            conexao.rollback()

        print(
            f"Erro ao criar jornada: {erro}"
        )

        return (
            False,
            "Não foi possível criar a jornada."
        )

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def duplicar_jornada_banco(
    jornada_id,
    novo_nome,
    nova_descricao
):

    conexao = None
    cursor = None

    try:

        novo_nome = (
            novo_nome or ""
        ).strip()

        nova_descricao = (
            nova_descricao or ""
        ).strip()

        if not novo_nome:

            return (
                False,
                "Informe o nome da nova jornada."
            )

        conexao = get_connection()

        cursor = conexao.cursor(
            dictionary=True
        )

        # ====================================================
        # JORNADA ORIGINAL
        # ====================================================

        cursor.execute(
            """
            SELECT
                id,
                nome,
                descricao,
                carga_diaria_minutos,
                ativo

            FROM jornadas

            WHERE id = %s

            LIMIT 1
            """,
            (
                jornada_id,
            )
        )

        jornada_original = (
            cursor.fetchone()
        )

        if not jornada_original:

            return (
                False,
                "Jornada original não encontrada."
            )

        # ====================================================
        # HORÁRIOS DA JORNADA ORIGINAL
        # ====================================================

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

            ORDER BY dia_semana
            """,
            (
                jornada_id,
            )
        )

        dias = cursor.fetchall()

        if not dias:

            return (
                False,
                (
                    "A jornada original não possui "
                    "horários configurados."
                )
            )

        # ====================================================
        # VALIDAÇÃO DOS DIAS
        # ====================================================

        dias_encontrados = set()

        for dia in dias:

            dia_semana = dia[
                "dia_semana"
            ]

            hora_entrada = (
                dia["hora_entrada"]
                or ""
            )

            hora_saida = (
                dia["hora_saida"]
                or ""
            )

            inicio_intervalo = (
                dia["inicio_intervalo"]
                or ""
            )

            fim_intervalo = (
                dia["fim_intervalo"]
                or ""
            )

            if dia_semana not in range(1, 8):

                return (
                    False,
                    (
                        "A jornada original possui "
                        "um dia da semana inválido."
                    )
                )

            if dia_semana in dias_encontrados:

                return (
                    False,
                    (
                        "A jornada original possui "
                        "dias duplicados."
                    )
                )

            dias_encontrados.add(
                dia_semana
            )

            if not hora_entrada or not hora_saida:

                return (
                    False,
                    (
                        "A jornada original possui "
                        "um dia sem entrada ou saída."
                    )
                )

            try:

                entrada = _para_hora(
                    hora_entrada
                )

                saida = _para_hora(
                    hora_saida
                )

            except ValueError:

                return (
                    False,
                    "A jornada original possui horários inválidos."
                )

            if (
                (
                    inicio_intervalo
                    and not fim_intervalo
                )
                or
                (
                    fim_intervalo
                    and not inicio_intervalo
                )
            ):

                return (
                    False,
                    (
                        "A jornada original possui "
                        "um intervalo incompleto."
                    )
                )

            inicio = None
            fim = None

            if inicio_intervalo and fim_intervalo:

                try:

                    inicio = _para_hora(
                        inicio_intervalo
                    )

                    fim = _para_hora(
                        fim_intervalo
                    )

                except ValueError:

                    return (
                        False,
                        (
                            "A jornada original possui "
                            "horários de intervalo inválidos."
                        )
                    )

            if entrada >= saida:

                return (
                    False,
                    (
                        "A jornada original possui "
                        "entrada posterior ou igual à saída."
                    )
                )

            if inicio is not None and fim is not None:

                if inicio <= entrada:

                    return (
                        False,
                        (
                            "A jornada original possui "
                            "início de intervalo inválido."
                        )
                    )

                if fim <= inicio:

                    return (
                        False,
                        (
                            "A jornada original possui "
                            "fim de intervalo inválido."
                        )
                    )

                if fim >= saida:

                    return (
                        False,
                        (
                            "A jornada original possui "
                            "fim de intervalo posterior "
                            "ou igual à saída."
                        )
                    )

        # ====================================================
        # CRIA NOVA JORNADA
        # ====================================================

        cursor.execute(
            """
            INSERT INTO jornadas (
                nome,
                descricao,
                carga_diaria_minutos,
                ativo
            )

            VALUES (
                %s,
                %s,
                %s,
                1
            )
            RETURNING id
            """,
            (
                novo_nome,
                nova_descricao
                if nova_descricao
                else None,
                jornada_original[
                    "carga_diaria_minutos"
                ]
            )
        )

        nova_jornada_id = (
            cursor.fetchone()[0]
        )

        # ====================================================
        # COPIA OS HORÁRIOS
        # ====================================================

        for dia in dias:

            cursor.execute(
                """
                INSERT INTO jornada_dias (
                    jornada_id,
                    dia_semana,
                    hora_entrada,
                    hora_saida,
                    inicio_intervalo,
                    fim_intervalo,
                    ativo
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
                    nova_jornada_id,
                    dia["dia_semana"],
                    dia["hora_entrada"],
                    dia["hora_saida"],
                    dia["inicio_intervalo"],
                    dia["fim_intervalo"],
                    dia["ativo"]
                )
            )

        # ====================================================
        # AUDITORIA NA MESMA TRANSAÇÃO
        # ====================================================

        registrar_auditoria_transacional(
            cursor,
            session.get(
                "usuario_id"
            ),
            "INSERT",
            "jornadas",
            nova_jornada_id,
            None,
            {
                "jornada_original_id":
                    jornada_id,

                "nome":
                    novo_nome,

                "descricao":
                    nova_descricao,

                "carga_diaria_minutos":
                    jornada_original[
                        "carga_diaria_minutos"
                    ],

                "dias":
                    dias
            },
            (
                "Nova jornada criada "
                f"a partir da jornada "
                f"'{jornada_original['nome']}'."
            )
        )

        # ====================================================
        # COMMIT ÚNICO
        # ====================================================

        conexao.commit()

        return (
            True,
            "Jornada duplicada com sucesso."
        )

    except Exception as erro:

        if conexao:

            conexao.rollback()

        print(
            f"Erro ao duplicar jornada: {erro}"
        )

        return (
            False,
            "Não foi possível duplicar a jornada."
        )

    finally:

        fechar_recursos(
            conexao,
            cursor
        )
