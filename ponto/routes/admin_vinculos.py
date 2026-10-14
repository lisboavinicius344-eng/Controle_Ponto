# -*- coding: utf-8 -*-
"""Rotas de vinculos responsavel<->funcionario."""


from flask import Blueprint
from flask import flash, redirect, render_template, request, session, url_for
from ponto.seguranca import csrf_protected, login_required, role_required
from ponto.services.equipe import obter_funcionarios_admin, obter_responsaveis
from ponto.services.vinculos import criar_vinculo_banco, obter_vinculos, remover_vinculo_banco

bp = Blueprint("admin_vinculos", __name__)

@bp.route(
    "/admin/vinculos"
)
@login_required
@role_required("admin")
def vinculos_admin():

    responsaveis = (
        obter_responsaveis()
    )

    funcionarios = (
        obter_funcionarios_admin()
    )

    vinculos = (
        obter_vinculos()
    )

    return render_template(
        "admin/vinculos.html",

        nome=session[
            "usuario_nome"
        ],

        responsaveis=
            responsaveis,

        funcionarios=
            funcionarios,

        vinculos=
            vinculos
    )


@bp.route(
    "/admin/vinculos/criar",
    methods=["POST"]
)
@login_required
@role_required("admin")
@csrf_protected
def criar_vinculo_admin():

    responsavel_id = (
        request.form.get(
            "responsavel_id",
            ""
        ).strip()
    )

    funcionario_id = (
        request.form.get(
            "funcionario_id",
            ""
        ).strip()
    )

    if (
        not responsavel_id
        or not funcionario_id
    ):

        flash(
            "Selecione um responsável e um funcionário.",
            "danger"
        )

        return redirect(
            url_for("admin_vinculos.vinculos_admin"
            )
        )

    try:

        responsavel_id = int(
            responsavel_id
        )

        funcionario_id = int(
            funcionario_id
        )

    except ValueError:

        flash(
            "Seleção inválida.",
            "danger"
        )

        return redirect(
            url_for("admin_vinculos.vinculos_admin"
            )
        )

    sucesso, mensagem = (
        criar_vinculo_banco(
            responsavel_id,
            funcionario_id
        )
    )

    flash(
        mensagem,
        "success"
        if sucesso
        else "danger"
    )

    return redirect(
        url_for("admin_vinculos.vinculos_admin"
        )
    )


@bp.route(
    "/admin/vinculos/<int:vinculo_id>/remover",
    methods=["POST"]
)
@login_required
@role_required("admin")
@csrf_protected
def remover_vinculo(
    vinculo_id
):

    sucesso, mensagem = (
        remover_vinculo_banco(
            vinculo_id
        )
    )

    flash(
        mensagem,
        "success"
        if sucesso
        else "danger"
    )

    return redirect(
        url_for("admin_vinculos.vinculos_admin"
        )
    )
