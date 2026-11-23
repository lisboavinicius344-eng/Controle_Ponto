# -*- coding: utf-8 -*-
"""CSRF, sessao, rate limiting de login e decoradores de permissao."""

from functools import wraps
import hmac
import secrets
import time as time_module
from flask import abort, flash, redirect, request, session, url_for
from werkzeug.security import generate_password_hash, check_password_hash
from ponto.config import MASTER_EMAIL, MASTER_NOME, MASTER_SENHA
from ponto.db import fechar_recursos, get_connection
from ponto.logging import logger as sistema_logger

LOGIN_MAX_TENTATIVAS_IP = 10


LOGIN_MAX_TENTATIVAS_EMAIL = 5


LOGIN_JANELA_SEGUNDOS = 15 * 60


_tentativas_login_ip = {}


_tentativas_login_email = {}


def obter_token_csrf():
    token = session.get("_csrf_token")

    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token

    return token


def csrf_protected(func):

    @wraps(func)
    def wrapper(*args, **kwargs):

        if request.method != "POST":
            return func(
                *args,
                **kwargs
            )

        token_enviado = (
            request.form.get(
                "csrf_token",
                ""
            )
        )

        token_sessao = (
            session.get(
                "_csrf_token",
                ""
            )
        )

        if (
            not token_enviado
            or not token_sessao
            or not hmac.compare_digest(
                token_enviado,
                token_sessao
            )
        ):

            abort(403)

        return func(
            *args,
            **kwargs
        )

    return wrapper


def disponibilizar_csrf():

    return {
        "csrf_token":
            obter_token_csrf()
    }


def login_required(func):

    @wraps(func)
    def wrapper(*args, **kwargs):

        if "usuario_id" not in session:

            flash(
                "Faça login para continuar.",
                "warning"
            )

            return redirect(
                url_for("auth.login")
            )

        if not validar_sessao_usuario():

            session.clear()

            flash(
                "Sua sessão foi encerrada. "
                "Faça login novamente.",
                "warning"
            )

            return redirect(
                url_for("auth.login")
            )

        return func(
            *args,
            **kwargs
        )

    return wrapper


def autenticar_master(email, senha):
    """Valida o usuario master definido no ambiente.

    O master nao existe no banco: ele autentica apenas com as
    credenciais MASTER_EMAIL/MASTER_SENHA e pode criar os novos
    usuarios pelo painel administrativo.
    """

    if not MASTER_EMAIL or not MASTER_SENHA:
        return False

    email = (email or "").strip().lower()

    senha = senha or ""

    return (
        hmac.compare_digest(email, MASTER_EMAIL)
        and hmac.compare_digest(senha, MASTER_SENHA)
    )


def validar_sessao_usuario():

    if session.get("usuario_master"):

        session["usuario_nome"] = MASTER_NOME

        session["usuario_email"] = MASTER_EMAIL

        session["usuario_tipo"] = "admin"

        return True

    usuario_id = session.get(
        "usuario_id"
    )

    if not usuario_id:
        return False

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

        usuario = cursor.fetchone()

        if not usuario:
            return False

        if not usuario["ativo"]:
            return False

        session[
            "usuario_nome"
        ] = usuario["nome"]

        session[
            "usuario_email"
        ] = usuario["email"]

        session[
            "usuario_tipo"
        ] = usuario["tipo"]

        return True

    except Exception as erro:
        sistema_logger.error(f"Erro ao validar sessão: {erro}")
        return False

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def limpar_tentativas_expiradas(
    registros,
    agora
):

    expiracao = (
        agora
        - LOGIN_JANELA_SEGUNDOS
    )

    for chave in list(
        registros.keys()
    ):

        registros[chave] = [
            instante
            for instante
            in registros[chave]
            if instante > expiracao
        ]

        if not registros[chave]:

            del registros[chave]


def login_bloqueado(
    ip,
    email
):

    agora = time_module.monotonic()

    limpar_tentativas_expiradas(
        _tentativas_login_ip,
        agora
    )

    limpar_tentativas_expiradas(
        _tentativas_login_email,
        agora
    )

    tentativas_ip = (
        len(
            _tentativas_login_ip.get(
                ip,
                []
            )
        )
    )

    tentativas_email = (
        len(
            _tentativas_login_email.get(
                email,
                []
            )
        )
    )

    return (
        tentativas_ip
        >= LOGIN_MAX_TENTATIVAS_IP
        or
        tentativas_email
        >= LOGIN_MAX_TENTATIVAS_EMAIL
    )


def registrar_tentativa_login(
    ip,
    email
):

    agora = time_module.monotonic()

    _tentativas_login_ip.setdefault(
        ip,
        []
    ).append(
        agora
    )

    _tentativas_login_email.setdefault(
        email,
        []
    ).append(
        agora
    )


def limpar_tentativas_login(
    ip,
    email
):

    _tentativas_login_ip.pop(
        ip,
        None
    )

    _tentativas_login_email.pop(
        email,
        None
    )


def role_required(*roles):

    def decorator(func):

        @wraps(func)
        def wrapper(*args, **kwargs):

            if "usuario_id" not in session:

                flash(
                    "Faça login para continuar.",
                    "warning"
                )

                return redirect(
                    url_for("auth.login")
                )

            if session.get(
                "usuario_tipo"
            ) not in roles:

                flash(
                    "Você não possui permissão para acessar esta página.",
                    "danger"
                )

                tipo = session.get(
                    "usuario_tipo"
                )

                if tipo == "funcionario":

                    return redirect(
                        url_for("estagiario.dashboard_estagiario"
                        )
                    )

                if tipo == "responsavel":

                    return redirect(
                        url_for("responsavel.dashboard_responsavel"
                        )
                    )

                if tipo == "admin":

                    return redirect(
                        url_for("admin_usuarios.dashboard_admin"
                        )
                    )

                return redirect(
                    url_for("auth.login")
                )

            return func(*args, **kwargs)

        return wrapper

    return decorator
