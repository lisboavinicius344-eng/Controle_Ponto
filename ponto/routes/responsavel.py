# -*- coding: utf-8 -*-
"""Rotas do perfil responsavel."""


from flask import Blueprint
from datetime import datetime
from flask import flash, redirect, render_template, request, session, url_for
from ponto.calculos import calcular_horas_trabalhadas, formatar_minutos
from ponto.relogio import obter_horario_oficial
from ponto.seguranca import csrf_protected, login_required, role_required
from ponto.services.equipe import obter_funcionarios_responsavel
from ponto.services.justificativas import analisar_justificativa_banco, obter_justificativas_responsavel
from ponto.services.registros import obter_registros_funcionario_responsavel

bp = Blueprint("responsavel", __name__)

@bp.route(
    "/responsavel"
)
@login_required
@role_required("responsavel")
def dashboard_responsavel():

    responsavel_id = session[
        "usuario_id"
    ]

    funcionarios = (
        obter_funcionarios_responsavel(
            responsavel_id
        )
    )

    return render_template(
        "responsavel/dashboard.html",

        nome=session[
            "usuario_nome"
        ],

        funcionarios=funcionarios
    )


@bp.route(
    "/responsavel/registros/<int:funcionario_id>"
)
@login_required
@role_required("responsavel")
def registros_funcionario(
    funcionario_id
):

    responsavel_id = session[
        "usuario_id"
    ]

    data_referencia_texto = (
        request.args.get(
            "data",
            ""
        ).strip()
    )

    if data_referencia_texto:

        try:

            data_referencia = (
                datetime.strptime(
                    data_referencia_texto,
                    "%Y-%m-%d"
                ).date()
            )

        except ValueError:

            flash(
                "Informe uma data válida.",
                "danger"
            )

            return redirect(
                url_for("responsavel.registros_funcionario",
                    funcionario_id=funcionario_id
                )
            )

    else:

        data_referencia = (
            obter_horario_oficial().date()
        )

        data_referencia_texto = (
            data_referencia.strftime(
                "%Y-%m-%d"
            )
        )

    dados = (
        obter_registros_funcionario_responsavel(
            responsavel_id,
            funcionario_id,
            data_referencia
        )
    )

    if not dados:

        flash(
            "Funcionário não encontrado ou não está vinculado a você.",
            "danger"
        )

        return redirect(
            url_for("responsavel.dashboard_responsavel"
            )
        )

    registros = dados[
        "registros"
    ]

    agora_oficial = obter_horario_oficial()

    horas_trabalhadas_minutos = (
        calcular_horas_trabalhadas(
            registros,
            agora_oficial
    )
)

    return render_template(
        "responsavel/registros.html",

        nome=session[
            "usuario_nome"
        ],

        funcionario=dados[
            "funcionario"
        ],

        registros=registros,

        data_referencia=
            data_referencia_texto,

        data_formatada=
            data_referencia.strftime(
                "%d/%m/%Y"
            ),

        horas_trabalhadas=
            formatar_minutos(
                horas_trabalhadas_minutos
            ),

        hoje=agora_oficial.strftime(
    "%Y-%m-%d"
)
    )


@bp.route(
    "/responsavel/justificativas"
)
@login_required
@role_required("responsavel")
def justificativas_responsavel():

    justificativas_lista = (
        obter_justificativas_responsavel(
            session[
                "usuario_id"
            ]
        )
    )

    return render_template(
        "responsavel/justificativas.html",

        nome=session[
            "usuario_nome"
        ],

        justificativas=
            justificativas_lista
    )


@bp.route(
    "/responsavel/justificativas/<int:justificativa_id>/analisar",
    methods=["POST"]
)
@bp.route(
    "/responsavel/justificativas/analisar/<int:justificativa_id>",
    methods=["POST"]
)
@login_required
@role_required("responsavel")
@csrf_protected
def analisar_justificativa(
    justificativa_id
):

    responsavel_id = session[
        "usuario_id"
    ]

    status = (
        request.form.get(
            "status",
            ""
        ).strip()
    )

    observacao = (
        request.form.get(
            "observacao_analise",
            request.form.get(
                "observacao",
                ""
            )
        ).strip()
    )

    sucesso, mensagem = (
        analisar_justificativa_banco(
            responsavel_id,
            justificativa_id,
            status,
            observacao
        )
    )

    if sucesso:

        flash(
            mensagem,
            "success"
        )

    else:

        flash(
            mensagem,
            "danger"
        )

    return redirect(
        url_for("responsavel.justificativas_responsavel"
        )
    )
