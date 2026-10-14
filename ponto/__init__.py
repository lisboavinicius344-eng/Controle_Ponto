# -*- coding: utf-8 -*-
"""Ponto Miro — aplicacao Flask (application factory)."""

from datetime import timedelta

from flask import Flask

import ponto.config as config


def create_app():
    """Cria e configura a aplicacao Flask."""

    app = Flask(
        __name__,
        template_folder=str(config.BASE_DIR / "templates"),
        static_folder=str(config.BASE_DIR / "static")
    )

    app.secret_key = config.SECRET_KEY

    if config.TRUST_PROXY:

        from werkzeug.middleware.proxy_fix import ProxyFix

        app.wsgi_app = ProxyFix(
            app.wsgi_app,
            x_for=1,
            x_proto=1,
            x_host=1,
            x_port=1
        )

    app.config["SESSION_COOKIE_HTTPONLY"] = True

    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

    app.config["SESSION_COOKIE_SECURE"] = (
        config.SESSION_COOKIE_SECURE
    )

    app.permanent_session_lifetime = timedelta(
        days=config.SESSION_LIFETIME_DAYS
    )

    from ponto.seguranca import disponibilizar_csrf

    app.context_processor(
        disponibilizar_csrf
    )

    from ponto.routes.auth import bp as bp_auth
    from ponto.routes.funcionario import bp as bp_funcionario
    from ponto.routes.responsavel import bp as bp_responsavel
    from ponto.routes.admin_usuarios import bp as bp_admin_usuarios
    from ponto.routes.admin_jornadas import bp as bp_admin_jornadas
    from ponto.routes.admin_vinculos_jornada import (
        bp as bp_admin_vinculos_jornada
    )
    from ponto.routes.admin_vinculos import bp as bp_admin_vinculos
    from ponto.routes.admin_importacao import bp as bp_admin_importacao
    from ponto.routes.admin_auditoria import bp as bp_admin_auditoria
    from ponto.routes.admin_relatorios import bp as bp_admin_relatorios
    from ponto.routes.erros import bp as bp_erros

    for blueprint in (
        bp_auth,
        bp_funcionario,
        bp_responsavel,
        bp_admin_usuarios,
        bp_admin_jornadas,
        bp_admin_vinculos_jornada,
        bp_admin_vinculos,
        bp_admin_importacao,
        bp_admin_auditoria,
        bp_admin_relatorios,
        bp_erros,
    ):

        app.register_blueprint(blueprint)

    return app


app = create_app()
