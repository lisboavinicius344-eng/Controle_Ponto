# -*- coding: utf-8 -*-
"""Rotas de administracao de jornadas."""


from flask import Blueprint
from flask import flash, redirect, render_template, request, session, url_for
from ponto.auditoria import registrar_auditoria
from ponto.db import fechar_recursos, get_connection
from ponto.seguranca import csrf_protected, login_required, role_required
from ponto.services.jornadas import criar_jornada_banco, duplicar_jornada_banco, obter_jornadas

bp = Blueprint("admin_jornadas", __name__)

@bp.route(
    "/admin/jornadas"
)
@login_required
@role_required("admin")
def jornadas_admin():

    jornadas = (
        obter_jornadas()
    )

    return render_template(
        "admin/jornadas.html",

        nome=session[
            "usuario_nome"
        ],

        jornadas=jornadas
    )


@bp.route(
    "/admin/jornadas/criar",
    methods=["POST"]
)
@login_required
@role_required("admin")
@csrf_protected
def criar_jornada_admin():

    nome = request.form.get(
        "nome",
        ""
    ).strip()

    descricao = request.form.get(
        "descricao",
        ""
    ).strip()

    carga_diaria = request.form.get(
        "carga_diaria",
        ""
    ).strip()

    dados_dias = []

    for numero in range(
        1,
        8
    ):

        ativo = request.form.get(
            f"ativo_{numero}"
        )

        if not ativo:

            continue

        entrada = (
            request.form.get(
                f"entrada_{numero}",
                ""
            )
            .strip()
        )

        inicio_intervalo = (
            request.form.get(
                f"inicio_intervalo_{numero}",
                ""
            )
            .strip()
        )

        fim_intervalo = (
            request.form.get(
                f"fim_intervalo_{numero}",
                ""
            )
            .strip()
        )

        saida = (
            request.form.get(
                f"saida_{numero}",
                ""
            )
            .strip()
        )

        dados_dias.append(
            {
                "dia_semana":
                    numero,

                "hora_entrada":
                    entrada,

                "hora_saida":
                    saida,

                "inicio_intervalo":
                    inicio_intervalo,

                "fim_intervalo":
                    fim_intervalo
            }
        )

    sucesso, mensagem = (
        criar_jornada_banco(
            nome,
            descricao,
            carga_diaria,
            dados_dias
        )
    )

    flash(
        mensagem,
        "success"
        if sucesso
        else "danger"
    )

    return redirect(
        url_for("admin_jornadas.jornadas_admin"
        )
    )


@bp.route(
    "/admin/jornadas/<int:jornada_id>/duplicar",
    methods=["POST"]
)
@login_required
@role_required("admin")
@csrf_protected
def duplicar_jornada_admin(
    jornada_id
):

    novo_nome = (
        request.form.get(
            "novo_nome",
            ""
        )
        .strip()
    )

    nova_descricao = (
        request.form.get(
            "nova_descricao",
            ""
        )
        .strip()
    )

    if not novo_nome:

        flash(
            "Informe o nome da nova jornada.",
            "danger"
        )

        return redirect(
            url_for("admin_jornadas.jornadas_admin"
            )
        )

    sucesso, mensagem = (
        duplicar_jornada_banco(
            jornada_id,
            novo_nome,
            nova_descricao
        )
    )

    flash(
        mensagem,
        "success"
        if sucesso
        else "danger"
    )

    return redirect(
        url_for("admin_jornadas.jornadas_admin"
        )
    )


@bp.route(
    "/admin/jornadas/<int:jornada_id>/alternar",
    methods=["POST"]
)
@login_required
@role_required("admin")
@csrf_protected
def alternar_jornada(
    jornada_id
):

    admin_id = session[
        "usuario_id"
    ]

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
                ativo

            FROM jornadas

            WHERE id = %s

            LIMIT 1
            """,
            (
                jornada_id,
            )
        )

        jornada = cursor.fetchone()

        if not jornada:

            flash(
                "Jornada não encontrada.",
                "danger"
            )

            return redirect(
                url_for("admin_jornadas.jornadas_admin"
                )
            )

        novo_status = (
            0
            if jornada["ativo"]
            else 1
        )

        cursor.execute(
            """
            UPDATE jornadas

            SET
                ativo = %s,
                atualizado_em = NOW()

            WHERE id = %s
            """,
            (
                novo_status,
                jornada_id
            )
        )

        conexao.commit()

        registrar_auditoria(
            admin_id,
            "UPDATE",
            "jornadas",
            jornada_id,
            {
                "ativo":
                    jornada[
                        "ativo"
                    ]
            },
            {
                "ativo":
                    novo_status
            },
            (
                "Jornada "
                f"{'ativada' if novo_status else 'desativada'} "
                "pelo administrador."
            )
        )

        flash(
            "Jornada atualizada com sucesso.",
            "success"
        )

    except Exception as erro:

        if conexao:

            conexao.rollback()

        print(
            f"Erro ao alterar jornada: {erro}"
        )

        flash(
            "Não foi possível alterar a jornada.",
            "danger"
        )

    finally:

        fechar_recursos(
            conexao,
            cursor
        )

    return redirect(
        url_for("admin_jornadas.jornadas_admin"
        )
    )
