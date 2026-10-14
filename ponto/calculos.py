# -*- coding: utf-8 -*-
"""Funcoes puras de formatacao e calculo de jornada, CPF e e-mail."""

import re
from ponto.relogio import obter_horario_oficial

def formatar_minutos(minutos):

    if minutos is None:

        minutos = 0

    sinal = ""

    if minutos < 0:

        sinal = "-"

    minutos = abs(
        int(minutos)
    )

    horas = minutos // 60

    restantes = minutos % 60

    return (
        f"{sinal}"
        f"{horas}h "
        f"{restantes:02d}min"
    )


def calcular_saldo(
    minutos_trabalhados,
    carga_prevista
):

    return (
        minutos_trabalhados
        - carga_prevista
    )


def formatar_tipo_registro(
    tipo
):

    nomes = {

        "entrada":
            "Entrada",

        "inicio_intervalo":
            "Início do intervalo",

        "fim_intervalo":
            "Fim do intervalo",

        "saida":
            "Saída"
    }

    return nomes.get(
        tipo,
        tipo
    )


def obter_proxima_acao(
    registros
):

    if not registros:

        return "Entrada"

    tipos = [
        registro["tipo"]
        for registro in registros
    ]

    if "saida" in tipos:

        return "Jornada encerrada"

    ultimo_tipo = tipos[-1]

    if ultimo_tipo == "entrada":

        return "Início do intervalo"

    if ultimo_tipo == "inicio_intervalo":

        return "Fim do intervalo"

    if ultimo_tipo == "fim_intervalo":

        return "Saída"

    return "Entrada"


def calcular_horas_trabalhadas(
    registros,
    agora=None
):

    entrada = None
    inicio_intervalo = None
    fim_intervalo = None
    saida = None

    for registro in registros:

        tipo = registro["tipo"]

        horario = registro[
            "registrado_em"
        ]

        if tipo == "entrada":

            entrada = horario

        elif tipo == "inicio_intervalo":

            inicio_intervalo = horario

        elif tipo == "fim_intervalo":

            fim_intervalo = horario

        elif tipo == "saida":

            saida = horario

    if agora is None:

        agora = obter_horario_oficial()

    minutos_trabalhados = 0

    data_referencia = None

    if registros:

        data_referencia = (
            registros[0][
                "registrado_em"
            ].date()
        )

    eh_hoje = (
        data_referencia is not None
        and data_referencia == agora.date()
    )

    # ========================================================
    # PRIMEIRO PERÍODO
    # ========================================================

    if entrada:

        fim_primeiro_periodo = (
            inicio_intervalo
        )

        if (
            fim_primeiro_periodo
            is None
            and eh_hoje
        ):

            fim_primeiro_periodo = (
                agora
            )

        if fim_primeiro_periodo:

            diferenca = (
                fim_primeiro_periodo
                - entrada
            )

            minutos = int(
                diferenca.total_seconds()
                / 60
            )

            minutos_trabalhados += max(
                0,
                minutos
            )

    # ========================================================
    # SEGUNDO PERÍODO
    # ========================================================

    if fim_intervalo:

        fim_segundo_periodo = (
            saida
        )

        if (
            fim_segundo_periodo
            is None
            and eh_hoje
        ):

            fim_segundo_periodo = (
                agora
            )

        if fim_segundo_periodo:

            diferenca = (
                fim_segundo_periodo
                - fim_intervalo
            )

            minutos = int(
                diferenca.total_seconds()
                / 60
            )

            minutos_trabalhados += max(
                0,
                minutos
            )

    return minutos_trabalhados


def obter_carga_prevista(
    jornada
):

    if not jornada:

        return 0

    return jornada.get(
        "carga_diaria_minutos",
        0
    )


def normalizar_cpf(cpf):

    return re.sub(
        r"\D",
        "",
        cpf or ""
    )


def validar_cpf(cpf):

    cpf = normalizar_cpf(cpf)

    if len(cpf) != 11:
        return False

    if cpf == cpf[0] * 11:
        return False

    soma = sum(
        int(cpf[indice]) * (10 - indice)
        for indice in range(9)
    )

    resto = soma % 11
    digito_1 = 0 if resto < 2 else 11 - resto

    if int(cpf[9]) != digito_1:
        return False

    soma = sum(
        int(cpf[indice]) * (11 - indice)
        for indice in range(10)
    )

    resto = soma % 11
    digito_2 = 0 if resto < 2 else 11 - resto

    return int(cpf[10]) == digito_2


def email_valido(email):

    return bool(
        re.fullmatch(
            r"[^@\s]+@[^@\s]+\.[^@\s]+",
            email or ""
        )
    )
