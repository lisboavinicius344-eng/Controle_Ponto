# -*- coding: utf-8 -*-
"""Rota de auditoria."""


from flask import Blueprint
from flask import render_template, request, session
from ponto.auditoria import obter_auditoria
from ponto.seguranca import login_required, role_required

bp = Blueprint("admin_auditoria", __name__)

@bp.route(
    "/admin/auditoria"
)
@login_required
@role_required("admin")
def auditoria_admin():

    filtro_acao = (
        request.args.get(
            "acao",
            ""
        )
        .strip()
        .upper()
    )

    filtro_tabela = (
        request.args.get(
            "tabela",
            ""
        )
        .strip()
    )

    registros = (
        obter_auditoria(
            filtro_acao
            if filtro_acao
            else None,

            filtro_tabela
            if filtro_tabela
            else None
        )
    )

    return render_template(
        "admin/auditoria.html",

        nome=session[
            "usuario_nome"
        ],

        registros=registros,

        filtro_acao=
            filtro_acao,

        filtro_tabela=
            filtro_tabela
    )
