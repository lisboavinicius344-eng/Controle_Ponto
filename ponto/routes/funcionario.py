# -*- coding: utf-8 -*-
"""Rotas do perfil funcionario."""


from flask import Blueprint
from datetime import datetime
from flask import flash, redirect, render_template, request, session, url_for
from ponto.auditoria import registrar_auditoria
from ponto.calculos import calcular_horas_trabalhadas, calcular_saldo, formatar_minutos, formatar_tipo_registro, obter_carga_prevista, obter_proxima_acao
from ponto.db import fechar_recursos, get_connection
from ponto.relogio import obter_horario_oficial
from ponto.seguranca import csrf_protected, login_required, role_required
from ponto.services.jornadas import obter_jornada_atual, obter_jornada_completa
from ponto.services.justificativas import obter_justificativas_usuario
from ponto.services.registros import obter_registros_hoje

bp = Blueprint("funcionario", __name__)

@bp.route(
    "/funcionario"
)
@login_required
@role_required("funcionario")
def dashboard_funcionario():

    return render_template(
        "funcionario/dashboard.html",

        nome=session[
            "usuario_nome"
        ]
    )


@bp.route(
    "/ponto",
    methods=["GET"]
)
@login_required
@role_required("funcionario")
def ponto():

    usuario_id = session[
        "usuario_id"
    ]

    try:

        agora_oficial = obter_horario_oficial()

    except Exception as erro:

        print(
            f"Erro ao obter horário oficial: {erro}"
        )

        flash(
            "Não foi possível validar o horário oficial. Tente novamente.",
            "danger"
        )

        return redirect(
            url_for("funcionario.dashboard_funcionario")
        )

    registros = (
        obter_registros_hoje(
            usuario_id,
            agora_oficial.date()
        )
    )

    jornada = (
        obter_jornada_atual(
            usuario_id,
            agora_oficial
        )
    )

    jornada_disponivel = (
        jornada is not None
    )

    proxima_acao = (
        obter_proxima_acao(
            registros
        )
    )

    carga_prevista = (
        obter_carga_prevista(
            jornada
        )
    )

    horas_trabalhadas = (
        calcular_horas_trabalhadas(
            registros,
            agora_oficial
        )
    )

    horas_trabalhadas_formatadas = (
        formatar_minutos(
            horas_trabalhadas
        )
    )

    if jornada:

        saldo = calcular_saldo(
            horas_trabalhadas,
            carga_prevista
        )

        carga_formatada = (
            formatar_minutos(
                carga_prevista
            )
        )

        saldo_formatado = (
            formatar_minutos(
                saldo
            )
        )

    else:

        carga_prevista = 0

        saldo = 0

        carga_formatada = (
            "Não disponível"
        )

        saldo_formatado = (
            "Não disponível"
        )

    return render_template(
        "funcionario/ponto.html",

        nome=session[
            "usuario_nome"
        ],

        registros=registros,

        jornada=jornada,

        jornada_disponivel=
            jornada_disponivel,

        proxima_acao=proxima_acao,

        carga_prevista=
            carga_prevista,

        carga_prevista_formatada=
            carga_formatada,

        carga_formatada=
            carga_formatada,

        horas_trabalhadas=
            horas_trabalhadas_formatadas,

        horas_trabalhadas_formatadas=
            horas_trabalhadas_formatadas,

        saldo=saldo,

        saldo_formatado=
            saldo_formatado
    )


@bp.route(
    "/ponto/registrar",
    methods=["POST"]
)
@bp.route(
    "/ponto/registrar/<tipo>",
    methods=["POST"]
)
@login_required
@role_required("funcionario")
@csrf_protected
def registrar_ponto(
    tipo=None
):

    usuario_id = session[
        "usuario_id"
    ]

    try:

        agora_oficial = obter_horario_oficial()

    except Exception as erro:

        print(
            f"Erro ao obter horário oficial: {erro}"
        )

        flash(
            "Não foi possível validar o horário oficial. O ponto não foi registrado.",
            "danger"
        )

        return redirect(
            url_for("funcionario.ponto")
        )

    jornada = (
        obter_jornada_atual(
            usuario_id,
            agora_oficial
        )
    )

    if not jornada:

        flash(
            "Você não possui uma jornada ativa atribuída à sua conta.",
            "warning"
        )

        return redirect(
            url_for("funcionario.ponto"
            )
        )
    if tipo is None:

        tipo = request.form.get(
            "tipo",
            ""
        ).strip()

    tipos_validos = {
        "entrada",
        "inicio_intervalo",
        "fim_intervalo",
        "saida"
    }

    if tipo not in tipos_validos:

        flash(
            "Tipo de registro inválido.",
            "danger"
        )

        return redirect(
            url_for("funcionario.ponto")
        )

    registros = (
        obter_registros_hoje(
            usuario_id,
            agora_oficial.date()
        )
    )

    sequencia = [
        "entrada",
        "inicio_intervalo",
        "fim_intervalo",
        "saida"
    ]

    quantidade = len(
        registros
    )

    if quantidade >= len(
        sequencia
    ):

        flash(
            "A jornada de hoje já foi encerrada.",
            "warning"
        )

        return redirect(
            url_for("funcionario.ponto")
        )

    tipo_esperado = (
        sequencia[
            quantidade
        ]
    )

    if tipo != tipo_esperado:

        flash(
            (
                "A próxima ação esperada é: "
                f"{formatar_tipo_registro(tipo_esperado)}."
            ),
            "warning"
        )

        return redirect(
            url_for("funcionario.ponto")
        )

    conexao = None
    cursor = None

    try:

        conexao = get_connection()

        cursor = conexao.cursor()

        observacao = request.form.get(
            "observacao",
            ""
        ).strip()

        cursor.execute(
            """
            INSERT INTO registros_ponto (
                usuario_id,
                tipo,
                registrado_em,
                observacao
            )
            VALUES (
                %s,
                %s,
                %s,
                %s
            )
            RETURNING id
            """,
            (
                usuario_id,
                tipo,
                agora_oficial,
                observacao
                if observacao
                else None
            )
        )

        registro_id = (
            cursor.fetchone()[0]
        )

        conexao.commit()

        registrar_auditoria(
            usuario_id,
            "INSERT",
            "registros_ponto",
            registro_id,
            None,
            {
                "usuario_id":
                    usuario_id,

                "tipo":
                    tipo,

                "observacao":
                    observacao
            },
            (
                "Registro de ponto: "
                f"{formatar_tipo_registro(tipo)}."
            )
        )

        flash(
            (
                f"{formatar_tipo_registro(tipo)} "
                "registrada com sucesso."
            ),
            "success"
        )

    except Exception as erro:

        if conexao:

            conexao.rollback()

        print(
            f"Erro ao registrar ponto: {erro}"
        )

        flash(
            "Não foi possível registrar o ponto.",
            "danger"
        )

    finally:

        fechar_recursos(
            conexao,
            cursor
        )

    return redirect(
        url_for("funcionario.ponto")
    )


@bp.route(
    "/minha-jornada"
)
@login_required
@role_required("funcionario")
def minha_jornada():

    jornada = (
        obter_jornada_completa(
            session[
                "usuario_id"
            ]
        )
    )

    carga_formatada = (
        jornada.get(
            "carga_formatada",
            "0h 00min"
        )
        if jornada
        else "Não disponível"
    )

    return render_template(
        "funcionario/jornada.html",

        nome=session[
            "usuario_nome"
        ],

        jornada=jornada,

        carga_formatada=
            carga_formatada
    )


@bp.route(
    "/justificativas",
    methods=["GET"]
)
@login_required
@role_required("funcionario")
def justificativas():

    justificativas_lista = (
        obter_justificativas_usuario(
            session[
                "usuario_id"
            ]
        )
    )

    return render_template(
        "funcionario/justificativas.html",

        nome=session[
            "usuario_nome"
        ],

        justificativas=
            justificativas_lista,

        hoje=obter_horario_oficial().strftime(
            "%Y-%m-%d"
        )
    )


@bp.route(
    "/justificativas/enviar",
    methods=["POST"]
)
@login_required
@role_required("funcionario")
@csrf_protected
def enviar_justificativa():

    usuario_id = session[
        "usuario_id"
    ]

    data_referencia = (
        request.form.get(
            "data_referencia",
            ""
        ).strip()
    )

    tipo = (
        request.form.get(
            "tipo",
            ""
        ).strip()
    )

    descricao = (
        request.form.get(
            "descricao",
            ""
        ).strip()
    )

    tipos_validos = {
        "atraso",
        "saida_antecipada",
        "falta",
        "esquecimento_ponto",
        "outro"
    }

    if not data_referencia:

        flash(
            "Informe a data da ocorrência.",
            "danger"
        )

        return redirect(
            url_for("funcionario.justificativas"
            )
        )

    try:

        data_ocorrencia = (
            datetime.strptime(
                data_referencia,
                "%Y-%m-%d"
            ).date()
        )

    except ValueError:

        flash(
            "A data informada é inválida.",
            "danger"
        )

        return redirect(
            url_for("funcionario.justificativas"
            )
        )

    if (
        data_ocorrencia
        > obter_horario_oficial().date()
    ):

        flash(
            "A data da ocorrência não pode ser futura.",
            "danger"
        )

        return redirect(
            url_for("funcionario.justificativas"
            )
        )

    if tipo not in tipos_validos:

        flash(
            "Informe um tipo de justificativa válido.",
            "danger"
        )

        return redirect(
            url_for("funcionario.justificativas"
            )
        )

    if not descricao:

        flash(
            "Informe a descrição da justificativa.",
            "danger"
        )

        return redirect(
            url_for("funcionario.justificativas"
            )
        )

    conexao = None
    cursor = None

    try:

        conexao = get_connection()

        cursor = conexao.cursor()

        cursor.execute(
            """
            INSERT INTO justificativas (
                usuario_id,
                data_referencia,
                tipo,
                descricao,
                status
            )
            VALUES (
                %s,
                %s,
                %s,
                %s,
                'pendente'
            )
            RETURNING id
            """,
            (
                usuario_id,
                data_referencia,
                tipo,
                descricao
            )
        )

        justificativa_id = (
            cursor.fetchone()[0]
        )

        conexao.commit()

        registrar_auditoria(
            usuario_id,
            "INSERT",
            "justificativas",
            justificativa_id,
            None,
            {
                "usuario_id":
                    usuario_id,

                "data_referencia":
                    data_referencia,

                "tipo":
                    tipo,

                "descricao":
                    descricao,

                "status":
                    "pendente"
            },
            "Nova justificativa cadastrada."
        )

        flash(
            "Justificativa enviada com sucesso.",
            "success"
        )

    except Exception as erro:

        if conexao:

            conexao.rollback()

        print(
            f"Erro ao enviar justificativa: {erro}"
        )

        flash(
            "Não foi possível enviar a justificativa.",
            "danger"
        )

    finally:

        fechar_recursos(
            conexao,
            cursor
        )

    return redirect(
        url_for("funcionario.justificativas"
        )
    )
