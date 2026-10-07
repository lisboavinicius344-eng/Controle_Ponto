from datetime import datetime, timedelta
from functools import wraps
import csv
import io
import json
import re
import uuid
import os
import secrets
import time as time_module
from urllib.request import Request, urlopen
import hmac
import smtplib
from email.message import EmailMessage
from html import escape

# ============================================================
# RATE LIMITING DO LOGIN
# ============================================================

LOGIN_MAX_TENTATIVAS_IP = 10
LOGIN_MAX_TENTATIVAS_EMAIL = 5
LOGIN_JANELA_SEGUNDOS = 15 * 60

_tentativas_login_ip = {}
_tentativas_login_email = {}

from flask import (
    Flask,
    Response,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for
)
from werkzeug.security import (
    check_password_hash,
    generate_password_hash
)

from Config.database import get_connection


app = Flask(__name__)

app.secret_key = os.environ["SECRET_KEY"]

app.config["SESSION_COOKIE_HTTPONLY"] = True

app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

app.config["SESSION_COOKIE_SECURE"] = False

app.permanent_session_lifetime = timedelta(
    days=30
)


# ============================================================
# E-MAIL
# ============================================================

SMTP_HOST = os.environ.get(
    "SMTP_HOST",
    ""
)

SMTP_PORT = int(
    os.environ.get(
        "SMTP_PORT",
        "587"
    )
)

SMTP_USUARIO = os.environ.get(
    "SMTP_USUARIO",
    ""
)

SMTP_SENHA = os.environ.get(
    "SMTP_SENHA",
    ""
)

EMAIL_REMETENTE = os.environ.get(
    "EMAIL_REMETENTE",
    ""
)


# ============================================================
# PROTEÇÃO CSRF
# ============================================================

def obter_token_csrf():
    token = session.get("_csrf_token")

    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token

    return token



def csrf_protected(func):

    @wraps(func)
    def wrapper(*args, **kwargs):

        if request.method != "POST":
            return func(
                *args,
                **kwargs
            )

        token_enviado = (
            request.form.get(
                "csrf_token",
                ""
            )
        )

        token_sessao = (
            session.get(
                "_csrf_token",
                ""
            )
        )

        if (
            not token_enviado
            or not token_sessao
            or not hmac.compare_digest(
                token_enviado,
                token_sessao
            )
        ):

            abort(403)

        return func(
            *args,
            **kwargs
        )

    return wrapper


@app.context_processor
def disponibilizar_csrf():

    return {
        "csrf_token":
            obter_token_csrf()
    }


# ============================================================
# HORÁRIO OFICIAL
# ============================================================

HORARIO_OFICIAL_URL = (
    "https://timeapi.io/api/Time/current/zone"
    "?timeZone=America/Bahia"
)

HORARIO_OFICIAL_CACHE_SEGUNDOS = 30

_horario_oficial_cache = {
    "instante": None,
    "monotonic": None
}


def obter_horario_oficial():

    agora_monotonic = time_module.monotonic()

    instante_cache = _horario_oficial_cache[
        "instante"
    ]

    monotonic_cache = _horario_oficial_cache[
        "monotonic"
    ]

    if (
        instante_cache is not None
        and monotonic_cache is not None
    ):

        decorrido = (
            agora_monotonic
            - monotonic_cache
        )

        if (
            decorrido >= 0
            and decorrido <= HORARIO_OFICIAL_CACHE_SEGUNDOS
        ):

            return instante_cache + timedelta(
                seconds=decorrido
            )

    requisicao = Request(
        HORARIO_OFICIAL_URL,
        headers={
            "Accept": "application/json",
            "User-Agent": "PontoMiro/1.0"
        },
        method="GET"
    )

    with urlopen(
        requisicao,
        timeout=5
    ) as resposta:

        if resposta.status != 200:

            raise RuntimeError(
                "Serviço de horário oficial indisponível."
            )

        dados = json.loads(
            resposta.read().decode("utf-8")
        )

    try:

        instante_oficial = datetime(
            int(dados["year"]),
            int(dados["month"]),
            int(dados["day"]),
            int(dados["hour"]),
            int(dados["minute"]),
            int(dados.get("seconds", 0)),
            int(dados.get("milliSeconds", 0)) * 1000
        )

    except (
        KeyError,
        TypeError,
        ValueError
    ) as erro:

        raise RuntimeError(
            "Resposta de horário oficial inválida."
        ) from erro

    instante_monotonic = time_module.monotonic()

    _horario_oficial_cache[
        "instante"
    ] = instante_oficial

    _horario_oficial_cache[
        "monotonic"
    ] = instante_monotonic

    return instante_oficial


# ============================================================
# AUTENTICAÇÃO E PERMISSÕES
# ============================================================

def login_required(func):

    @wraps(func)
    def wrapper(*args, **kwargs):

        if "usuario_id" not in session:

            flash(
                "Faça login para continuar.",
                "warning"
            )

            return redirect(
                url_for("login")
            )

        if not validar_sessao_usuario():

            session.clear()

            flash(
                "Sua sessão foi encerrada. "
                "Faça login novamente.",
                "warning"
            )

            return redirect(
                url_for("login")
            )

        return func(
            *args,
            **kwargs
        )

    return wrapper

def validar_sessao_usuario():

    usuario_id = session.get(
        "usuario_id"
    )

    if not usuario_id:
        return False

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
            return False

        if not usuario["ativo"]:
            return False

        session[
            "usuario_nome"
        ] = usuario["nome"]

        session[
            "usuario_email"
        ] = usuario["email"]

        session[
            "usuario_tipo"
        ] = usuario["tipo"]

        return True

    except Exception as erro:

        print(
            f"Erro ao validar sessão: {erro}"
        )

        return False

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def limpar_tentativas_expiradas(
    registros,
    agora
):

    expiracao = (
        agora
        - LOGIN_JANELA_SEGUNDOS
    )

    for chave in list(
        registros.keys()
    ):

        registros[chave] = [
            instante
            for instante
            in registros[chave]
            if instante > expiracao
        ]

        if not registros[chave]:

            del registros[chave]


def login_bloqueado(
    ip,
    email
):

    agora = time_module.monotonic()

    limpar_tentativas_expiradas(
        _tentativas_login_ip,
        agora
    )

    limpar_tentativas_expiradas(
        _tentativas_login_email,
        agora
    )

    tentativas_ip = (
        len(
            _tentativas_login_ip.get(
                ip,
                []
            )
        )
    )

    tentativas_email = (
        len(
            _tentativas_login_email.get(
                email,
                []
            )
        )
    )

    return (
        tentativas_ip
        >= LOGIN_MAX_TENTATIVAS_IP
        or
        tentativas_email
        >= LOGIN_MAX_TENTATIVAS_EMAIL
    )


def registrar_tentativa_login(
    ip,
    email
):

    agora = time_module.monotonic()

    _tentativas_login_ip.setdefault(
        ip,
        []
    ).append(
        agora
    )

    _tentativas_login_email.setdefault(
        email,
        []
    ).append(
        agora
    )


def limpar_tentativas_login(
    ip,
    email
):

    _tentativas_login_ip.pop(
        ip,
        None
    )

    _tentativas_login_email.pop(
        email,
        None
    )

def role_required(*roles):

    def decorator(func):

        @wraps(func)
        def wrapper(*args, **kwargs):

            if "usuario_id" not in session:

                flash(
                    "Faça login para continuar.",
                    "warning"
                )

                return redirect(
                    url_for("login")
                )

            if session.get(
                "usuario_tipo"
            ) not in roles:

                flash(
                    "Você não possui permissão para acessar esta página.",
                    "danger"
                )

                tipo = session.get(
                    "usuario_tipo"
                )

                if tipo == "funcionario":

                    return redirect(
                        url_for(
                            "dashboard_funcionario"
                        )
                    )

                if tipo == "responsavel":

                    return redirect(
                        url_for(
                            "dashboard_responsavel"
                        )
                    )

                if tipo == "admin":

                    return redirect(
                        url_for(
                            "dashboard_admin"
                        )
                    )

                return redirect(
                    url_for("login")
                )

            return func(*args, **kwargs)

        return wrapper

    return decorator


# ============================================================
# FUNÇÕES AUXILIARES
# ============================================================


def enviar_email_recuperacao(
    destinatario,
    nome_usuario,
    link_recuperacao
):

    destinatario = (
        destinatario or ""
    ).strip().lower()

    nome_usuario = (
        nome_usuario or ""
    ).strip()

    link_recuperacao = (
        link_recuperacao or ""
    ).strip()

    if not destinatario:
        raise ValueError(
            "Destinatário de e-mail inválido."
        )

    if not link_recuperacao:
        raise ValueError(
            "Link de recuperação inválido."
        )

    if (
        not SMTP_HOST
        or not SMTP_USUARIO
        or not SMTP_SENHA
        or not EMAIL_REMETENTE
    ):
        raise RuntimeError(
            "Configuração SMTP incompleta."
        )

    nome_seguro = escape(
        nome_usuario
    )

    link_seguro = escape(
        link_recuperacao
    )

    mensagem = EmailMessage()

    mensagem["Subject"] = (
        "Ponto Miro - Recuperação de senha"
    )

    mensagem["From"] = (
        EMAIL_REMETENTE
    )

    mensagem["To"] = (
        destinatario
    )

    mensagem.set_content(
        f"""
Olá, {nome_usuario}.

Recebemos uma solicitação para redefinir a senha da sua conta no Ponto Miro.

Acesse o link abaixo para criar uma nova senha:

{link_recuperacao}

Este link é válido por 30 minutos e pode ser utilizado apenas uma vez.

Caso você não tenha solicitado a recuperação de senha, ignore este e-mail.

Atenciosamente,
Equipe Ponto Miro
""".strip()
    )

    mensagem.add_alternative(
        f"""
<!DOCTYPE html>
<html lang="pt-BR">

<body
    style="
        margin: 0;
        padding: 30px;
        background: #f3f4f8;
        font-family: Arial, Helvetica, sans-serif;
        color: #111827;
    "
>

    <div
        style="
            max-width: 560px;
            margin: 0 auto;
            background: #ffffff;
            border-radius: 12px;
            padding: 32px;
            box-sizing: border-box;
        "
    >

        <h1
            style="
                margin: 0 0 20px;
                font-size: 24px;
            "
        >
            Ponto
            <span
                style="
                    color: #00cfc5;
                "
            >
                Miro
            </span>
        </h1>

        <p>
            Olá,
            <strong>
                {nome_seguro}
            </strong>.
        </p>

        <p>
            Recebemos uma solicitação para
            redefinir a senha da sua conta.
        </p>

        <p>
            Clique no botão abaixo para
            criar uma nova senha:
        </p>

        <p
            style="
                margin: 28px 0;
            "
        >

            <a
                href="{link_seguro}"
                style="
                    display: inline-block;
                    padding: 13px 22px;
                    background: #00f0e5;
                    color: #000000;
                    text-decoration: none;
                    border-radius: 8px;
                    font-weight: 700;
                "
            >
                Redefinir minha senha
            </a>

        </p>

        <p
            style="
                font-size: 13px;
                color: #6b7280;
            "
        >
            Este link é válido por 30 minutos
            e pode ser utilizado apenas uma vez.
        </p>

        <p
            style="
                font-size: 13px;
                color: #6b7280;
            "
        >
            Caso você não tenha solicitado
            a recuperação de senha, ignore
            este e-mail.
        </p>

        <p
            style="
                margin-top: 28px;
                font-size: 13px;
                color: #6b7280;
            "
        >
            Equipe Ponto Miro
        </p>

    </div>

</body>

</html>
""",
        subtype="html"
    )

    try:

        if SMTP_PORT == 465:

            with smtplib.SMTP_SSL(
                SMTP_HOST,
                SMTP_PORT,
                timeout=15
            ) as servidor:

                servidor.login(
                    SMTP_USUARIO,
                    SMTP_SENHA
                )

                servidor.send_message(
                    mensagem
                )

        else:

            with smtplib.SMTP(
                SMTP_HOST,
                SMTP_PORT,
                timeout=15
            ) as servidor:

                servidor.ehlo()

                servidor.starttls()

                servidor.ehlo()

                servidor.login(
                    SMTP_USUARIO,
                    SMTP_SENHA
                )

                servidor.send_message(
                    mensagem
                )

    except Exception as erro:

        print(
            "Erro ao enviar e-mail de "
            f"recuperação: {erro}"
        )

        raise


def fechar_recursos(
    conexao=None,
    cursor=None
):

    try:

        if cursor:

            cursor.close()

    except Exception:

        pass

    try:

        if conexao:

            conexao.close()

    except Exception:

        pass

def obter_token_recuperacao(
    token
):

    conexao = None
    cursor = None

    try:

        token = (
            token or ""
        ).strip()

        if not token:
            return None

        try:

            agora_oficial = (
                obter_horario_oficial()
            )

        except Exception as erro:

            print(
                "Erro ao obter horário oficial "
                f"na recuperação: {erro}"
            )

            return None

        conexao = get_connection()

        cursor = conexao.cursor(
            dictionary=True
        )

        cursor.execute(
            """
            SELECT
                rs.id,
                rs.usuario_id,
                rs.token,
                rs.expira_em,
                rs.usado,

                u.nome,
                u.email,
                u.ativo

            FROM recuperacao_senha rs

            INNER JOIN usuarios u
                ON u.id = rs.usuario_id

            WHERE rs.token = %s
              AND rs.usado = 0
              AND rs.expira_em > %s

            LIMIT 1
            """,
            (
                token,
                agora_oficial
            )
        )

        return cursor.fetchone()

    except Exception as erro:

        print(
            "Erro ao validar token de "
            f"recuperação: {erro}"
        )

        return None

    finally:

        fechar_recursos(
            conexao,
            cursor
        )

def formatar_minutos(minutos):

    if minutos is None:

        minutos = 0

    sinal = ""

    if minutos < 0:

        sinal = "-"

    minutos = abs(
        int(minutos)
    )

    horas = minutos // 60

    restantes = minutos % 60

    return (
        f"{sinal}"
        f"{horas}h "
        f"{restantes:02d}min"
    )


def calcular_saldo(
    minutos_trabalhados,
    carga_prevista
):

    return (
        minutos_trabalhados
        - carga_prevista
    )


def formatar_tipo_registro(
    tipo
):

    nomes = {

        "entrada":
            "Entrada",

        "inicio_intervalo":
            "Início do intervalo",

        "fim_intervalo":
            "Fim do intervalo",

        "saida":
            "Saída"
    }

    return nomes.get(
        tipo,
        tipo
    )


def obter_proxima_acao(
    registros
):

    if not registros:

        return "Entrada"

    tipos = [
        registro["tipo"]
        for registro in registros
    ]

    if "saida" in tipos:

        return "Jornada encerrada"

    ultimo_tipo = tipos[-1]

    if ultimo_tipo == "entrada":

        return "Início do intervalo"

    if ultimo_tipo == "inicio_intervalo":

        return "Fim do intervalo"

    if ultimo_tipo == "fim_intervalo":

        return "Saída"

    return "Entrada"


def calcular_horas_trabalhadas(
    registros,
    agora=None
):

    entrada = None
    inicio_intervalo = None
    fim_intervalo = None
    saida = None

    for registro in registros:

        tipo = registro["tipo"]

        horario = registro[
            "registrado_em"
        ]

        if tipo == "entrada":

            entrada = horario

        elif tipo == "inicio_intervalo":

            inicio_intervalo = horario

        elif tipo == "fim_intervalo":

            fim_intervalo = horario

        elif tipo == "saida":

            saida = horario

    if agora is None:

        agora = obter_horario_oficial()

    minutos_trabalhados = 0

    data_referencia = None

    if registros:

        data_referencia = (
            registros[0][
                "registrado_em"
            ].date()
        )

    eh_hoje = (
        data_referencia is not None
        and data_referencia == agora.date()
    )

    # ========================================================
    # PRIMEIRO PERÍODO
    # ========================================================

    if entrada:

        fim_primeiro_periodo = (
            inicio_intervalo
        )

        if (
            fim_primeiro_periodo
            is None
            and eh_hoje
        ):

            fim_primeiro_periodo = (
                agora
            )

        if fim_primeiro_periodo:

            diferenca = (
                fim_primeiro_periodo
                - entrada
            )

            minutos = int(
                diferenca.total_seconds()
                / 60
            )

            minutos_trabalhados += max(
                0,
                minutos
            )

    # ========================================================
    # SEGUNDO PERÍODO
    # ========================================================

    if fim_intervalo:

        fim_segundo_periodo = (
            saida
        )

        if (
            fim_segundo_periodo
            is None
            and eh_hoje
        ):

            fim_segundo_periodo = (
                agora
            )

        if fim_segundo_periodo:

            diferenca = (
                fim_segundo_periodo
                - fim_intervalo
            )

            minutos = int(
                diferenca.total_seconds()
                / 60
            )

            minutos_trabalhados += max(
                0,
                minutos
            )

    return minutos_trabalhados


def obter_carga_prevista(
    jornada
):

    if not jornada:

        return 0

    return jornada.get(
        "carga_diaria_minutos",
        0
    )


# ============================================================
# AUDITORIA
# ============================================================

def registrar_auditoria(
    usuario_id,
    acao,
    tabela,
    registro_id=None,
    dados_anteriores=None,
    dados_novos=None,
    descricao=None
):
    

    conexao = None
    cursor = None

    try:

        conexao = get_connection()

        cursor = conexao.cursor()

        anteriores_json = None
        novos_json = None

        if dados_anteriores is not None:

            anteriores_json = json.dumps(
                dados_anteriores,
                ensure_ascii=False,
                default=str
            )

        if dados_novos is not None:

            novos_json = json.dumps(
                dados_novos,
                ensure_ascii=False,
                default=str
            )

        cursor.execute(
            """
            INSERT INTO auditoria (
                usuario_id,
                acao,
                tabela,
                registro_id,
                dados_anteriores,
                dados_novos,
                descricao
            )
            VALUES (
                %s,
                %s,
                %s,
                %s,
                %s,
                %s,
                %s
            )
            """,
            (
                usuario_id,
                acao,
                tabela,
                registro_id,
                anteriores_json,
                novos_json,
                descricao
            )
        )

        conexao.commit()

    except Exception as erro:

        print(
            f"Erro ao registrar auditoria: {erro}"
        )

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def registrar_auditoria_transacional(
    cursor,
    usuario_id,
    acao,
    tabela,
    registro_id=None,
    dados_anteriores=None,
    dados_novos=None,
    descricao=None
):

    anteriores_json = None
    novos_json = None

    if dados_anteriores is not None:

        anteriores_json = json.dumps(
            dados_anteriores,
            ensure_ascii=False,
            default=str
        )

    if dados_novos is not None:

        novos_json = json.dumps(
            dados_novos,
            ensure_ascii=False,
            default=str
        )

    cursor.execute(
        """
        INSERT INTO auditoria (
            usuario_id,
            acao,
            tabela,
            registro_id,
            dados_anteriores,
            dados_novos,
            descricao
        )
        VALUES (
            %s,
            %s,
            %s,
            %s,
            %s,
            %s,
            %s
        )
        """,
        (
            usuario_id,
            acao,
            tabela,
            registro_id,
            anteriores_json,
            novos_json,
            descricao
        )
    )

def obter_auditoria(
    acao=None,
    tabela=None
):

    conexao = None
    cursor = None

    try:

        conexao = get_connection()

        cursor = conexao.cursor(
            dictionary=True
        )

        consulta = """
            SELECT
                a.id,
                a.usuario_id,
                a.acao,
                a.tabela,
                a.registro_id,
                a.dados_anteriores,
                a.dados_novos,
                a.descricao,
                a.criado_em,

                u.nome AS usuario_nome,
                u.email AS usuario_email

            FROM auditoria a

            LEFT JOIN usuarios u
                ON u.id = a.usuario_id

            WHERE 1 = 1
        """

        parametros = []

        acoes_validas = {
            "INSERT",
            "UPDATE",
            "DELETE",
            "LOGIN",
            "LOGOUT"
        }

        if (
            acao
            and acao in acoes_validas
        ):

            consulta += """
                AND a.acao = %s
            """

            parametros.append(
                acao
            )

        if tabela:

            consulta += """
                AND a.tabela LIKE %s
            """

            parametros.append(
                f"%{tabela.strip()}%"
            )

        consulta += """
            ORDER BY a.criado_em DESC
            LIMIT 300
        """

        cursor.execute(
            consulta,
            tuple(parametros)
        )

        registros = cursor.fetchall()

        for registro in registros:

            if registro[
                "dados_anteriores"
            ]:

                try:

                    dados = registro[
                        "dados_anteriores"
                    ]

                    if isinstance(
                        dados,
                        str
                    ):

                        dados = json.loads(
                            dados
                        )

                    registro[
                        "dados_anteriores"
                    ] = json.dumps(
                        dados,
                        ensure_ascii=False,
                        indent=2,
                        default=str
                    )

                except Exception:

                    registro[
                        "dados_anteriores"
                    ] = str(
                        registro[
                            "dados_anteriores"
                        ]
                    )

            if registro[
                "dados_novos"
            ]:

                try:

                    dados = registro[
                        "dados_novos"
                    ]

                    if isinstance(
                        dados,
                        str
                    ):

                        dados = json.loads(
                            dados
                        )

                    registro[
                        "dados_novos"
                    ] = json.dumps(
                        dados,
                        ensure_ascii=False,
                        indent=2,
                        default=str
                    )

                except Exception:

                    registro[
                        "dados_novos"
                    ] = str(
                        registro[
                            "dados_novos"
                        ]
                    )

        return registros

    except Exception as erro:

        print(
            f"Erro ao buscar auditoria: {erro}"
        )

        return []

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


# ============================================================
# JORNADAS
# ============================================================

def obter_jornada_atual(
    usuario_id,
    agora=None
):

    if agora is None:

        agora = obter_horario_oficial()

    data_referencia = agora.date()
    dia_semana = agora.isoweekday()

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
                j.id,
                j.nome,
                j.descricao,
                j.carga_diaria_minutos,
                uj.data_inicio,
                uj.data_fim

            FROM usuario_jornadas uj

            INNER JOIN jornadas j
                ON j.id = uj.jornada_id

            WHERE uj.usuario_id = %s

              AND uj.data_inicio <= %s

              AND (
                    uj.data_fim IS NULL
                    OR uj.data_fim >= %s
                  )

              AND j.ativo = 1

            ORDER BY uj.data_inicio DESC

            LIMIT 1
            """,
            (
                usuario_id,
                data_referencia,
                data_referencia
            )
        )

        jornada = cursor.fetchone()

        if not jornada:

            print(
                "Nenhuma jornada ativa "
                "encontrada para o usuário."
            )

            return None

        cursor.execute(
            """
            SELECT
                dia_semana,
                hora_entrada,
                hora_saida,
                inicio_intervalo,
                fim_intervalo,
                ativo

            FROM jornada_dias

            WHERE jornada_id = %s
              AND dia_semana = %s
              AND ativo = 1

            LIMIT 1
            """,
            (
                jornada["id"],
                dia_semana
            )
        )

        dia = cursor.fetchone()

        if not dia:

            print(
                "Nenhum horário encontrado "
                f"para a jornada "
                f"{jornada['id']} "
                f"no dia {dia_semana}."
            )

            return None

        jornada.update(
            dia
        )

        return jornada

    except Exception as erro:

        print(
            f"Erro ao buscar jornada atual: {erro}"
        )

        return None

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def obter_jornada_completa(
    usuario_id
):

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
                j.id,
                j.nome,
                j.descricao,
                j.carga_diaria_minutos,
                uj.data_inicio,
                uj.data_fim

            FROM usuario_jornadas uj

            INNER JOIN jornadas j
                ON j.id = uj.jornada_id

            WHERE uj.usuario_id = %s

              AND uj.data_inicio <= CURDATE()

              AND (
                    uj.data_fim IS NULL
                    OR uj.data_fim >= CURDATE()
                  )

              AND j.ativo = 1

            ORDER BY uj.data_inicio DESC

            LIMIT 1
            """,
            (
                usuario_id,
            )
        )

        jornada = cursor.fetchone()

        if not jornada:

            return None

        cursor.execute(
            """
            SELECT
                id,
                dia_semana,
                hora_entrada,
                hora_saida,
                inicio_intervalo,
                fim_intervalo,
                ativo

            FROM jornada_dias

            WHERE jornada_id = %s
              AND ativo = 1

            ORDER BY dia_semana
            """,
            (
                jornada["id"],
            )
        )

        dias = cursor.fetchall()

        nomes_dias = {

            1: "Segunda-feira",
            2: "Terça-feira",
            3: "Quarta-feira",
            4: "Quinta-feira",
            5: "Sexta-feira",
            6: "Sábado",
            7: "Domingo"
        }

        for dia in dias:

            dia[
                "nome_dia"
            ] = nomes_dias.get(
                dia["dia_semana"],
                str(
                    dia["dia_semana"]
                )
            )

        jornada["dias"] = dias

        jornada[
            "carga_formatada"
        ] = formatar_minutos(
            jornada[
                "carga_diaria_minutos"
            ]
        )

        return jornada

    except Exception as erro:

        print(
            f"Erro ao buscar jornada completa: {erro}"
        )

        return None

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def obter_jornadas():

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
                descricao,
                carga_diaria_minutos,
                ativo,
                criado_em,
                atualizado_em

            FROM jornadas

            ORDER BY nome ASC
            """
        )

        jornadas = cursor.fetchall()

        for jornada in jornadas:

            jornada[
                "carga_formatada"
            ] = formatar_minutos(
                jornada[
                    "carga_diaria_minutos"
                ]
            )

        return jornadas

    except Exception as erro:

        print(
            f"Erro ao buscar jornadas: {erro}"
        )

        return []

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def criar_jornada_banco(
    nome,
    descricao,
    carga_diaria,
    dados_dias
):

    conexao = None
    cursor = None

    try:

        nome = (
            nome or ""
        ).strip()

        descricao = (
            descricao or ""
        ).strip()

        if not nome:

            return (
                False,
                "Informe o nome da jornada."
            )

        if not carga_diaria:

            return (
                False,
                "Informe a carga diária."
            )

        try:

            carga_horas = float(
                carga_diaria
            )

        except (
            ValueError,
            TypeError
        ):

            return (
                False,
                "A carga diária deve ser um número válido."
            )

        # ====================================================
        # VALIDAÇÃO DA CARGA DIÁRIA
        # ====================================================

        if carga_horas < 0.5:

            return (
                False,
                "A carga diária deve ser de pelo menos 0,5 hora."
            )

        if carga_horas > 24:

            return (
                False,
                "A carga diária não pode ultrapassar 24 horas."
            )

        carga_minutos = int(
            carga_horas * 60
        )

        if carga_minutos <= 0:

            return (
                False,
                "A carga diária deve ser maior que zero."
            )

        # ====================================================
        # DIAS DA JORNADA
        # ====================================================

        if not dados_dias:

            return (
                False,
                "Ative pelo menos um dia da jornada."
            )

        # ====================================================
        # VALIDAÇÃO DOS DIAS E HORÁRIOS
        # ====================================================

        dias_validos = set()

        for dia in dados_dias:

            dia_semana = dia.get(
                "dia_semana"
            )

            hora_entrada = (
                dia.get(
                    "hora_entrada",
                    ""
                )
                or ""
            ).strip()

            hora_saida = (
                dia.get(
                    "hora_saida",
                    ""
                )
                or ""
            ).strip()

            inicio_intervalo = (
                dia.get(
                    "inicio_intervalo",
                    ""
                )
                or ""
            ).strip()

            fim_intervalo = (
                dia.get(
                    "fim_intervalo",
                    ""
                )
                or ""
            ).strip()

            # -----------------------------------------------
            # Dia da semana
            # -----------------------------------------------

            if dia_semana not in range(1, 8):

                return (
                    False,
                    "Dia da semana inválido."
                )

            if dia_semana in dias_validos:

                return (
                    False,
                    "O mesmo dia da semana foi informado mais de uma vez."
                )

            dias_validos.add(
                dia_semana
            )

            # -----------------------------------------------
            # Entrada e saída
            # -----------------------------------------------

            if (
                not hora_entrada
                or not hora_saida
            ):

                return (
                    False,
                    (
                        "Informe entrada e saída "
                        f"para o dia {dia_semana}."
                    )
                )

            try:

                entrada = datetime.strptime(
                    hora_entrada,
                    "%H:%M"
                ).time()

                saida = datetime.strptime(
                    hora_saida,
                    "%H:%M"
                ).time()

            except ValueError:

                return (
                    False,
                    (
                        "Informe horários válidos "
                        f"para o dia {dia_semana}."
                    )
                )

            # -----------------------------------------------
            # Intervalo
            # -----------------------------------------------

            if (
                (
                    inicio_intervalo
                    and not fim_intervalo
                )
                or
                (
                    fim_intervalo
                    and not inicio_intervalo
                )
            ):

                return (
                    False,
                    (
                        "Informe os dois horários do intervalo "
                        f"para o dia {dia_semana}."
                    )
                )

            inicio = None
            fim = None

            if inicio_intervalo and fim_intervalo:

                try:

                    inicio = datetime.strptime(
                        inicio_intervalo,
                        "%H:%M"
                    ).time()

                    fim = datetime.strptime(
                        fim_intervalo,
                        "%H:%M"
                    ).time()

                except ValueError:

                    return (
                        False,
                        (
                            "Informe horários válidos para "
                            f"o intervalo do dia {dia_semana}."
                        )
                    )

            # -----------------------------------------------
            # Ordem cronológica
            # -----------------------------------------------

            if entrada >= saida:

                return (
                    False,
                    (
                        "A hora de entrada deve ser anterior "
                        f"à hora de saída no dia {dia_semana}."
                    )
                )

            if inicio is not None and fim is not None:

                if inicio <= entrada:

                    return (
                        False,
                        (
                            "O início do intervalo deve ocorrer "
                            f"depois da entrada no dia {dia_semana}."
                        )
                    )

                if fim <= inicio:

                    return (
                        False,
                        (
                            "O fim do intervalo deve ocorrer "
                            f"depois do início do intervalo "
                            f"no dia {dia_semana}."
                        )
                    )

                if fim >= saida:

                    return (
                        False,
                        (
                            "O fim do intervalo deve ocorrer "
                            f"antes da saída no dia {dia_semana}."
                        )
                    )

        # ====================================================
        # CRIAÇÃO DA JORNADA
        # ====================================================

        conexao = get_connection()

        cursor = conexao.cursor()

        cursor.execute(
            """
            INSERT INTO jornadas (
                nome,
                descricao,
                carga_diaria_minutos,
                ativo
            )
            VALUES (
                %s,
                %s,
                %s,
                1
            )
            """,
            (
                nome,
                descricao
                if descricao
                else None,
                carga_minutos
            )
        )

        jornada_id = (
            cursor.lastrowid
        )

        # ====================================================
        # CRIAÇÃO DOS HORÁRIOS
        # ====================================================

        for dia in dados_dias:

            cursor.execute(
                """
                INSERT INTO jornada_dias (
                    jornada_id,
                    dia_semana,
                    hora_entrada,
                    hora_saida,
                    inicio_intervalo,
                    fim_intervalo,
                    ativo
                )
                VALUES (
                    %s,
                    %s,
                    %s,
                    %s,
                    %s,
                    %s,
                    1
                )
                """,
                (
                    jornada_id,
                    dia["dia_semana"],
                    dia["hora_entrada"],
                    dia["hora_saida"],
                    dia["inicio_intervalo"]
                    if dia["inicio_intervalo"]
                    else None,
                    dia["fim_intervalo"]
                    if dia["fim_intervalo"]
                    else None
                )
            )

        # ====================================================
        # AUDITORIA
        # ====================================================

        registrar_auditoria_transacional(
            cursor,
            session.get(
                "usuario_id"
            ),
            "INSERT",
            "jornadas",
            jornada_id,
            None,
            {
                "nome":
                    nome,

                "descricao":
                    descricao,

                "carga_diaria_minutos":
                    carga_minutos,

                "dias":
                    dados_dias
            },
            "Nova jornada criada pelo administrador."
        )

        # ====================================================
        # COMMIT ÚNICO
        # ====================================================

        conexao.commit()

        return (
            True,
            "Jornada criada com sucesso."
        )

    except Exception as erro:

        if conexao:

            conexao.rollback()

        print(
            f"Erro ao criar jornada: {erro}"
        )

        return (
            False,
            "Não foi possível criar a jornada."
        )

    finally:

        fechar_recursos(
            conexao,
            cursor
        )

def duplicar_jornada_banco(
    jornada_id,
    novo_nome,
    nova_descricao
):

    conexao = None
    cursor = None

    try:

        novo_nome = (
            novo_nome or ""
        ).strip()

        nova_descricao = (
            nova_descricao or ""
        ).strip()

        if not novo_nome:

            return (
                False,
                "Informe o nome da nova jornada."
            )

        conexao = get_connection()

        cursor = conexao.cursor(
            dictionary=True
        )

        # ====================================================
        # JORNADA ORIGINAL
        # ====================================================

        cursor.execute(
            """
            SELECT
                id,
                nome,
                descricao,
                carga_diaria_minutos,
                ativo

            FROM jornadas

            WHERE id = %s

            LIMIT 1
            """,
            (
                jornada_id,
            )
        )

        jornada_original = (
            cursor.fetchone()
        )

        if not jornada_original:

            return (
                False,
                "Jornada original não encontrada."
            )

        # ====================================================
        # HORÁRIOS DA JORNADA ORIGINAL
        # ====================================================

        cursor.execute(
            """
            SELECT
                dia_semana,
                hora_entrada,
                hora_saida,
                inicio_intervalo,
                fim_intervalo,
                ativo

            FROM jornada_dias

            WHERE jornada_id = %s

            ORDER BY dia_semana
            """,
            (
                jornada_id,
            )
        )

        dias = cursor.fetchall()

        if not dias:

            return (
                False,
                (
                    "A jornada original não possui "
                    "horários configurados."
                )
            )

        # ====================================================
        # VALIDAÇÃO DOS DIAS
        # ====================================================

        dias_encontrados = set()

        for dia in dias:

            dia_semana = dia[
                "dia_semana"
            ]

            hora_entrada = (
                dia["hora_entrada"]
                or ""
            )

            hora_saida = (
                dia["hora_saida"]
                or ""
            )

            inicio_intervalo = (
                dia["inicio_intervalo"]
                or ""
            )

            fim_intervalo = (
                dia["fim_intervalo"]
                or ""
            )

            if dia_semana not in range(1, 8):

                return (
                    False,
                    (
                        "A jornada original possui "
                        "um dia da semana inválido."
                    )
                )

            if dia_semana in dias_encontrados:

                return (
                    False,
                    (
                        "A jornada original possui "
                        "dias duplicados."
                    )
                )

            dias_encontrados.add(
                dia_semana
            )

            if not hora_entrada or not hora_saida:

                return (
                    False,
                    (
                        "A jornada original possui "
                        "um dia sem entrada ou saída."
                    )
                )

            try:

                entrada = datetime.strptime(
                    str(hora_entrada),
                    "%H:%M"
                ).time()

                saida = datetime.strptime(
                    str(hora_saida),
                    "%H:%M"
                ).time()

            except ValueError:

                return (
                    False,
                    "A jornada original possui horários inválidos."
                )

            if (
                (
                    inicio_intervalo
                    and not fim_intervalo
                )
                or
                (
                    fim_intervalo
                    and not inicio_intervalo
                )
            ):

                return (
                    False,
                    (
                        "A jornada original possui "
                        "um intervalo incompleto."
                    )
                )

            inicio = None
            fim = None

            if inicio_intervalo and fim_intervalo:

                try:

                    inicio = datetime.strptime(
                        str(inicio_intervalo),
                        "%H:%M"
                    ).time()

                    fim = datetime.strptime(
                        str(fim_intervalo),
                        "%H:%M"
                    ).time()

                except ValueError:

                    return (
                        False,
                        (
                            "A jornada original possui "
                            "horários de intervalo inválidos."
                        )
                    )

            if entrada >= saida:

                return (
                    False,
                    (
                        "A jornada original possui "
                        "entrada posterior ou igual à saída."
                    )
                )

            if inicio is not None and fim is not None:

                if inicio <= entrada:

                    return (
                        False,
                        (
                            "A jornada original possui "
                            "início de intervalo inválido."
                        )
                    )

                if fim <= inicio:

                    return (
                        False,
                        (
                            "A jornada original possui "
                            "fim de intervalo inválido."
                        )
                    )

                if fim >= saida:

                    return (
                        False,
                        (
                            "A jornada original possui "
                            "fim de intervalo posterior "
                            "ou igual à saída."
                        )
                    )

        # ====================================================
        # CRIA NOVA JORNADA
        # ====================================================

        cursor.execute(
            """
            INSERT INTO jornadas (
                nome,
                descricao,
                carga_diaria_minutos,
                ativo
            )

            VALUES (
                %s,
                %s,
                %s,
                1
            )
            """,
            (
                novo_nome,
                nova_descricao
                if nova_descricao
                else None,
                jornada_original[
                    "carga_diaria_minutos"
                ]
            )
        )

        nova_jornada_id = (
            cursor.lastrowid
        )

        # ====================================================
        # COPIA OS HORÁRIOS
        # ====================================================

        for dia in dias:

            cursor.execute(
                """
                INSERT INTO jornada_dias (
                    jornada_id,
                    dia_semana,
                    hora_entrada,
                    hora_saida,
                    inicio_intervalo,
                    fim_intervalo,
                    ativo
                )

                VALUES (
                    %s,
                    %s,
                    %s,
                    %s,
                    %s,
                    %s,
                    %s
                )
                """,
                (
                    nova_jornada_id,
                    dia["dia_semana"],
                    dia["hora_entrada"],
                    dia["hora_saida"],
                    dia["inicio_intervalo"],
                    dia["fim_intervalo"],
                    dia["ativo"]
                )
            )

        # ====================================================
        # AUDITORIA NA MESMA TRANSAÇÃO
        # ====================================================

        registrar_auditoria_transacional(
            cursor,
            session.get(
                "usuario_id"
            ),
            "INSERT",
            "jornadas",
            nova_jornada_id,
            None,
            {
                "jornada_original_id":
                    jornada_id,

                "nome":
                    novo_nome,

                "descricao":
                    nova_descricao,

                "carga_diaria_minutos":
                    jornada_original[
                        "carga_diaria_minutos"
                    ],

                "dias":
                    dias
            },
            (
                "Nova jornada criada "
                f"a partir da jornada "
                f"'{jornada_original['nome']}'."
            )
        )

        # ====================================================
        # COMMIT ÚNICO
        # ====================================================

        conexao.commit()

        return (
            True,
            "Jornada duplicada com sucesso."
        )

    except Exception as erro:

        if conexao:

            conexao.rollback()

        print(
            f"Erro ao duplicar jornada: {erro}"
        )

        return (
            False,
            "Não foi possível duplicar a jornada."
        )

    finally:

        fechar_recursos(
            conexao,
            cursor
        )

def criar_token_recuperacao(
    email
):

    conexao = None
    cursor = None

    try:

        email = (
            email or ""
        ).strip().lower()

        if not email:

            return (
                False,
                None,
                None,
                "Informe o e-mail."
            )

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

        # Não revelar ao usuário se o e-mail
        # existe ou não no sistema.
        if not usuario:

            return (
                True,
                None,
                None,
                "Solicitação processada."
            )

        if not usuario["ativo"]:

            return (
                True,
                None,
                None,
                "Solicitação processada."
            )

        agora_oficial = (
            obter_horario_oficial()
        )

        expira_em = (
            agora_oficial
            + timedelta(
                minutes=30
            )
        )

        # Invalida tokens anteriores.
        cursor.execute(
            """
            UPDATE recuperacao_senha

            SET
                usado = 1

            WHERE usuario_id = %s
              AND usado = 0
            """,
            (
                usuario["id"],
            )
        )

        token = secrets.token_urlsafe(
            48
        )

        cursor.execute(
            """
            INSERT INTO recuperacao_senha (
                usuario_id,
                token,
                expira_em,
                usado
            )

            VALUES (
                %s,
                %s,
                %s,
                0
            )
            """,
            (
                usuario["id"],
                token,
                expira_em
            )
        )

        conexao.commit()

        return (
            True,
            token,
            usuario,
            "Solicitação processada."
        )

    except Exception as erro:

        if conexao:

            conexao.rollback()

        print(
            "Erro ao criar token de "
            f"recuperação: {erro}"
        )

        return (
            False,
            None,
            None,
            "Não foi possível iniciar "
            "a recuperação de senha."
        )

    finally:

        fechar_recursos(
            conexao,
            cursor
        )
        
# ============================================================
# REGISTROS DE PONTO
# ============================================================

def obter_registros_hoje(
    usuario_id,
    data_referencia=None
):

    if data_referencia is None:

        data_referencia = (
            obter_horario_oficial().date()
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
                usuario_id,
                tipo,
                registrado_em,
                observacao,
                criado_em

            FROM registros_ponto

            WHERE usuario_id = %s

              AND DATE(registrado_em)
                  = %s

            ORDER BY registrado_em ASC
            """,
            (
                usuario_id,
                data_referencia
            )
        )

        registros = cursor.fetchall()

        for registro in registros:

            descricao = (
                formatar_tipo_registro(
                    registro["tipo"]
                )
            )

            registro[
                "tipo_formatado"
            ] = descricao

            registro[
                "descricao"
            ] = descricao

        return registros

    except Exception as erro:

        print(
            f"Erro ao buscar registros de hoje: {erro}"
        )

        return []

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def obter_registros_funcionario_responsavel(
    responsavel_id,
    funcionario_id,
    data_referencia=None
):

    conexao = None
    cursor = None

    try:

        conexao = get_connection()

        cursor = conexao.cursor(
            dictionary=True
        )

        cursor.execute(
            """
            SELECT id

            FROM responsavel_funcionario

            WHERE responsavel_id = %s
              AND funcionario_id = %s

            LIMIT 1
            """,
            (
                responsavel_id,
                funcionario_id
            )
        )

        vinculo = cursor.fetchone()

        if not vinculo:

            return None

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
              AND tipo = 'funcionario'

            LIMIT 1
            """,
            (
                funcionario_id,
            )
        )

        funcionario = cursor.fetchone()

        if not funcionario:

            return None

        if data_referencia is None:

            data_referencia = (
                datetime.now().date()
            )

        cursor.execute(
            """
            SELECT
                rp.id,
                rp.usuario_id,
                rp.tipo,
                rp.registrado_em,
                rp.observacao,
                rp.criado_em

            FROM registros_ponto rp

            WHERE rp.usuario_id = %s
              AND DATE(rp.registrado_em) = %s

            ORDER BY rp.registrado_em ASC
            """,
            (
                funcionario_id,
                data_referencia
            )
        )

        registros = cursor.fetchall()

        for registro in registros:

            descricao = (
                formatar_tipo_registro(
                    registro["tipo"]
                )
            )

            registro[
                "tipo_formatado"
            ] = descricao

            registro[
                "descricao"
            ] = descricao

        return {
            "funcionario":
                funcionario,

            "registros":
                registros
        }

    except Exception as erro:

        print(
            "Erro ao buscar registros "
            "do funcionário para o responsável: "
            f"{erro}"
        )

        return None

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


# ============================================================
# USUÁRIOS
# ============================================================

def obter_usuarios():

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
                ativo,
                criado_em,
                atualizado_em

            FROM usuarios

            ORDER BY nome ASC
            """
        )

        return cursor.fetchall()

    except Exception as erro:

        print(
            f"Erro ao buscar usuários: {erro}"
        )

        return []

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def obter_usuario_por_id(
    usuario_id
):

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

        return cursor.fetchone()

    except Exception as erro:

        print(
            f"Erro ao buscar usuário: {erro}"
        )

        return None

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def criar_usuario_banco(
    nome,
    email,
    senha,
    tipo
):

    conexao = None
    cursor = None

    try:

        tipos_validos = {
            "funcionario",
            "responsavel",
            "admin"
        }

        if tipo not in tipos_validos:

            return (
                False,
                "Tipo de usuário inválido."
            )

        nome = nome.strip()

        email = (
            email
            .strip()
            .lower()
        )

        if not nome:

            return (
                False,
                "Informe o nome."
            )

        if not email:

            return (
                False,
                "Informe o e-mail."
            )
        if not email_valido(email):

            return (
            False,
            "Informe um e-mail válido."
            )

        if not senha:

            return (
                False,
                "Informe a senha."
            )

        if len(senha) < 6:

            return (
                False,
                "A senha deve possuir pelo menos 6 caracteres."
            )

        conexao = get_connection()

        cursor = conexao.cursor(
            dictionary=True
        )

        cursor.execute(
            """
            SELECT id

            FROM usuarios

            WHERE email = %s

            LIMIT 1
            """,
            (
                email,
            )
        )

        existente = cursor.fetchone()

        if existente:

            return (
                False,
                "Este e-mail já está cadastrado."
            )

        senha_hash = (
            generate_password_hash(
                senha
            )
        )

        cursor.execute(
            """
            INSERT INTO usuarios (
                nome,
                email,
                senha,
                tipo,
                ativo
            )
            VALUES (
                %s,
                %s,
                %s,
                %s,
                1
            )
            """,
            (
                nome,
                email,
                senha_hash,
                tipo
            )
        )

        usuario_id = (
            cursor.lastrowid
        )

        conexao.commit()

        registrar_auditoria(
            session.get(
                "usuario_id"
            ),
            "INSERT",
            "usuarios",
            usuario_id,
            None,
            {
                "nome":
                    nome,

                "email":
                    email,

                "tipo":
                    tipo,

                "ativo":
                    1
            },
            "Novo usuário criado pelo administrador."
        )

        return (
            True,
            "Usuário criado com sucesso."
        )

    except Exception as erro:

        if conexao:

            conexao.rollback()

        print(
            f"Erro ao criar usuário: {erro}"
        )

        return (
            False,
            "Não foi possível criar o usuário."
        )

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


# ============================================================
# IMPORTAÇÃO DE FUNCIONÁRIOS POR CSV
# ============================================================

IMPORTACAO_CSV_MAX_LINHAS = 500
IMPORTACAO_CSV_MAX_TAMANHO = 2 * 1024 * 1024
IMPORTACAO_CSV_PREVIA_MINUTOS = 20



def diretorio_importacoes_csv():

    diretorio = os.path.join(
        app.instance_path,
        "importacoes_funcionarios"
    )

    os.makedirs(
        diretorio,
        exist_ok=True
    )

    return diretorio



def normalizar_cpf(cpf):

    return re.sub(
        r"\D",
        "",
        cpf or ""
    )



def validar_cpf(cpf):

    cpf = normalizar_cpf(cpf)

    if len(cpf) != 11:
        return False

    if cpf == cpf[0] * 11:
        return False

    soma = sum(
        int(cpf[indice]) * (10 - indice)
        for indice in range(9)
    )

    resto = soma % 11
    digito_1 = 0 if resto < 2 else 11 - resto

    if int(cpf[9]) != digito_1:
        return False

    soma = sum(
        int(cpf[indice]) * (11 - indice)
        for indice in range(10)
    )

    resto = soma % 11
    digito_2 = 0 if resto < 2 else 11 - resto

    return int(cpf[10]) == digito_2



def email_valido(email):

    return bool(
        re.fullmatch(
            r"[^@\s]+@[^@\s]+\.[^@\s]+",
            email or ""
        )
    )



def ler_csv_funcionarios(arquivo):

    if not arquivo:
        raise ValueError(
            "Selecione um arquivo CSV."
        )

    conteudo = arquivo.read()

    if not conteudo:
        raise ValueError(
            "O arquivo CSV está vazio."
        )

    if len(conteudo) > IMPORTACAO_CSV_MAX_TAMANHO:
        raise ValueError(
            "O arquivo CSV excede o limite de 2 MB."
        )

    try:
        texto = conteudo.decode(
            "utf-8-sig"
        )
    except UnicodeDecodeError as erro:
        raise ValueError(
            "O CSV deve estar codificado em UTF-8."
        ) from erro

    leitor = csv.DictReader(
        io.StringIO(texto),
        delimiter=";"
    )

    cabecalho_esperado = [
        "Nome",
        "CPF",
        "E-mail",
        "Setor",
        "Cargo"
    ]

    cabecalho = [
        (campo or "").strip()
        for campo in (leitor.fieldnames or [])
    ]

    if cabecalho != cabecalho_esperado:
        raise ValueError(
            "O cabeçalho deve ser exatamente: "
            "Nome;CPF;E-mail;Setor;Cargo"
        )

    linhas = []

    for numero_linha, linha in enumerate(
        leitor,
        start=2
    ):

        if not any(
            str(valor or "").strip()
            for valor in linha.values()
        ):
            continue

        if len(linhas) >= IMPORTACAO_CSV_MAX_LINHAS:
            raise ValueError(
                "O CSV pode conter no máximo "
                f"{IMPORTACAO_CSV_MAX_LINHAS} funcionários."
            )

        linhas.append({
            "linha": numero_linha,
            "nome": (linha.get("Nome") or "").strip(),
            "cpf": (linha.get("CPF") or "").strip(),
            "email": (
                (linha.get("E-mail") or "")
                .strip()
                .lower()
            ),
            "setor": (linha.get("Setor") or "").strip(),
            "cargo": (linha.get("Cargo") or "").strip()
        })

    if not linhas:
        raise ValueError(
            "O CSV não possui funcionários para importar."
        )

    return linhas



def validar_linhas_importacao(linhas):

    erros_globais = []

    emails_csv = set()
    cpfs_csv = set()

    for linha in linhas:

        linha["erros"] = []
        linha["cpf_normalizado"] = normalizar_cpf(
            linha["cpf"]
        )

        if not linha["nome"]:
            linha["erros"].append(
                "Nome não informado."
            )
        elif len(linha["nome"]) > 150:
            linha["erros"].append(
                "Nome excede 150 caracteres."
            )

        if not validar_cpf(
            linha["cpf_normalizado"]
        ):
            linha["erros"].append(
                "CPF inválido."
            )

        if not linha["email"]:
            linha["erros"].append(
                "E-mail não informado."
            )
        elif len(linha["email"]) > 150:
            linha["erros"].append(
                "E-mail excede 150 caracteres."
            )
        elif not email_valido(
            linha["email"]
        ):
            linha["erros"].append(
                "E-mail inválido."
            )

        if not linha["setor"]:
            linha["erros"].append(
                "Setor não informado."
            )
        elif len(linha["setor"]) > 100:
            linha["erros"].append(
                "Setor excede 100 caracteres."
            )

        if not linha["cargo"]:
            linha["erros"].append(
                "Cargo não informado."
            )
        elif len(linha["cargo"]) > 100:
            linha["erros"].append(
                "Cargo excede 100 caracteres."
            )

        email = linha["email"]
        cpf = linha["cpf_normalizado"]

        if email:
            if email in emails_csv:
                linha["erros"].append(
                    "E-mail duplicado no próprio CSV."
                )
            emails_csv.add(email)

        if cpf:
            if cpf in cpfs_csv:
                linha["erros"].append(
                    "CPF duplicado no próprio CSV."
                )
            cpfs_csv.add(cpf)

    conexao = None
    cursor = None

    try:

        conexao = get_connection()
        cursor = conexao.cursor(
            dictionary=True
        )

        cursor.execute(
            """
            SELECT LOWER(email) AS email
            FROM usuarios
            """
        )

        emails_existentes = {
            registro["email"]
            for registro in cursor.fetchall()
            if registro["email"]
        }

        cursor.execute(
            """
            SELECT cpf
            FROM funcionarios_dados
            """
        )

        cpfs_existentes = {
            registro["cpf"]
            for registro in cursor.fetchall()
            if registro["cpf"]
        }

    except Exception as erro:

        raise RuntimeError(
            "Não foi possível consultar os dados existentes "
            "para validar a importação."
        ) from erro

    finally:
        fechar_recursos(
            conexao,
            cursor
        )

    for linha in linhas:

        if linha["email"] in emails_existentes:
            linha["erros"].append(
                "E-mail já cadastrado no sistema."
            )

        if linha["cpf_normalizado"] in cpfs_existentes:
            linha["erros"].append(
                "CPF já cadastrado no sistema."
            )

        linha["valida"] = not linha["erros"]

        linha["status"] = (
            "Pronto para importar"
            if linha["valida"]
            else "Corrigir dados"
        )

    validas = sum(
        1 for linha in linhas
        if linha["valida"]
    )

    invalidas = len(linhas) - validas

    return (
        linhas,
        validas,
        invalidas,
        erros_globais
    )



def salvar_previa_importacao(linhas):

    previa_id = uuid.uuid4().hex

    caminho = os.path.join(
        diretorio_importacoes_csv(),
        f"{previa_id}.csv"
    )

    try:

        criada_em = (
            obter_horario_oficial()
        )

        with open(
            caminho,
            "w",
            encoding="utf-8",
            newline=""
        ) as arquivo:

            escritor = csv.writer(
                arquivo,
                delimiter=";"
            )

            escritor.writerow([
                "Nome",
                "CPF",
                "E-mail",
                "Setor",
                "Cargo"
            ])

            for linha in linhas:

                escritor.writerow([
                    linha["nome"],
                    linha["cpf_normalizado"],
                    linha["email"],
                    linha["setor"],
                    linha["cargo"]
                ])

        session[
            "importacao_csv_previa_id"
        ] = previa_id

        session[
            "importacao_csv_previa_criada_em"
        ] = criada_em.isoformat()

        return caminho

    except Exception:

        if os.path.isfile(caminho):

            try:

                os.remove(caminho)

            except OSError:

                pass

        session.pop(
            "importacao_csv_previa_id",
            None
        )

        session.pop(
            "importacao_csv_previa_criada_em",
            None
        )

        raise


def carregar_previa_importacao():

    previa_id = session.get(
        "importacao_csv_previa_id"
    )

    criada_em_texto = session.get(
        "importacao_csv_previa_criada_em"
    )

    if not previa_id or not criada_em_texto:

        return None

    try:

        criada_em = (
            datetime.fromisoformat(
                criada_em_texto
            )
        )

    except ValueError:

        limpar_previa_importacao()

        return None

    caminho = os.path.join(
        diretorio_importacoes_csv(),
        f"{previa_id}.csv"
    )

    if not os.path.isfile(caminho):

        session.pop(
            "importacao_csv_previa_id",
            None
        )

        session.pop(
            "importacao_csv_previa_criada_em",
            None
        )

        return None

    try:

        agora = obter_horario_oficial()

    except Exception:

        # Não apaga a prévia apenas porque
        # o serviço de horário está indisponível.
        return None

    if agora < criada_em:

        limpar_previa_importacao()

        return None

    if (
        agora - criada_em
    ).total_seconds() > (
        IMPORTACAO_CSV_PREVIA_MINUTOS * 60
    ):

        limpar_previa_importacao()

        return None

    return caminho



def limpar_previa_importacao():

    caminho = None

    previa_id = session.pop(
        "importacao_csv_previa_id",
        None
    )

    session.pop(
        "importacao_csv_previa_criada_em",
        None
    )

    if previa_id:
        caminho = os.path.join(
            diretorio_importacoes_csv(),
            f"{previa_id}.csv"
        )

    if caminho and os.path.isfile(caminho):
        try:
            os.remove(caminho)
        except OSError:
            pass

    return None



def ler_previa_salva(caminho):

    with open(
        caminho,
        "rb"
    ) as arquivo:
        dados = io.BytesIO(
            arquivo.read()
        )

    return ler_csv_funcionarios(
        dados
    )



def importar_funcionarios_banco(linhas):

    conexao = None
    cursor = None
    credenciais = []
    usuarios_importados = []

    try:

        conexao = get_connection()
        cursor = conexao.cursor()

        for linha in linhas:

            senha_temporaria = secrets.token_urlsafe(
                12
            )

            senha_hash = generate_password_hash(
                senha_temporaria
            )

            cursor.execute(
                """
                INSERT INTO usuarios (
                    nome,
                    email,
                    senha,
                    tipo,
                    ativo
                )
                VALUES (
                    %s,
                    %s,
                    %s,
                    'funcionario',
                    1
                )
                """,
                (
                    linha["nome"],
                    linha["email"],
                    senha_hash
                )
            )

            usuario_id = cursor.lastrowid

            cursor.execute(
                """
                INSERT INTO funcionarios_dados (
                    usuario_id,
                    cpf,
                    setor,
                    cargo
                )
                VALUES (
                    %s,
                    %s,
                    %s,
                    %s
                )
                """,
                (
                    usuario_id,
                    linha["cpf_normalizado"],
                    linha["setor"],
                    linha["cargo"]
                )
            )

            usuarios_importados.append({
                "usuario_id": usuario_id,
                "nome": linha["nome"],
                "email": linha["email"],
                "cpf": linha["cpf_normalizado"],
                "setor": linha["setor"],
                "cargo": linha["cargo"]
            })

            credenciais.append({
                "nome": linha["nome"],
                "email": linha["email"],
                "senha_temporaria": senha_temporaria
            })

        conexao.commit()

        for usuario in usuarios_importados:

            registrar_auditoria(
                session.get(
                    "usuario_id"
                ),
                "INSERT",
                "usuarios",
                usuario["usuario_id"],
                None,
                {
                    "nome": usuario["nome"],
                    "email": usuario["email"],
                    "tipo": "funcionario",
                    "cpf": usuario["cpf"],
                    "setor": usuario["setor"],
                    "cargo": usuario["cargo"],
                    "ativo": 1
                },
                "Funcionário importado por arquivo CSV."
            )

        return (
            True,
            credenciais,
            len(usuarios_importados),
            "Importação concluída com sucesso."
        )

    except Exception as erro:

        if conexao:
            conexao.rollback()

        print(
            "Erro na importação de funcionários: "
            f"{erro}"
        )

        return (
            False,
            [],
            0,
            "Não foi possível concluir a importação. "
            "Nenhum funcionário foi alterado."
        )

    finally:
        fechar_recursos(
            conexao,
            cursor
        )


# ============================================================
# RESPONSÁVEIS E FUNCIONÁRIOS
# ============================================================

def obter_funcionarios_responsavel(
    responsavel_id
):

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
                u.id,
                u.nome,
                u.email,
                u.ativo

            FROM responsavel_funcionario rf

            INNER JOIN usuarios u
                ON u.id = rf.funcionario_id

            WHERE rf.responsavel_id = %s
              AND u.tipo = 'funcionario'

            ORDER BY u.nome ASC
            """,
            (
                responsavel_id,
            )
        )

        return cursor.fetchall()

    except Exception as erro:

        print(
            "Erro ao buscar funcionários "
            "do responsável: "
            f"{erro}"
        )

        return []

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def obter_responsaveis():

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
                ativo

            FROM usuarios

            WHERE tipo = 'responsavel'
              AND ativo = 1

            ORDER BY nome ASC
            """
        )

        return cursor.fetchall()

    except Exception as erro:

        print(
            f"Erro ao buscar responsáveis: {erro}"
        )

        return []

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def obter_funcionarios_admin():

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
                ativo

            FROM usuarios

            WHERE tipo = 'funcionario'
              AND ativo = 1

            ORDER BY nome ASC
            """
        )

        return cursor.fetchall()

    except Exception as erro:

        print(
            f"Erro ao buscar funcionários: {erro}"
        )

        return []

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


# ============================================================
# VÍNCULOS
# ============================================================

def obter_vinculos():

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
                rf.id,
                rf.responsavel_id,
                rf.funcionario_id,
                rf.criado_em,

                r.nome AS responsavel_nome,
                r.email AS responsavel_email,

                f.nome AS funcionario_nome,
                f.email AS funcionario_email

            FROM responsavel_funcionario rf

            INNER JOIN usuarios r
                ON r.id = rf.responsavel_id

            INNER JOIN usuarios f
                ON f.id = rf.funcionario_id

            ORDER BY rf.criado_em DESC
            """
        )

        return cursor.fetchall()

    except Exception as erro:

        print(
            f"Erro ao buscar vínculos: {erro}"
        )

        return []

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def criar_vinculo_banco(
    responsavel_id,
    funcionario_id
):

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
                tipo,
                ativo

            FROM usuarios

            WHERE id = %s

            LIMIT 1
            """,
            (
                responsavel_id,
            )
        )

        responsavel = cursor.fetchone()

        if not responsavel:

            return (
                False,
                "Responsável não encontrado."
            )

        if responsavel[
            "tipo"
        ] != "responsavel":

            return (
                False,
                "O usuário selecionado não é um responsável."
            )

        if not responsavel[
            "ativo"
        ]:

            return (
                False,
                "O responsável está desativado."
            )

        cursor.execute(
            """
            SELECT
                id,
                nome,
                tipo,
                ativo

            FROM usuarios

            WHERE id = %s

            LIMIT 1
            """,
            (
                funcionario_id,
            )
        )

        funcionario = cursor.fetchone()

        if not funcionario:

            return (
                False,
                "Funcionário não encontrado."
            )

        if funcionario[
            "tipo"
        ] != "funcionario":

            return (
                False,
                "O usuário selecionado não é um funcionário."
            )

        if not funcionario[
            "ativo"
        ]:

            return (
                False,
                "O funcionário está desativado."
            )

        cursor.execute(
            """
            SELECT id

            FROM responsavel_funcionario

            WHERE responsavel_id = %s
              AND funcionario_id = %s

            LIMIT 1
            """,
            (
                responsavel_id,
                funcionario_id
            )
        )

        existente = cursor.fetchone()

        if existente:

            return (
                False,
                "Este vínculo já existe."
            )

        cursor.execute(
            """
            INSERT INTO responsavel_funcionario (
                responsavel_id,
                funcionario_id
            )
            VALUES (
                %s,
                %s
            )
            """,
            (
                responsavel_id,
                funcionario_id
            )
        )

        vinculo_id = (
            cursor.lastrowid
        )

        conexao.commit()

        registrar_auditoria(
            session.get(
                "usuario_id"
            ),
            "INSERT",
            "responsavel_funcionario",
            vinculo_id,
            None,
            {
                "responsavel_id":
                    responsavel_id,

                "funcionario_id":
                    funcionario_id
            },
            "Novo vínculo entre responsável e funcionário criado."
        )

        return (
            True,
            "Vínculo criado com sucesso."
        )

    except Exception as erro:

        if conexao:

            conexao.rollback()

        print(
            f"Erro ao criar vínculo: {erro}"
        )

        return (
            False,
            "Não foi possível criar o vínculo."
        )

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def remover_vinculo_banco(
    vinculo_id
):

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
                responsavel_id,
                funcionario_id

            FROM responsavel_funcionario

            WHERE id = %s

            LIMIT 1
            """,
            (
                vinculo_id,
            )
        )

        vinculo = cursor.fetchone()

        if not vinculo:

            return (
                False,
                "Vínculo não encontrado."
            )

        cursor.execute(
            """
            DELETE FROM responsavel_funcionario

            WHERE id = %s
            """,
            (
                vinculo_id,
            )
        )

        conexao.commit()

        registrar_auditoria(
            session.get(
                "usuario_id"
            ),
            "DELETE",
            "responsavel_funcionario",
            vinculo_id,
            {
                "responsavel_id":
                    vinculo[
                        "responsavel_id"
                    ],

                "funcionario_id":
                    vinculo[
                        "funcionario_id"
                    ]
            },
            None,
            "Vínculo entre responsável e funcionário removido."
        )

        return (
            True,
            "Vínculo removido com sucesso."
        )

    except Exception as erro:

        if conexao:

            conexao.rollback()

        print(
            f"Erro ao remover vínculo: {erro}"
        )

        return (
            False,
            "Não foi possível remover o vínculo."
        )

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def obter_vinculos_jornada():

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
                uj.id,
                uj.usuario_id,
                uj.jornada_id,
                uj.data_inicio,
                uj.data_fim,

                u.nome AS funcionario_nome,
                u.email AS funcionario_email,

                j.nome AS jornada_nome,
                j.carga_diaria_minutos

            FROM usuario_jornadas uj

            INNER JOIN usuarios u
                ON u.id = uj.usuario_id

            INNER JOIN jornadas j
                ON j.id = uj.jornada_id

            WHERE u.tipo = 'funcionario'

            ORDER BY
                u.nome ASC,
                uj.data_inicio DESC
            """
        )

        return cursor.fetchall()

    except Exception as erro:

        print(
            "Erro ao buscar vínculos de jornada: "
            f"{erro}"
        )

        return []

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def criar_vinculo_jornada_banco(
    usuario_id,
    jornada_id,
    data_inicio,
    data_fim=None
):

    conexao = None
    cursor = None

    try:

        try:
            data_inicio_obj = datetime.strptime(
                data_inicio,
                "%Y-%m-%d"
            ).date()

        except (
            ValueError,
            TypeError
        ):

            return (
                False,
                "A data de início é inválida."
            )

        data_fim_obj = None

        if data_fim:

            try:
                data_fim_obj = datetime.strptime(
                    data_fim,
                    "%Y-%m-%d"
                ).date()

            except (
                ValueError,
                TypeError
            ):

                return (
                    False,
                    "A data de término é inválida."
                )

            if data_fim_obj < data_inicio_obj:

                return (
                    False,
                    "A data de término não pode ser anterior à data de início."
                )

        conexao = get_connection()

        cursor = conexao.cursor(
            dictionary=True
        )

        cursor.execute(
            """
            SELECT
                id,
                nome,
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

        funcionario = cursor.fetchone()

        if not funcionario:

            return (
                False,
                "Funcionário não encontrado."
            )

        if funcionario["tipo"] != "funcionario":

            return (
                False,
                "O usuário selecionado não é um funcionário."
            )

        if not funcionario["ativo"]:

            return (
                False,
                "O funcionário está desativado."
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

            return (
                False,
                "Jornada não encontrada."
            )

        if not jornada["ativo"]:

            return (
                False,
                "A jornada selecionada está desativada."
            )

        cursor.execute(
            """
            SELECT
                id,
                jornada_id,
                data_inicio,
                data_fim

            FROM usuario_jornadas

            WHERE usuario_id = %s

              AND data_inicio <= %s

              AND (
                    data_fim IS NULL
                    OR data_fim >= %s
                  )

            LIMIT 1
            """,
            (
                usuario_id,
                data_fim_obj or data_inicio_obj,
                data_inicio_obj
            )
        )

        if cursor.fetchone():

            return (
                False,
                (
                    "Já existe uma jornada vinculada ao "
                    "funcionário no período informado."
                )
            )

        cursor.execute(
            """
            SELECT
                id

            FROM usuario_jornadas

            WHERE usuario_id = %s

              AND jornada_id = %s

              AND data_inicio = %s

            LIMIT 1
            """,
            (
                usuario_id,
                jornada_id,
                data_inicio_obj
            )
        )

        if cursor.fetchone():

            return (
                False,
                "Este vínculo já existe."
            )

        cursor.execute(
            """
            INSERT INTO usuario_jornadas (
                usuario_id,
                jornada_id,
                data_inicio,
                data_fim
            )

            VALUES (
                %s,
                %s,
                %s,
                %s
            )
            """,
            (
                usuario_id,
                jornada_id,
                data_inicio_obj,
                data_fim_obj
            )
        )

        vinculo_id = cursor.lastrowid

        conexao.commit()

        registrar_auditoria(
            session.get(
                "usuario_id"
            ),
            "INSERT",
            "usuario_jornadas",
            vinculo_id,
            None,
            {
                "usuario_id":
                    usuario_id,

                "jornada_id":
                    jornada_id,

                "data_inicio":
                    data_inicio_obj,

                "data_fim":
                    data_fim_obj
            },
            (
                "Vínculo de jornada criado "
                f"para o funcionário '{funcionario['nome']}'."
            )
        )

        return (
            True,
            "Vínculo de jornada criado com sucesso."
        )

    except Exception as erro:

        if conexao:

            conexao.rollback()

        print(
            "Erro ao criar vínculo de jornada: "
            f"{erro}"
        )

        return (
            False,
            "Não foi possível criar o vínculo de jornada."
        )

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def encerrar_vinculo_jornada_banco(
    vinculo_id,
    data_fim
):

    conexao = None
    cursor = None

    try:

        try:
            data_fim_obj = datetime.strptime(
                data_fim,
                "%Y-%m-%d"
            ).date()

        except (
            ValueError,
            TypeError
        ):

            return (
                False,
                "A data de término é inválida."
            )

        conexao = get_connection()

        cursor = conexao.cursor(
            dictionary=True
        )

        cursor.execute(
            """
            SELECT
                uj.id,
                uj.usuario_id,
                uj.jornada_id,
                uj.data_inicio,
                uj.data_fim,

                u.nome AS funcionario_nome,
                j.nome AS jornada_nome

            FROM usuario_jornadas uj

            INNER JOIN usuarios u
                ON u.id = uj.usuario_id

            INNER JOIN jornadas j
                ON j.id = uj.jornada_id

            WHERE uj.id = %s

            LIMIT 1
            """,
            (
                vinculo_id,
            )
        )

        vinculo = cursor.fetchone()

        if not vinculo:

            return (
                False,
                "Vínculo de jornada não encontrado."
            )

        if vinculo["data_fim"] is not None:

            return (
                False,
                "Este vínculo já possui uma data de término."
            )

        if data_fim_obj < vinculo["data_inicio"]:

            return (
                False,
                (
                    "A data de término não pode ser anterior "
                    "à data de início do vínculo."
                )
            )

        cursor.execute(
            """
            UPDATE usuario_jornadas

            SET data_fim = %s

            WHERE id = %s
            """,
            (
                data_fim_obj,
                vinculo_id
            )
        )

        conexao.commit()

        registrar_auditoria(
            session.get(
                "usuario_id"
            ),
            "UPDATE",
            "usuario_jornadas",
            vinculo_id,
            {
                "usuario_id":
                    vinculo["usuario_id"],

                "jornada_id":
                    vinculo["jornada_id"],

                "data_inicio":
                    vinculo["data_inicio"],

                "data_fim":
                    None
            },
            {
                "usuario_id":
                    vinculo["usuario_id"],

                "jornada_id":
                    vinculo["jornada_id"],

                "data_inicio":
                    vinculo["data_inicio"],

                "data_fim":
                    data_fim_obj
            },
            (
                "Vínculo de jornada encerrado "
                f"para o funcionário "
                f"'{vinculo['funcionario_nome']}'."
            )
        )

        return (
            True,
            "Vínculo de jornada encerrado com sucesso."
        )

    except Exception as erro:

        if conexao:

            conexao.rollback()

        print(
            "Erro ao encerrar vínculo "
            f"de jornada: {erro}"
        )

        return (
            False,
            "Não foi possível encerrar o vínculo."
        )

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def trocar_vinculo_jornada_banco(
    usuario_id,
    nova_jornada_id,
    nova_data_inicio
):

    conexao = None
    cursor = None

    try:

        try:

            data_inicio_obj = datetime.strptime(
                nova_data_inicio,
                "%Y-%m-%d"
            ).date()

        except (
            ValueError,
            TypeError
        ):

            return (
                False,
                "A data de início da nova jornada é inválida."
            )

        conexao = get_connection()

        cursor = conexao.cursor(
            dictionary=True
        )

        # ====================================================
        # FUNCIONÁRIO
        # ====================================================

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

        funcionario = cursor.fetchone()

        if not funcionario:

            return (
                False,
                "Funcionário não encontrado."
            )

        if funcionario["tipo"] != "funcionario":

            return (
                False,
                "O usuário selecionado não é um funcionário."
            )

        if not funcionario["ativo"]:

            return (
                False,
                "O funcionário está desativado."
            )

        # ====================================================
        # NOVA JORNADA
        # ====================================================

        cursor.execute(
            """
            SELECT
                id,
                nome,
                carga_diaria_minutos,
                ativo

            FROM jornadas

            WHERE id = %s

            LIMIT 1
            """,
            (
                nova_jornada_id,
            )
        )

        nova_jornada = cursor.fetchone()

        if not nova_jornada:

            return (
                False,
                "Jornada não encontrada."
            )

        if not nova_jornada["ativo"]:

            return (
                False,
                "A nova jornada está desativada."
            )

        # ====================================================
        # JORNADA ATUAL
        # ====================================================

        cursor.execute(
            """
            SELECT
                uj.id,
                uj.usuario_id,
                uj.jornada_id,
                uj.data_inicio,
                uj.data_fim,

                j.nome AS jornada_nome

            FROM usuario_jornadas uj

            INNER JOIN jornadas j
                ON j.id = uj.jornada_id

            WHERE uj.usuario_id = %s

              AND uj.data_fim IS NULL

            ORDER BY uj.data_inicio DESC

            LIMIT 1

            FOR UPDATE
            """,
            (
                usuario_id,
            )
        )

        jornada_atual = cursor.fetchone()

        if not jornada_atual:

            return (
                False,
                "O funcionário não possui uma jornada vigente."
            )

        if (
            jornada_atual["jornada_id"]
            == nova_jornada_id
        ):

            return (
                False,
                "A nova jornada é igual à jornada atual."
            )

        if (
            data_inicio_obj
            <= jornada_atual["data_inicio"]
        ):

            return (
                False,
                (
                    "A nova jornada deve começar depois "
                    "do início da jornada atual."
                )
            )

        # ====================================================
        # VERIFICA SOBREPOSIÇÃO COM OUTROS VÍNCULOS
        # ====================================================

        cursor.execute(
            """
            SELECT
                id,
                jornada_id,
                data_inicio,
                data_fim

            FROM usuario_jornadas

            WHERE usuario_id = %s

              AND id <> %s

              AND data_inicio <= %s

              AND (
                    data_fim IS NULL
                    OR data_fim >= %s
                  )

            LIMIT 1
            """,
            (
                usuario_id,
                jornada_atual["id"],
                data_inicio_obj,
                data_inicio_obj
            )
        )

        conflito = cursor.fetchone()

        if conflito:

            return (
                False,
                (
                    "Já existe outro vínculo de jornada "
                    "que entra em conflito com a data informada."
                )
            )

        # ====================================================
        # ENCERRA JORNADA ATUAL
        # ====================================================

        data_fim_atual = (
            data_inicio_obj
            - timedelta(days=1)
        )

        cursor.execute(
            """
            UPDATE usuario_jornadas

            SET
                data_fim = %s

            WHERE id = %s
            """,
            (
                data_fim_atual,
                jornada_atual["id"]
            )
        )

        # ====================================================
        # CRIA NOVA JORNADA
        # ====================================================

        cursor.execute(
            """
            INSERT INTO usuario_jornadas (
                usuario_id,
                jornada_id,
                data_inicio,
                data_fim
            )

            VALUES (
                %s,
                %s,
                %s,
                NULL
            )
            """,
            (
                usuario_id,
                nova_jornada_id,
                data_inicio_obj
            )
        )

        novo_vinculo_id = (
            cursor.lastrowid
        )

        # ====================================================
        # AUDITORIA NA MESMA TRANSAÇÃO
        # ====================================================

        registrar_auditoria_transacional(
            cursor,
            session.get(
                "usuario_id"
            ),
            "UPDATE",
            "usuario_jornadas",
            novo_vinculo_id,
            {
                "usuario_id":
                    usuario_id,

                "jornada_anterior_id":
                    jornada_atual["jornada_id"],

                "jornada_anterior_nome":
                    jornada_atual["jornada_nome"],

                "data_inicio_anterior":
                    jornada_atual["data_inicio"],

                "data_fim_anterior":
                    None
            },
            {
                "usuario_id":
                    usuario_id,

                "nova_jornada_id":
                    nova_jornada_id,

                "nova_jornada_nome":
                    nova_jornada["nome"],

                "data_inicio":
                    data_inicio_obj,

                "data_fim":
                    None
            },
            (
                "Jornada do funcionário "
                f"'{funcionario['nome']}' alterada "
                f"de '{jornada_atual['jornada_nome']}' "
                f"para '{nova_jornada['nome']}'."
            )
        )

        # ====================================================
        # COMMIT ÚNICO
        # ====================================================

        conexao.commit()

        return (
            True,
            (
                "Jornada alterada com sucesso."
            )
        )

    except Exception as erro:

        if conexao:

            conexao.rollback()

        print(
            "Erro ao trocar vínculo de jornada: "
            f"{erro}"
        )

        return (
            False,
            "Não foi possível alterar a jornada."
        )

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


# ============================================================
# JUSTIFICATIVAS
# ============================================================

def obter_justificativas_usuario(
    usuario_id
):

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
                j.id,
                j.usuario_id,
                j.data_referencia,
                j.tipo,
                j.descricao,
                j.status,
                j.analisado_por,
                j.analisado_em,
                j.observacao_analise,
                j.criado_em,
                j.atualizado_em,

                a.nome AS nome_analisador

            FROM justificativas j

            LEFT JOIN usuarios a
                ON a.id = j.analisado_por

            WHERE j.usuario_id = %s

            ORDER BY j.criado_em DESC
            """,
            (
                usuario_id,
            )
        )

        return cursor.fetchall()

    except Exception as erro:

        print(
            f"Erro ao buscar justificativas: {erro}"
        )

        return []

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def obter_justificativas_responsavel(
    responsavel_id
):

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
                j.id,
                j.usuario_id,
                j.data_referencia,
                j.tipo,
                j.descricao,
                j.status,
                j.analisado_por,
                j.analisado_em,
                j.observacao_analise,
                j.criado_em,
                j.atualizado_em,

                u.nome AS nome_funcionario,
                u.email AS email_funcionario,

                a.nome AS nome_analisador

            FROM justificativas j

            INNER JOIN usuarios u
                ON u.id = j.usuario_id

            INNER JOIN responsavel_funcionario rf
                ON rf.funcionario_id = j.usuario_id

            LEFT JOIN usuarios a
                ON a.id = j.analisado_por

            WHERE rf.responsavel_id = %s

            ORDER BY
                CASE
                    WHEN j.status = 'pendente'
                        THEN 0

                    WHEN j.status = 'aprovada'
                        THEN 1

                    ELSE 2
                END,

                j.criado_em DESC
            """,
            (
                responsavel_id,
            )
        )

        return cursor.fetchall()

    except Exception as erro:

        print(
            "Erro ao buscar justificativas "
            "do responsável: "
            f"{erro}"
        )

        return []

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


def analisar_justificativa_banco(
    responsavel_id,
    justificativa_id,
    status,
    observacao
):

    conexao = None
    cursor = None

    try:

        if status not in (
            "aprovada",
            "rejeitada"
        ):

            return (
                False,
                "Status inválido."
            )

        conexao = get_connection()

        cursor = conexao.cursor(
            dictionary=True
        )

        cursor.execute(
            """
            SELECT
                j.*

            FROM justificativas j

            INNER JOIN responsavel_funcionario rf
                ON rf.funcionario_id = j.usuario_id

            WHERE j.id = %s
              AND rf.responsavel_id = %s

            LIMIT 1
            """,
            (
                justificativa_id,
                responsavel_id
            )
        )

        justificativa = cursor.fetchone()

        if not justificativa:

            return (
                False,
                "Justificativa não encontrada."
            )

        if justificativa[
            "status"
        ] != "pendente":

            return (
                False,
                "Esta justificativa já foi analisada."
            )

        cursor.execute(
            """
            UPDATE justificativas

            SET
                status = %s,
                analisado_por = %s,
                analisado_em = NOW(),
                observacao_analise = %s,
                atualizado_em = NOW()

            WHERE id = %s
            """,
            (
                status,
                responsavel_id,
                observacao,
                justificativa_id
            )
        )

        conexao.commit()

        registrar_auditoria(
            responsavel_id,
            "UPDATE",
            "justificativas",
            justificativa_id,
            {
                "status":
                    justificativa[
                        "status"
                    ],

                "analisado_por":
                    justificativa[
                        "analisado_por"
                    ],

                "observacao_analise":
                    justificativa[
                        "observacao_analise"
                    ]
            },
            {
                "status":
                    status,

                "analisado_por":
                    responsavel_id,

                "observacao_analise":
                    observacao
            },
            "Justificativa analisada pelo responsável."
        )

        return (
            True,
            "Justificativa analisada com sucesso."
        )

    except Exception as erro:

        if conexao:

            conexao.rollback()

        print(
            "Erro ao analisar justificativa: "
            f"{erro}"
        )

        return (
            False,
            "Não foi possível analisar a justificativa."
        )

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


# ============================================================
# RELATÓRIOS
# ============================================================

def obter_relatorio_funcionario(
    funcionario_id,
    data_inicio,
    data_fim
):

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
                email

            FROM usuarios

            WHERE id = %s
              AND tipo = 'funcionario'

            LIMIT 1
            """,
            (
                funcionario_id,
            )
        )

        funcionario = cursor.fetchone()

        if not funcionario:

            return None

        cursor.execute(
            """
            SELECT
                id,
                tipo,
                registrado_em,
                observacao

            FROM registros_ponto

            WHERE usuario_id = %s

              AND DATE(registrado_em)
                  BETWEEN %s AND %s

            ORDER BY registrado_em ASC
            """,
            (
                funcionario_id,
                data_inicio,
                data_fim
            )
        )

        registros = cursor.fetchall()

        registros_por_data = {}

        for registro in registros:

            data_registro = (
                registro[
                    "registrado_em"
                ].date()
            )

            if (
                data_registro
                not in registros_por_data
            ):

                registros_por_data[
                    data_registro
                ] = []

            registros_por_data[
                data_registro
            ].append(
                registro
            )

        dias = []

        total_carga = 0

        total_trabalhado = 0

        total_dias_previstos = 0

        data_atual = data_inicio

        while data_atual <= data_fim:

            cursor.execute(
                """
                SELECT
                    uj.id AS usuario_jornada_id,
                    uj.jornada_id,
                    uj.data_inicio,
                    uj.data_fim,

                    j.nome AS jornada_nome,
                    j.carga_diaria_minutos

                FROM usuario_jornadas uj

                INNER JOIN jornadas j
                    ON j.id = uj.jornada_id

                WHERE uj.usuario_id = %s

                  AND uj.data_inicio <= %s

                  AND (
                        uj.data_fim IS NULL
                        OR uj.data_fim >= %s
                      )

                  AND j.ativo = 1

                ORDER BY uj.data_inicio DESC

                LIMIT 1
                """,
                (
                    funcionario_id,
                    data_atual,
                    data_atual
                )
            )

            jornada = cursor.fetchone()

            jornada_do_dia = None

            carga_prevista = 0

            if jornada:

                dia_semana = (
                    data_atual.isoweekday()
                )

                cursor.execute(
                    """
                    SELECT
                        dia_semana,
                        hora_entrada,
                        hora_saida,
                        inicio_intervalo,
                        fim_intervalo,
                        ativo

                    FROM jornada_dias

                    WHERE jornada_id = %s
                      AND dia_semana = %s
                      AND ativo = 1

                    LIMIT 1
                    """,
                    (
                        jornada[
                            "jornada_id"
                        ],
                        dia_semana
                    )
                )

                jornada_do_dia = (
                    cursor.fetchone()
                )

                if jornada_do_dia:

                    carga_prevista = (
                        jornada[
                            "carga_diaria_minutos"
                        ]
                    )

                    total_dias_previstos += 1

            registros_dia = (
                registros_por_data.get(
                    data_atual,
                    []
                )
            )

            entrada = None
            inicio_intervalo = None
            fim_intervalo = None
            saida = None

            entrada_datetime = None
            inicio_intervalo_datetime = None
            fim_intervalo_datetime = None
            saida_datetime = None

            for registro in registros_dia:

                tipo = registro["tipo"]

                horario = registro[
                    "registrado_em"
                ]

                horario_formatado = (
                    horario.strftime(
                        "%H:%M"
                    )
                )

                if tipo == "entrada":

                    entrada = (
                        horario_formatado
                    )

                    entrada_datetime = (
                        horario
                    )

                elif tipo == "inicio_intervalo":

                    inicio_intervalo = (
                        horario_formatado
                    )

                    inicio_intervalo_datetime = (
                        horario
                    )

                elif tipo == "fim_intervalo":

                    fim_intervalo = (
                        horario_formatado
                    )

                    fim_intervalo_datetime = (
                        horario
                    )

                elif tipo == "saida":

                    saida = (
                        horario_formatado
                    )

                    saida_datetime = (
                        horario
                    )

            minutos_trabalhados = 0

            if entrada_datetime:

                if inicio_intervalo_datetime:

                    fim_primeiro_periodo = (
                        inicio_intervalo_datetime
                    )

                elif saida_datetime:

                    fim_primeiro_periodo = (
                        saida_datetime
                    )

                else:

                    fim_primeiro_periodo = None

                if fim_primeiro_periodo:

                    diferenca = (
                        fim_primeiro_periodo
                        - entrada_datetime
                    )

                    minutos_trabalhados += max(
                        0,
                        int(
                            diferenca.total_seconds()
                            / 60
                        )
                    )

            if (
                fim_intervalo_datetime
                and saida_datetime
            ):

                diferenca = (
                    saida_datetime
                    - fim_intervalo_datetime
                )

                minutos_trabalhados += max(
                    0,
                    int(
                        diferenca.total_seconds()
                        / 60
                    )
                )

            saldo = (
                minutos_trabalhados
                - carga_prevista
            )

            total_carga += (
                carga_prevista
            )

            total_trabalhado += (
                minutos_trabalhados
            )

            dias.append(
                {
                    "data":
                        data_atual,

                    "data_formatada":
                        data_atual.strftime(
                            "%d/%m/%Y"
                        ),

                    "entrada":
                        entrada,

                    "inicio_intervalo":
                        inicio_intervalo,

                    "fim_intervalo":
                        fim_intervalo,

                    "saida":
                        saida,

                    "carga_prevista":
                        carga_prevista,

                    "carga_prevista_formatada":
                        formatar_minutos(
                            carga_prevista
                        ),

                    "horas_trabalhadas":
                        minutos_trabalhados,

                    "horas_trabalhadas_formatadas":
                        formatar_minutos(
                            minutos_trabalhados
                        ),

                    "saldo":
                        saldo,

                    "saldo_formatado":
                        formatar_minutos(
                            saldo
                        ),

                    "dia_previsto":
                        jornada_do_dia
                        is not None
                }
            )

            data_atual += timedelta(
                days=1
            )

        saldo_total = (
            total_trabalhado
            - total_carga
        )

        return {

            "funcionario":
                funcionario,

            "dias":
                dias,

            "total_dias":
                total_dias_previstos,

            "total_dias_periodo":
                len(dias),

            "carga_prevista":
                total_carga,

            "carga_prevista_formatada":
                formatar_minutos(
                    total_carga
                ),

            "horas_trabalhadas":
                total_trabalhado,

            "horas_trabalhadas_formatadas":
                formatar_minutos(
                    total_trabalhado
                ),

            "saldo_total":
                saldo_total,

            "saldo_formatado":
                formatar_minutos(
                    saldo_total
                )
        }

    except Exception as erro:

        print(
            f"Erro ao gerar relatório: {erro}"
        )

        return None

    finally:

        fechar_recursos(
            conexao,
            cursor
        )


# ============================================================
# LOGIN
# ============================================================

@app.route(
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
                url_for(
                    "dashboard_funcionario"
                )
            )

        if tipo == "responsavel":

            return redirect(
                url_for(
                    "dashboard_responsavel"
                )
            )

        if tipo == "admin":

            return redirect(
                url_for(
                    "dashboard_admin"
                )
            )

    return redirect(
        url_for("login")
    )


@app.route(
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
                    url_for(
                        "dashboard_funcionario"
                    )
                )

            if usuario["tipo"] == "responsavel":

                return redirect(
                    url_for(
                        "dashboard_responsavel"
                    )
                )

            if usuario["tipo"] == "admin":

                return redirect(
                    url_for(
                        "dashboard_admin"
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
                url_for("login")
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


@app.route(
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

                link_recuperacao = url_for(
                    "redefinir_senha",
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
            url_for(
                "recuperar_senha"
            )
        )

    return render_template(
        "recuperar_senha.html"
    )

@app.route(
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
            url_for(
                "recuperar_senha"
            )
        )

    if not recuperacao["ativo"]:

        flash(
            "Este usuário está desativado.",
            "danger"
        )

        return redirect(
            url_for(
                "login"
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
                    url_for(
                        "recuperar_senha"
                    )
                )

            if not token_atual["ativo"]:

                conexao.rollback()

                flash(
                    "Este usuário está desativado.",
                    "danger"
                )

                return redirect(
                    url_for(
                        "login"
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
                    url_for(
                        "recuperar_senha"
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
                    url_for(
                        "recuperar_senha"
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
                url_for(
                    "login"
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


# ============================================================
# REDIRECIONAMENTO GERAL
# ============================================================

@app.route(
    "/dashboard"
)
@login_required
def dashboard():

    tipo = session.get(
        "usuario_tipo"
    )

    if tipo == "funcionario":

        return redirect(
            url_for(
                "dashboard_funcionario"
            )
        )

    if tipo == "responsavel":

        return redirect(
            url_for(
                "dashboard_responsavel"
            )
        )

    if tipo == "admin":

        return redirect(
            url_for(
                "dashboard_admin"
            )
        )

    session.clear()

    return redirect(
        url_for("login")
    )


# ============================================================
# FUNCIONÁRIO - DASHBOARD
# ============================================================

@app.route(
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


# ============================================================
# FUNCIONÁRIO - REGISTRO DE PONTO
# ============================================================

@app.route(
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
            url_for("dashboard_funcionario")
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



@app.route(
    "/ponto/registrar",
    methods=["POST"]
)
@app.route(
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
            url_for("ponto")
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
            url_for(
                "ponto"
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
            url_for("ponto")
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
            url_for("ponto")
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
            url_for("ponto")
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
            cursor.lastrowid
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
        url_for("ponto")
    )


# ============================================================
# FUNCIONÁRIO - MINHA JORNADA
# ============================================================

@app.route(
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


# ============================================================
# FUNCIONÁRIO - JUSTIFICATIVAS
# ============================================================

@app.route(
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


@app.route(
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
            url_for(
                "justificativas"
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
            url_for(
                "justificativas"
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
            url_for(
                "justificativas"
            )
        )

    if tipo not in tipos_validos:

        flash(
            "Informe um tipo de justificativa válido.",
            "danger"
        )

        return redirect(
            url_for(
                "justificativas"
            )
        )

    if not descricao:

        flash(
            "Informe a descrição da justificativa.",
            "danger"
        )

        return redirect(
            url_for(
                "justificativas"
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
            """,
            (
                usuario_id,
                data_referencia,
                tipo,
                descricao
            )
        )

        justificativa_id = (
            cursor.lastrowid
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
        url_for(
            "justificativas"
        )
    )


# ============================================================
# RESPONSÁVEL - DASHBOARD
# ============================================================

@app.route(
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


# ============================================================
# RESPONSÁVEL - REGISTROS
# ============================================================

@app.route(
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
                url_for(
                    "registros_funcionario",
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
            url_for(
                "dashboard_responsavel"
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


# ============================================================
# RESPONSÁVEL - JUSTIFICATIVAS
# ============================================================

@app.route(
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


@app.route(
    "/responsavel/justificativas/<int:justificativa_id>/analisar",
    methods=["POST"]
)
@app.route(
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
        url_for(
            "justificativas_responsavel"
        )
    )


# ============================================================
# ADMIN - DASHBOARD
# ============================================================

@app.route(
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


# ============================================================
# ADMIN - USUÁRIOS
# ============================================================

@app.route(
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


@app.route(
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
        url_for(
            "usuarios_admin"
        )
    )


@app.route(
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
            url_for(
                "usuarios_admin"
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
                url_for(
                    "usuarios_admin"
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
        url_for(
            "usuarios_admin"
        )
    )


# ============================================================
# ADMIN - JORNADAS
# ============================================================

@app.route(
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


@app.route(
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
        url_for(
            "jornadas_admin"
        )
    )


@app.route(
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
            url_for(
                "jornadas_admin"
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
        url_for(
            "jornadas_admin"
        )
    )


@app.route(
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
                url_for(
                    "jornadas_admin"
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
        url_for(
            "jornadas_admin"
        )
    )


# ============================================================
# ADMIN - VÍNCULOS DE JORNADAS
# ============================================================

@app.route(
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


@app.route(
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
            url_for(
                "vinculos_jornada_admin"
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
            url_for(
                "vinculos_jornada_admin"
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
        url_for(
            "vinculos_jornada_admin"
        )
    )


@app.route(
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
            url_for(
                "vinculos_jornada_admin"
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
        url_for(
            "vinculos_jornada_admin"
        )
    )


@app.route(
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
            url_for(
                "vinculos_jornada_admin"
            )
        )

    if not nova_data_inicio:

        flash(
            "Informe a data de início da nova jornada.",
            "danger"
        )

        return redirect(
            url_for(
                "vinculos_jornada_admin"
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
            url_for(
                "vinculos_jornada_admin"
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
            url_for(
                "vinculos_jornada_admin"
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
            url_for(
                "vinculos_jornada_admin"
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
        url_for(
            "vinculos_jornada_admin"
        )
    )


# ============================================================
# ADMIN - VÍNCULOS
# ============================================================

@app.route(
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


@app.route(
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
            url_for(
                "vinculos_admin"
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
            url_for(
                "vinculos_admin"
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
        url_for(
            "vinculos_admin"
        )
    )


@app.route(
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
        url_for(
            "vinculos_admin"
        )
    )


# ============================================================
# ADMIN - IMPORTAÇÃO DE FUNCIONÁRIOS
# ============================================================

@app.route(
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
            url_for(
                "importar_funcionarios_admin"
            )
        )


@app.route(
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
            url_for(
                "importar_funcionarios_admin"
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
                url_for(
                    "importar_funcionarios_admin"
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
            url_for(
                "importar_funcionarios_admin"
            )
        )


@app.route(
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
        url_for(
            "importar_funcionarios_admin"
        )
    )


@app.route(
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


# ============================================================
# ADMIN - AUDITORIA
# ============================================================

@app.route(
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


# ============================================================
# ADMIN - RELATÓRIOS
# ============================================================

@app.route(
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


# ============================================================
# LOGOUT
# ============================================================

@app.route(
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
        url_for("login")
    )


# ============================================================
# ERRO 404
# ============================================================

@app.errorhandler(404)
def pagina_nao_encontrada(
    erro
):

    if "usuario_id" in session:

        tipo = session.get(
            "usuario_tipo"
        )

        if tipo == "funcionario":

            return redirect(
                url_for(
                    "dashboard_funcionario"
                )
            )

        if tipo == "responsavel":

            return redirect(
                url_for(
                    "dashboard_responsavel"
                )
            )

        if tipo == "admin":

            return redirect(
                url_for(
                    "dashboard_admin"
                )
            )

    return redirect(
        url_for("login")
    )

@app.errorhandler(403)
def requisicao_negada(erro):

    flash(
        (
            "A solicitação foi rejeitada por motivos "
            "de segurança. Recarregue a página e tente novamente."
        ),
        "danger"
    )

    if "usuario_id" in session:

        return redirect(
            url_for("dashboard")
        )

    return redirect(
        url_for("login")
    )

# ============================================================
# EXECUÇÃO
# ============================================================

if __name__ == "__main__":

    app.run(
        debug=True
    )