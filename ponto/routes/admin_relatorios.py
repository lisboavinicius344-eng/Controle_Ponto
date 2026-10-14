# -*- coding: utf-8 -*-
"""Rota de relatorios."""


from flask import Blueprint
from datetime import datetime
from flask import flash, render_template, request, session
from ponto.seguranca import login_required, role_required
from ponto.services.equipe import obter_funcionarios_admin
from ponto.services.relatorios import obter_relatorio_funcionario

bp = Blueprint("admin_relatorios", __name__)

@bp.route(
    "/admin/relatorios"
)
@login_required
@role_required("admin")
def relatorios_admin():

    funcionarios = (
        obter_funcionarios_admin()
    )

    filtro_funcionario = (
        request.args.get(
            "funcionario_id",
            ""
        ).strip()
    )

    filtro_data_inicio = (
        request.args.get(
            "data_inicio",
            ""
        ).strip()
    )

    filtro_data_fim = (
        request.args.get(
            "data_fim",
            ""
        ).strip()
    )

    relatorio = None

    if (
        filtro_funcionario
        and filtro_data_inicio
        and filtro_data_fim
    ):

        try:

            funcionario_id = int(
                filtro_funcionario
            )

            data_inicio = (
                datetime.strptime(
                    filtro_data_inicio,
                    "%Y-%m-%d"
                ).date()
            )

            data_fim = (
                datetime.strptime(
                    filtro_data_fim,
                    "%Y-%m-%d"
                ).date()
            )

            if data_inicio > data_fim:

                flash(
                    "A data inicial não pode ser posterior à data final.",
                    "danger"
                )

            else:

                relatorio = (
                    obter_relatorio_funcionario(
                        funcionario_id,
                        data_inicio,
                        data_fim
                    )
                )

                if relatorio is None:

                    flash(
                        "Não foi possível gerar o relatório.",
                        "danger"
                    )

        except ValueError:

            flash(
                "Informe datas válidas.",
                "danger"
            )

    return render_template(
        "admin/relatorios.html",

        nome=session[
            "usuario_nome"
        ],

        funcionarios=
            funcionarios,

        filtro_funcionario=
            filtro_funcionario,

        filtro_data_inicio=
            filtro_data_inicio,

        filtro_data_fim=
            filtro_data_fim,

        relatorio=
            relatorio
    )
