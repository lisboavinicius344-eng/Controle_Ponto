# -*- coding: utf-8 -*-
"""Rotas publicas, login, logout e redirecionamento geral."""


from flask import Blueprint
from flask import flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
from ponto.auditoria import registrar_auditoria, registrar_auditoria_transacional
from ponto.config import MASTER_EMAIL, MASTER_NOME
from ponto.db import fechar_recursos, get_connection
from ponto.email import enviar_email_recuperacao
from ponto.recuperacao import criar_token_recuperacao, obter_token_recuperacao
from ponto.relogio import obter_horario_oficial
from ponto.seguranca import autenticar_master, csrf_protected, limpar_tentativas_login, login_bloqueado, login_required, registrar_tentativa_login

bp = Blueprint("auth", __name__)

@bp.route(
    "/",
    methods=["GET"]
)
def index():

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


@bp.route(
    "/login",
    methods=["GET", "POST"]
)
@csrf_protected
def login():

    if request.method == "POST":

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

        lembrar_de_mim = (
            request.form.get(
                "lembrar_de_mim"
            )
            == "on"
        )

        ip_cliente = (
            request.remote_addr
            or "desconhecido"
        )

        # ====================================================
        # VALIDAÇÃO BÁSICA
        # ====================================================

        if not email or not senha:

            flash(
                "Informe o e-mail e a senha.",
                "danger"
            )

            return render_template(
                "login.html"
            )

        # ====================================================
        # RATE LIMITING
        # ====================================================

        if login_bloqueado(
            ip_cliente,
            email
        ):

            flash(
                "Muitas tentativas de login. "
                "Aguarde alguns minutos e tente novamente.",
                "danger"
            )

            return render_template(
                "login.html"
            )

        # ====================================================
        # USUÁRIO MASTER (definido no ambiente)
        # ====================================================

        if autenticar_master(
            email,
            senha
        ):

            limpar_tentativas_login(
                ip_cliente,
                email
            )

            session.clear()

            session.permanent = (
                lembrar_de_mim
            )

            session["usuario_id"] = None

            session["usuario_master"] = True

            session["usuario_nome"] = MASTER_NOME

            session["usuario_email"] = MASTER_EMAIL

            session["usuario_tipo"] = "admin"

            registrar_auditoria(
                None,
                "LOGIN",
                "usuarios",
                None,
                None,
                None,
                "Usuário master realizou login."
            )

            return redirect(
                url_for("admin_usuarios.dashboard_admin")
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
                    senha,
                    tipo,
                    ativo

                FROM usuarios

                WHERE email = %s

                LIMIT 1
                """,
                (
                    email,
                )
            )

            usuario = cursor.fetchone()

            # =================================================
            # USUÁRIO NÃO ENCONTRADO
            # =================================================

            if not usuario:

                registrar_tentativa_login(
                    ip_cliente,
                    email
                )

                flash(
                    "E-mail ou senha inválidos.",
                    "danger"
                )

                return render_template(
                    "login.html"
                )

            # =================================================
            # USUÁRIO DESATIVADO
            # =================================================

            if not usuario["ativo"]:

                registrar_tentativa_login(
                    ip_cliente,
                    email
                )

                flash(
                    "Este usuário está desativado.",
                    "danger"
                )

                return render_template(
                    "login.html"
                )

            # =================================================
            # SENHA INCORRETA
            # =================================================

            if not check_password_hash(
                usuario["senha"],
                senha
            ):

                registrar_tentativa_login(
                    ip_cliente,
                    email
                )

                flash(
                    "E-mail ou senha inválidos.",
                    "danger"
                )

                return render_template(
                    "login.html"
                )

            # =================================================
            # LOGIN VÁLIDO
            # =================================================

            limpar_tentativas_login(
                ip_cliente,
                email
            )

            session.clear()

            session.permanent = (
                lembrar_de_mim
            )

            session[
                "usuario_id"
            ] = usuario["id"]

            session[
                "usuario_nome"
            ] = usuario["nome"]

            session[
                "usuario_email"
            ] = usuario["email"]

            session[
                "usuario_tipo"
            ] = usuario["tipo"]

            registrar_auditoria(
                usuario["id"],
                "LOGIN",
                "usuarios",
                usuario["id"],
                None,
                None,
                "Usuário realizou login."
            )

            # =================================================
            # REDIRECIONAMENTO POR TIPO
            # =================================================

            if usuario["tipo"] == "funcionario":

                return redirect(
                    url_for("funcionario.dashboard_funcionario"
                    )
                )

            if usuario["tipo"] == "responsavel":

                return redirect(
                    url_for("responsavel.dashboard_responsavel"
                    )
                )

            if usuario["tipo"] == "admin":

                return redirect(
                    url_for("admin_usuarios.dashboard_admin"
                    )
                )

            # =================================================
            # TIPO INVÁLIDO
            # =================================================

            session.clear()

            flash(
                "Tipo de usuário inválido.",
                "danger"
            )

            return redirect(
                url_for("auth.login")
            )

        except Exception as erro:

            print(
                f"Erro no login: {erro}"
            )

            flash(
                "Erro ao realizar login.",
                "danger"
            )

            return render_template(
                "login.html"
            )

        finally:

            fechar_recursos(
                conexao,
                cursor
            )

    return render_template(
        "login.html"
    )


@bp.route(
    "/recuperar-senha",
    methods=["GET", "POST"]
)
@csrf_protected
def recuperar_senha():
    if request.method == "POST":

        email = (
            request.form.get(
                "email",
                ""
            )
            .strip()
            .lower()
        )

        (
            sucesso,
            token,
            usuario,
            mensagem
        ) = criar_token_recuperacao(
            email
        )

        if not sucesso:

            flash(
                mensagem,
                "danger"
            )

            return render_template(
                "recuperar_senha.html"
            )

        if token and usuario:

            try:

                link_recuperacao = url_for("auth.redefinir_senha",
                    token=token,
                    _external=True
                )

                enviar_email_recuperacao(
                    usuario["email"],
                    usuario["nome"],
                    link_recuperacao
                )

            except Exception as erro:

                print(
                    "Falha no envio do e-mail "
                    f"de recuperação: {erro}"
                )

                # Invalida o token que não foi
                # entregue ao usuário.
                conexao = None
                cursor = None

                try:

                    conexao = get_connection()

                    cursor = conexao.cursor()

                    cursor.execute(
                        """
                        UPDATE recuperacao_senha

                        SET
                            usado = 1

                        WHERE token = %s
                          AND usado = 0
                        """,
                        (
                            token,
                        )
                    )

                    conexao.commit()

                except Exception as erro_interno:

                    if conexao:

                        conexao.rollback()

                    print(
                        "Erro ao invalidar token "
                        f"não enviado: {erro_interno}"
                    )

                finally:

                    fechar_recursos(
                        conexao,
                        cursor
                    )

                flash(
                    "Não foi possível enviar o "
                    "e-mail de recuperação. "
                    "Tente novamente.",
                    "danger"
                )

                return render_template(
                    "recuperar_senha.html"
                )

        # Mensagem propositalmente genérica.
        flash(
            "Se o e-mail informado estiver "
            "cadastrado, você receberá um "
            "link para redefinir sua senha.",
            "success"
        )

        return redirect(
            url_for("auth.recuperar_senha"
            )
        )

    return render_template(
        "recuperar_senha.html"
    )


@bp.route(
    "/redefinir-senha/<token>",
    methods=["GET", "POST"]
)
@csrf_protected
def redefinir_senha(
    token
):

    recuperacao = (
        obter_token_recuperacao(
            token
        )
    )

    if not recuperacao:

        flash(
            "O link de recuperação é inválido, "
            "já foi utilizado ou expirou.",
            "danger"
        )

        return redirect(
            url_for("auth.recuperar_senha"
            )
        )

    if not recuperacao["ativo"]:

        flash(
            "Este usuário está desativado.",
            "danger"
        )

        return redirect(
            url_for("auth.login"
            )
        )

    if request.method == "POST":

        nova_senha = (
            request.form.get(
                "nova_senha",
                ""
            )
        )

        confirmar_senha = (
            request.form.get(
                "confirmar_senha",
                ""
            )
        )

        if not nova_senha:

            flash(
                "Informe a nova senha.",
                "danger"
            )

            return render_template(
                "redefinir_senha.html"
            )

        if len(nova_senha) < 6:

            flash(
                "A nova senha deve possuir "
                "pelo menos 6 caracteres.",
                "danger"
            )

            return render_template(
                "redefinir_senha.html"
            )

        if nova_senha != confirmar_senha:

            flash(
                "As senhas não coincidem.",
                "danger"
            )

            return render_template(
                "redefinir_senha.html"
            )

        senha_hash = (
            generate_password_hash(
                nova_senha
            )
        )

        conexao = None
        cursor = None

        try:

            agora_oficial = (
                obter_horario_oficial()
            )

            conexao = get_connection()

            cursor = conexao.cursor(
                dictionary=True
            )

            # Revalida e bloqueia o token dentro
            # da própria transação.
            cursor.execute(
                """
                SELECT
                    rs.id,
                    rs.usuario_id,
                    rs.expira_em,
                    rs.usado,

                    u.nome,
                    u.email,
                    u.ativo

                FROM recuperacao_senha rs

                INNER JOIN usuarios u
                    ON u.id = rs.usuario_id

                WHERE rs.id = %s
                  AND rs.token = %s
                  AND rs.usado = 0
                  AND rs.expira_em > %s

                LIMIT 1

                FOR UPDATE
                """,
                (
                    recuperacao["id"],
                    token,
                    agora_oficial
                )
            )

            token_atual = (
                cursor.fetchone()
            )

            if not token_atual:

                conexao.rollback()

                flash(
                    "O link de recuperação é inválido, "
                    "já foi utilizado ou expirou.",
                    "danger"
                )

                return redirect(
                    url_for("auth.recuperar_senha"
                    )
                )

            if not token_atual["ativo"]:

                conexao.rollback()

                flash(
                    "Este usuário está desativado.",
                    "danger"
                )

                return redirect(
                    url_for("auth.login"
                    )
                )

            cursor.execute(
                """
                UPDATE usuarios

                SET
                    senha = %s,
                    atualizado_em = %s

                WHERE id = %s
                  AND ativo = 1
                """,
                (
                    senha_hash,
                    agora_oficial,
                    token_atual[
                        "usuario_id"
                    ]
                )
            )

            if cursor.rowcount != 1:

                conexao.rollback()

                flash(
                    "Não foi possível alterar a senha.",
                    "danger"
                )

                return redirect(
                    url_for("auth.recuperar_senha"
                    )
                )

            cursor.execute(
                """
                UPDATE recuperacao_senha

                SET
                    usado = 1

                WHERE id = %s
                  AND usado = 0
                  AND expira_em > %s
                """,
                (
                    token_atual["id"],
                    agora_oficial
                )
            )

            if cursor.rowcount != 1:

                conexao.rollback()

                flash(
                    "O link de recuperação "
                    "não está mais disponível.",
                    "danger"
                )

                return redirect(
                    url_for("auth.recuperar_senha"
                    )
                )

            registrar_auditoria_transacional(
                cursor,
                token_atual["usuario_id"],
                "UPDATE",
                "usuarios",
                token_atual["usuario_id"],
                None,
                {
                    "acao":
                        "redefinicao_senha",
                    "motivo":
                        "recuperacao_de_senha"
                },
                "Senha redefinida por recuperação."
            )

            conexao.commit()

            flash(
                "Senha redefinida com sucesso. "
                "Agora você pode fazer login.",
                "success"
            )

            return redirect(
                url_for("auth.login"
                )
            )

        except Exception as erro:

            if conexao:

                conexao.rollback()

            print(
                "Erro ao redefinir senha: "
                f"{erro}"
            )

            flash(
                "Não foi possível redefinir a senha.",
                "danger"
            )

        finally:

            fechar_recursos(
                conexao,
                cursor
            )

    return render_template(
        "redefinir_senha.html"
    )


@bp.route(
    "/dashboard"
)
@login_required
def dashboard():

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

    session.clear()

    return redirect(
        url_for("auth.login")
    )


@bp.route(
    "/logout",
    methods=["POST"]
)
@login_required
@csrf_protected
def logout():

    usuario_id = session.get(
        "usuario_id"
    )

    registrar_auditoria(
        usuario_id,
        "LOGOUT",
        "usuarios",
        usuario_id,
        None,
        None,
        "Usuário realizou logout."
    )

    session.clear()

    flash(
        "Você saiu do sistema.",
        "success"
    )

    return redirect(
        url_for("auth.login")
    )
