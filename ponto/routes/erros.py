# -*- coding: utf-8 -*-
"""Handlers de erro da aplicacao."""


from flask import Blueprint
from flask import flash, redirect, session, url_for

bp = Blueprint("erros", __name__)

@bp.app_errorhandler(404)
def pagina_nao_encontrada(
    erro
):

    if "usuario_id" in session:

        tipo = session.get(
            "usuario_tipo"
        )

        if tipo == "funcionario":

            return redirect(
                url_for("funcionario.dashboard_funcionario"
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


@bp.app_errorhandler(403)
def requisicao_negada(erro):

    flash(
        (
            "A solicitação foi rejeitada por motivos "
            "de segurança. Recarregue a página e tente novamente."
        ),
        "danger"
    )

    if "usuario_id" in session:

        return redirect(
            url_for("auth.dashboard")
        )

    return redirect(
        url_for("auth.login")
    )
