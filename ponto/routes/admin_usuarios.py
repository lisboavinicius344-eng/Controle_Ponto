# -*- coding: utf-8 -*-
"""Rotas de administracao de usuarios."""


from flask import Blueprint
from flask import flash, redirect, render_template, request, session, url_for
from ponto.auditoria import registrar_auditoria
from ponto.db import fechar_recursos, get_connection
from ponto.seguranca import csrf_protected, login_required, role_required
from ponto.services.usuarios import criar_usuario_banco, obter_usuarios

bp = Blueprint("admin_usuarios", __name__)

@bp.route(
    "/admin"
)
@login_required
@role_required("admin")
def dashboard_admin():

    return render_template(
        "admin/dashboard.html",

        nome=session[
            "usuario_nome"
        ]
    )


@bp.route(
    "/admin/usuarios"
)
@login_required
@role_required("admin")
def usuarios_admin():

    usuarios = (
        obter_usuarios()
    )

    return render_template(
        "admin/usuarios.html",

        nome=session[
            "usuario_nome"
        ],

        usuarios=usuarios
    )


@bp.route(
    "/admin/usuarios/criar",
    methods=["POST"]
)
@login_required
@role_required("admin")
@csrf_protected
def criar_usuario():

    nome = request.form.get(
        "nome",
        ""
    ).strip()

    email = (
        request.form.get(
            "email",
            ""
        )
        .strip()
        .lower()
    )

    senha = request.form.get(
        "senha",
        ""
    )

    tipo = request.form.get(
        "tipo",
        ""
    ).strip()

    sucesso, mensagem = (
        criar_usuario_banco(
            nome,
            email,
            senha,
            tipo
        )
    )

    flash(
        mensagem,
        "success"
        if sucesso
        else "danger"
    )

    return redirect(
        url_for("admin_usuarios.usuarios_admin"
        )
    )


@bp.route(
    "/admin/usuarios/<int:usuario_id>/alternar",
    methods=["POST"]
)
@login_required
@role_required("admin")
@csrf_protected
def alternar_usuario(
    usuario_id
):

    admin_id = session[
        "usuario_id"
    ]

    if usuario_id == admin_id:

        flash(
            "Você não pode desativar a própria conta.",
            "warning"
        )

        return redirect(
            url_for("admin_usuarios.usuarios_admin"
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

            flash(
                "Usuário não encontrado.",
                "danger"
            )

            return redirect(
                url_for("admin_usuarios.usuarios_admin"
                )
            )

        novo_status = (
            0
            if usuario["ativo"]
            else 1
        )

        cursor.execute(
            """
            UPDATE usuarios

            SET
                ativo = %s,
                atualizado_em = NOW()

            WHERE id = %s
            """,
            (
                novo_status,
                usuario_id
            )
        )

        conexao.commit()

        registrar_auditoria(
            admin_id,
            "UPDATE",
            "usuarios",
            usuario_id,
            {
                "ativo":
                    usuario[
                        "ativo"
                    ]
            },
            {
                "ativo":
                    novo_status
            },
            (
                "Usuário "
                f"{'ativado' if novo_status else 'desativado'} "
                "pelo administrador."
            )
        )

        flash(
            (
                "Usuário ativado com sucesso."
                if novo_status
                else
                "Usuário desativado com sucesso."
            ),
            "success"
        )

    except Exception as erro:

        if conexao:

            conexao.rollback()

        print(
            "Erro ao alterar status "
            f"do usuário: {erro}"
        )

        flash(
            "Não foi possível alterar o status do usuário.",
            "danger"
        )

    finally:

        fechar_recursos(
            conexao,
            cursor
        )

    return redirect(
        url_for("admin_usuarios.usuarios_admin"
        )
    )
