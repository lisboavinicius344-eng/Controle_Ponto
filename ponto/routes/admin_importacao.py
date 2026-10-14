# -*- coding: utf-8 -*-
"""Rotas de importacao de funcionarios."""


from flask import Blueprint
import csv
import io
from flask import Response, flash, redirect, render_template, request, session, url_for
from ponto.seguranca import csrf_protected, login_required, role_required
from ponto.services.importacao import carregar_previa_importacao, importar_funcionarios_banco, ler_csv_funcionarios, ler_previa_salva, limpar_previa_importacao, salvar_previa_importacao, validar_linhas_importacao

bp = Blueprint("admin_importacao", __name__)

@bp.route(
    "/admin/usuarios/importar",
    methods=["GET", "POST"]
)
@login_required
@role_required("admin")
@csrf_protected
def importar_funcionarios_admin():

    if request.method == "GET":

        previa_caminho = carregar_previa_importacao()

        if previa_caminho:

            try:
                linhas = ler_previa_salva(
                    previa_caminho
                )
                (
                    linhas,
                    validas,
                    invalidas,
                    erros_globais
                ) = validar_linhas_importacao(
                    linhas
                )

            except Exception:

                limpar_previa_importacao()
                linhas = []
                validas = 0
                invalidas = 0
                erros_globais = []

            return render_template(
                "admin/importar_funcionarios.html",
                nome=session["usuario_nome"],
                linhas=linhas,
                validas=validas,
                invalidas=invalidas,
                erros_globais=erros_globais,
                previa_disponivel=bool(linhas),
                resultado=None
            )

        return render_template(
            "admin/importar_funcionarios.html",
            nome=session["usuario_nome"],
            linhas=[],
            validas=0,
            invalidas=0,
            erros_globais=[],
            previa_disponivel=False,
            resultado=None
        )

    arquivo = request.files.get(
        "arquivo"
    )

    try:
        linhas = ler_csv_funcionarios(
            arquivo
        )

        (
            linhas,
            validas,
            invalidas,
            erros_globais
        ) = validar_linhas_importacao(
            linhas
        )

        limpar_previa_importacao()
        salvar_previa_importacao(
            linhas
        )

        return render_template(
            "admin/importar_funcionarios.html",
            nome=session["usuario_nome"],
            linhas=linhas,
            validas=validas,
            invalidas=invalidas,
            erros_globais=erros_globais,
            previa_disponivel=True,
            resultado=None
        )

    except Exception as erro:

        limpar_previa_importacao()

        flash(
            str(erro),
            "danger"
        )

        return redirect(
            url_for("admin_importacao.importar_funcionarios_admin"
            )
        )


@bp.route(
    "/admin/usuarios/importar/confirmar",
    methods=["POST"]
)
@login_required
@role_required("admin")
@csrf_protected
def confirmar_importacao_funcionarios():

    caminho = carregar_previa_importacao()

    if not caminho:

        flash(
            "A pré-visualização não está mais disponível. "
            "Envie o arquivo novamente.",
            "warning"
        )

        return redirect(
            url_for("admin_importacao.importar_funcionarios_admin"
            )
        )

    try:

        linhas = ler_previa_salva(
            caminho
        )

        (
            linhas,
            validas,
            invalidas,
            erros_globais
        ) = validar_linhas_importacao(
            linhas
        )

        if invalidas > 0:

            return render_template(
                "admin/importar_funcionarios.html",
                nome=session["usuario_nome"],
                linhas=linhas,
                validas=validas,
                invalidas=invalidas,
                erros_globais=[
                    "Existem registros com erro. Corrija o CSV e envie novamente."
                ],
                previa_disponivel=True,
                resultado=None
            )

        sucesso, credenciais, quantidade, mensagem = (
            importar_funcionarios_banco(
                linhas
            )
        )

        limpar_previa_importacao()

        if not sucesso:

            flash(
                mensagem,
                "danger"
            )

            return redirect(
                url_for("admin_importacao.importar_funcionarios_admin"
                )
            )

        return render_template(
            "admin/importar_funcionarios.html",
            nome=session["usuario_nome"],
            linhas=[],
            validas=0,
            invalidas=0,
            erros_globais=[],
            previa_disponivel=False,
            resultado={
                "quantidade": quantidade,
                "credenciais": credenciais,
                "mensagem": mensagem
            }
        )

    except Exception as erro:

        limpar_previa_importacao()

        print(
            "Erro ao confirmar importação: "
            f"{erro}"
        )

        flash(
            "Não foi possível concluir a importação.",
            "danger"
        )

        return redirect(
            url_for("admin_importacao.importar_funcionarios_admin"
            )
        )


@bp.route(
    "/admin/usuarios/importar/cancelar",
    methods=["POST"]
)
@login_required
@role_required("admin")
@csrf_protected
def cancelar_importacao_funcionarios():

    limpar_previa_importacao()

    flash(
        "Pré-visualização descartada.",
        "success"
    )

    return redirect(
        url_for("admin_importacao.importar_funcionarios_admin"
        )
    )


@bp.route(
    "/admin/usuarios/importar/modelo"
)
@login_required
@role_required("admin")
def modelo_importacao_funcionarios():

    arquivo = io.StringIO()

    escritor = csv.writer(
        arquivo,
        delimiter=";",
        lineterminator="\n"
    )

    escritor.writerow([
        "Nome",
        "CPF",
        "E-mail",
        "Setor",
        "Cargo"
    ])

    escritor.writerow([
        "Ana Souza",
        "52998224725",
        "ana.souza@exemplo.com",
        "Tecnologia",
        "Estagiária de Informática"
    ])

    escritor.writerow([
        "Carlos Lima",
        "11144477735",
        "carlos.lima@exemplo.com",
        "Administrativo",
        "Assistente Administrativo"
    ])

    return Response(
        arquivo.getvalue().encode("utf-8-sig"),
        mimetype="text/csv; charset=utf-8",
        headers={
            "Content-Disposition":
                "attachment; filename=modelo_funcionarios.csv"
        }
    )
