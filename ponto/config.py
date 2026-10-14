# -*- coding: utf-8 -*-
"""Configuracao da aplicacao lida do ambiente (.env).

Todas as variaveis sao definidas em `.env` (ver `.env.example`).
Nenhuma credencial fica hardcoded no codigo.
"""

import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")

FLASK_ENV = os.environ.get("FLASK_ENV", "production").strip().lower()

DEBUG = FLASK_ENV == "development"


def _obrigatorio(nome):
    valor = os.environ.get(nome, "").strip()

    if not valor:
        raise RuntimeError(
            f"A variavel de ambiente {nome} nao esta definida. "
            "Copie .env.example para .env e preencha os valores."
        )

    return valor


def _inteiro(nome, padrao):
    bruto = os.environ.get(nome, "").strip()

    if not bruto:
        return padrao

    try:
        return int(bruto)

    except ValueError as erro:
        raise RuntimeError(
            f"A variavel de ambiente {nome} deve ser um numero inteiro."
        ) from erro


def _booleano(nome, padrao):
    bruto = os.environ.get(nome, "").strip().lower()

    if not bruto:
        return padrao

    if bruto in ("1", "true", "yes", "on"):
        return True

    if bruto in ("0", "false", "no", "off"):
        return False

    raise RuntimeError(
        f"A variavel de ambiente {nome} deve ser verdadeiro ou falso."
    )


# -----------------------------------------------------------------
# SEGURANCA
# -----------------------------------------------------------------

if DEBUG:
    SECRET_KEY = (
        os.environ.get("SECRET_KEY", "").strip()
        or secrets.token_hex(32)
    )
else:
    SECRET_KEY = _obrigatorio("SECRET_KEY")

SESSION_COOKIE_SECURE = _booleano(
    "SESSION_COOKIE_SECURE",
    not DEBUG
)

SESSION_LIFETIME_DAYS = _inteiro(
    "SESSION_LIFETIME_DAYS",
    30
)

# A aplicacao roda atras do proxy reverso do EasyPanel (Traefik).
# Com TRUST_PROXY=1 o IP real do visitante e o esquema https sao lidos
# de X-Forwarded-For / X-Forwarded-Proto (afeta rate limiting de login,
# auditoria e cookies). Mantenha 0 quando NAO houver proxy na frente:
# senao qualquer cliente poderia forjar o proprio IP pelo cabecalho.
TRUST_PROXY = _booleano("TRUST_PROXY", False)

# -----------------------------------------------------------------
# BANCO DE DADOS (PostgreSQL)
# -----------------------------------------------------------------

DATABASE_URL = _obrigatorio("DATABASE_URL")

# -----------------------------------------------------------------
# USUARIO MASTER (cria os novos usuarios do sistema)
# -----------------------------------------------------------------

MASTER_EMAIL = (
    os.environ.get("MASTER_EMAIL", "").strip().lower()
)

MASTER_SENHA = (
    os.environ.get("MASTER_SENHA", "")
)

MASTER_NOME = (
    os.environ.get("MASTER_NOME", "Master").strip() or "Master"
)

if not DEBUG and (not MASTER_EMAIL or not MASTER_SENHA):
    raise RuntimeError(
        "As variaveis MASTER_EMAIL e MASTER_SENHA devem estar definidas "
        "em producao. Elas controlam o usuario master, responsavel por "
        "criar os novos usuarios."
    )

# -----------------------------------------------------------------
# E-MAIL (SMTP)
# -----------------------------------------------------------------

SMTP_HOST = os.environ.get("SMTP_HOST", "").strip()

SMTP_PORT = _inteiro("SMTP_PORT", 587)

SMTP_USUARIO = os.environ.get("SMTP_USUARIO", "").strip()

SMTP_SENHA = os.environ.get("SMTP_SENHA", "")

EMAIL_REMETENTE = (
    os.environ.get("EMAIL_REMETENTE", "").strip()
)

# -----------------------------------------------------------------
# PASTAS
# -----------------------------------------------------------------

INSTANCE_PATH = BASE_DIR / "instance"
