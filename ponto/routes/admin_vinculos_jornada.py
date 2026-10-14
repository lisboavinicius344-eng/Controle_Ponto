# -*- coding: utf-8 -*-
"""Rotas de vinculos de jornada."""


from flask import Blueprint
from flask import flash, redirect, render_template, request, session, url_for
from ponto.db import fechar_recursos, get_connection
from ponto.seguranca import csrf_protected, login_required, role_required
from ponto.services.equipe import obter_funcionarios_admin
from ponto.services.jornadas import obter_jornadas
from ponto.services.vinculos import criar_vinculo_jornada_banco, encerrar_vinculo_jornada_banco, obter_vinculos_jornada, trocar_vinculo_jornada_banco

bp = Blueprint("admin_vinculos_jornada", __name__)

@bp.route(
    "/admin/jornadas/vinculos"
)
@login_required
@role_required("admin")
def vinculos_jornada_admin():

    funcionarios = (
        obter_funcionarios_admin()
    )

    jornadas = (
        obter_jornadas()
    )

    vinculos = (
        obter_vinculos_jornada()
    )

    return render_template(
        "admin/jornada_vinculos.html",

        nome=session[
            "usuario_nome"
        ],

        funcionarios=
            funcionarios,

        jornadas=
            jornadas,

        vinculos=
            vinculos
    )


@bp.route(
    "/admin/jornadas/vinculos/criar",
    methods=["POST"]
)
@login_required
@role_required("admin")
@csrf_protected
def criar_vinculo_jornada_admin():

    usuario_id = request.form.get(
        "usuario_id",
        ""
    ).strip()

    jornada_id = request.form.get(
        "jornada_id",
        ""
    ).strip()

    data_inicio = request.form.get(
        "data_inicio",
        ""
    ).strip()

    data_fim = request.form.get(
        "data_fim",
        ""
    ).strip()

    if (
        not usuario_id
        or not jornada_id
        or not data_inicio
    ):

        flash(
            "Preencha funcionário, jornada e data de início.",
            "danger"
        )

        return redirect(
            url_for("admin_vinculos_jornada.vinculos_jornada_admin"
            )
        )

    try:

        usuario_id = int(
            usuario_id
        )

        jornada_id = int(
            jornada_id
        )

    except ValueError:

        flash(
            "Seleção inválida.",
            "danger"
        )

        return redirect(
            url_for("admin_vinculos_jornada.vinculos_jornada_admin"
            )
        )

    sucesso, mensagem = (
        criar_vinculo_jornada_banco(
            usuario_id,
            jornada_id,
            data_inicio,
            data_fim
            if data_fim
            else None
        )
    )

    flash(
        mensagem,
        "success"
        if sucesso
        else "danger"
    )

    return redirect(
        url_for("admin_vinculos_jornada.vinculos_jornada_admin"
        )
    )


@bp.route(
    "/admin/jornadas/vinculos/<int:vinculo_id>/encerrar",
    methods=["POST"]
)
@login_required
@role_required("admin")
@csrf_protected
def encerrar_vinculo_jornada_admin(
    vinculo_id
):

    data_fim = request.form.get(
        "data_fim",
        ""
    ).strip()

    if not data_fim:

        flash(
            "Informe a data de término.",
            "danger"
        )

        return redirect(
            url_for("admin_vinculos_jornada.vinculos_jornada_admin"
            )
        )

    sucesso, mensagem = (
        encerrar_vinculo_jornada_banco(
            vinculo_id,
            data_fim
        )
    )

    flash(
        mensagem,
        "success"
        if sucesso
        else "danger"
    )

    return redirect(
        url_for("admin_vinculos_jornada.vinculos_jornada_admin"
        )
    )


@bp.route(
    "/admin/jornadas/vinculos/<int:vinculo_id>/trocar",
    methods=["POST"]
)
@login_required
@role_required("admin")
@csrf_protected
def trocar_vinculo_jornada_admin(
    vinculo_id
):

    nova_jornada_id = request.form.get(
        "jornada_id",
        ""
    ).strip()

    nova_data_inicio = request.form.get(
        "data_inicio",
        ""
    ).strip()

    if not nova_jornada_id:

        flash(
            "Selecione a nova jornada.",
            "danger"
        )

        return redirect(
            url_for("admin_vinculos_jornada.vinculos_jornada_admin"
            )
        )

    if not nova_data_inicio:

        flash(
            "Informe a data de início da nova jornada.",
            "danger"
        )

        return redirect(
            url_for("admin_vinculos_jornada.vinculos_jornada_admin"
            )
        )

    try:

        nova_jornada_id = int(
            nova_jornada_id
        )

    except ValueError:

        flash(
            "Jornada selecionada inválida.",
            "danger"
        )

        return redirect(
            url_for("admin_vinculos_jornada.vinculos_jornada_admin"
            )
        )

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
                usuario_id

            FROM usuario_jornadas

            WHERE id = %s

            LIMIT 1
            """,
            (
                vinculo_id,
            )
        )

        vinculo = cursor.fetchone()

    except Exception as erro:

        print(
            f"Erro ao buscar vínculo para troca: {erro}"
        )

        flash(
            "Não foi possível localizar o vínculo.",
            "danger"
        )

        return redirect(
            url_for("admin_vinculos_jornada.vinculos_jornada_admin"
            )
        )

    finally:

        fechar_recursos(
            conexao,
            cursor
        )

    if not vinculo:

        flash(
            "Vínculo não encontrado.",
            "danger"
        )

        return redirect(
            url_for("admin_vinculos_jornada.vinculos_jornada_admin"
            )
        )

    sucesso, mensagem = (
        trocar_vinculo_jornada_banco(
            vinculo["usuario_id"],
            nova_jornada_id,
            nova_data_inicio
        )
    )

    flash(
        mensagem,
        "success"
        if sucesso
        else "danger"
    )

    return redirect(
        url_for("admin_vinculos_jornada.vinculos_jornada_admin"
        )
    )
