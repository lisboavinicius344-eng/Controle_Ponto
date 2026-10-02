from datetime import datetime, timedelta
from functools import wraps
import json
import os

from flask import (
    Flask,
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

app.secret_key = os.environ.get(
    "SECRET_KEY",
    "controle-ponto-chave-desenvolvimento-2026"
)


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

        return func(*args, **kwargs)

    return wrapper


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
    registros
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

    agora = datetime.now()

    minutos_trabalhados = 0

    # Primeiro período

    if entrada:

        fim_primeiro_periodo = (
            inicio_intervalo
        )

        if (
            fim_primeiro_periodo
            is None
        ):

            fim_primeiro_periodo = agora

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

    # Segundo período

    if fim_intervalo:

        fim_segundo_periodo = (
            saida
        )

        if (
            fim_segundo_periodo
            is None
        ):

            fim_segundo_periodo = agora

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

            print(
                "Nenhuma jornada ativa "
                "encontrada para o usuário."
            )

            return None

        dia_semana = (
            datetime.now().isoweekday()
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

        nome = nome.strip()

        descricao = descricao.strip()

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

        except ValueError:

            return (
                False,
                "A carga diária deve ser um número válido."
            )

        if (
            carga_horas <= 0
            or carga_horas > 24
        ):

            return (
                False,
                "A carga diária deve estar entre 0,5 e 24 horas."
            )

        carga_minutos = int(
            carga_horas * 60
        )

        if not dados_dias:

            return (
                False,
                "Ative pelo menos um dia da jornada."
            )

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

        for dia in dados_dias:

            dia_semana = dia[
                "dia_semana"
            ]

            hora_entrada = dia[
                "hora_entrada"
            ]

            hora_saida = dia[
                "hora_saida"
            ]

            inicio_intervalo = dia[
                "inicio_intervalo"
            ]

            fim_intervalo = dia[
                "fim_intervalo"
            ]

            if (
                not hora_entrada
                or not hora_saida
            ):

                conexao.rollback()

                return (
                    False,
                    (
                        "Informe entrada e saída "
                        f"para o dia {dia_semana}."
                    )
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

                conexao.rollback()

                return (
                    False,
                    "Informe os dois horários do intervalo."
                )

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
                    dia_semana,
                    hora_entrada,
                    hora_saida,
                    inicio_intervalo
                    or None,
                    fim_intervalo
                    or None
                )
            )

        conexao.commit()

        registrar_auditoria(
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
                    carga_minutos
            },
            "Nova jornada criada pelo administrador."
        )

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


# ============================================================
# REGISTROS DE PONTO
# ============================================================

def obter_registros_hoje(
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
                usuario_id,
                tipo,
                registrado_em,
                observacao,
                criado_em

            FROM registros_ponto

            WHERE usuario_id = %s

              AND DATE(registrado_em)
                  = CURDATE()

            ORDER BY registrado_em ASC
            """,
            (
                usuario_id,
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

        if not senha:

            return (
                False,
                "Informe a senha."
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

        if not email or not senha:

            flash(
                "Informe o e-mail e a senha.",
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

            if not usuario:

                flash(
                    "E-mail ou senha inválidos.",
                    "danger"
                )

                return render_template(
                    "login.html"
                )

            if not usuario[
                "ativo"
            ]:

                flash(
                    "Este usuário está desativado.",
                    "danger"
                )

                return render_template(
                    "login.html"
                )

            if not check_password_hash(
                usuario["senha"],
                senha
            ):

                flash(
                    "E-mail ou senha inválidos.",
                    "danger"
                )

                return render_template(
                    "login.html"
                )

            session.clear()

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

            if usuario[
                "tipo"
            ] == "funcionario":

                return redirect(
                    url_for(
                        "dashboard_funcionario"
                    )
                )

            if usuario[
                "tipo"
            ] == "responsavel":

                return redirect(
                    url_for(
                        "dashboard_responsavel"
                    )
                )

            if usuario[
                "tipo"
            ] == "admin":

                return redirect(
                    url_for(
                        "dashboard_admin"
                    )
                )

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

    registros = (
        obter_registros_hoje(
            usuario_id
        )
    )

    jornada = (
        obter_jornada_atual(
            usuario_id
        )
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
            registros
        )
    )

    saldo = calcular_saldo(
        horas_trabalhadas,
        carga_prevista
    )

    carga_formatada = (
        formatar_minutos(
            carga_prevista
        )
    )

    horas_trabalhadas_formatadas = (
        formatar_minutos(
            horas_trabalhadas
        )
    )

    saldo_formatado = (
        formatar_minutos(
            saldo
        )
    )

    return render_template(
        "funcionario/ponto.html",

        nome=session[
            "usuario_nome"
        ],

        registros=registros,

        jornada=jornada,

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
def registrar_ponto(
    tipo=None
):

    usuario_id = session[
        "usuario_id"
    ]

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
            usuario_id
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
                NOW(),
                %s
            )
            """,
            (
                usuario_id,
                tipo,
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
        else "0h 00min"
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

        hoje=datetime.now().strftime(
            "%Y-%m-%d"
        )
    )


@app.route(
    "/justificativas/enviar",
    methods=["POST"]
)
@login_required
@role_required("funcionario")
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
        > datetime.now().date()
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
            datetime.now().date()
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

    horas_trabalhadas_minutos = (
        calcular_horas_trabalhadas(
            registros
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

        hoje=datetime.now().strftime(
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
    "/admin/jornadas/<int:jornada_id>/alternar",
    methods=["POST"]
)
@login_required
@role_required("admin")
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
    "/logout"
)
@login_required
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


# ============================================================
# EXECUÇÃO
# ============================================================

if __name__ == "__main__":

    app.run(
        debug=True
    )