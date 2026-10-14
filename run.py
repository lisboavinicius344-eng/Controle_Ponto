# -*- coding: utf-8 -*-
"""Ponto de entrada da aplicacao.

Uso local:     python run.py
Producao:      gunicorn -w 2 -b 0.0.0.0:8000 run:app
Inicializar:   python scripts/init_db.py
"""

import os

from ponto import app  # noqa: F401 (alvo do gunicorn: run:app)
import ponto.config as config


if __name__ == "__main__":

    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "5000")),
        debug=config.DEBUG
    )
