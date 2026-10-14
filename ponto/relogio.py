# -*- coding: utf-8 -*-
"""Horario oficial (fonte externa) com cache em memoria."""

from datetime import datetime
from datetime import timedelta
from urllib.request import Request, urlopen
import json
import time as time_module

HORARIO_OFICIAL_URL = (
    "https://timeapi.io/api/Time/current/zone"
    "?timeZone=America/Bahia"
)


HORARIO_OFICIAL_CACHE_SEGUNDOS = 30


_horario_oficial_cache = {
    "instante": None,
    "monotonic": None
}


def obter_horario_oficial():

    agora_monotonic = time_module.monotonic()

    instante_cache = _horario_oficial_cache[
        "instante"
    ]

    monotonic_cache = _horario_oficial_cache[
        "monotonic"
    ]

    if (
        instante_cache is not None
        and monotonic_cache is not None
    ):

        decorrido = (
            agora_monotonic
            - monotonic_cache
        )

        if (
            decorrido >= 0
            and decorrido <= HORARIO_OFICIAL_CACHE_SEGUNDOS
        ):

            return instante_cache + timedelta(
                seconds=decorrido
            )

    requisicao = Request(
        HORARIO_OFICIAL_URL,
        headers={
            "Accept": "application/json",
            "User-Agent": "PontoMiro/1.0"
        },
        method="GET"
    )

    with urlopen(
        requisicao,
        timeout=5
    ) as resposta:

        if resposta.status != 200:

            raise RuntimeError(
                "Serviço de horário oficial indisponível."
            )

        dados = json.loads(
            resposta.read().decode("utf-8")
        )

    try:

        instante_oficial = datetime(
            int(dados["year"]),
            int(dados["month"]),
            int(dados["day"]),
            int(dados["hour"]),
            int(dados["minute"]),
            int(dados.get("seconds", 0)),
            int(dados.get("milliSeconds", 0)) * 1000
        )

    except (
        KeyError,
        TypeError,
        ValueError
    ) as erro:

        raise RuntimeError(
            "Resposta de horário oficial inválida."
        ) from erro

    instante_monotonic = time_module.monotonic()

    _horario_oficial_cache[
        "instante"
    ] = instante_oficial

    _horario_oficial_cache[
        "monotonic"
    ] = instante_monotonic

    return instante_oficial
