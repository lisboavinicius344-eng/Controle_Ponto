# -*- coding: utf-8 -*-
"""Horario oficial com cache e fallback."""

from datetime import datetime, timedelta
from urllib.request import Request, urlopen
import json, time, logging

HORARIO_OFICIAL_URL = "https://timeapi.io/api/Time/current/zone?timeZone=America/Bahia"
CACHE_SECONDS = 30
_cache = {"instante": None, "monotonic": None}
logger = logging.getLogger(__name__)


def obter_horario_oficial():
    """Obtém horário oficial com fallback para horário local."""
    t = time.monotonic()
    ic = _cache["instante"]
    mc = _cache["monotonic"]
    if ic is not None and mc is not None:
        d = t - mc
        if 0 <= d <= CACHE_SECONDS:
            return ic + timedelta(seconds=d)
    try:
        with urlopen(Request(HORARIO_OFICIAL_URL, headers={"Accept": "application/json"}, method="GET"), timeout=5) as r:
            if r.status != 200:
                logger.warning(f"API status {r.status}. Fallback.")
                return obter_horario_local()
            d = json.loads(r.read().decode())
            dt = datetime(int(d["year"]), int(d["month"]), int(d["day"]), int(d["hour"]), int(d["minute"]), int(d.get("seconds", 0)), int(d.get("milliSeconds", 0)) * 1000)
    except Exception as e:
        logger.warning(f"Erro API: {e}. Fallback.")
        return obter_horario_local()
    _cache["instante"] = dt
    _cache["monotonic"] = time.monotonic()
    return dt


def obter_horario_local():
    return datetime.now()
