# -*- coding: utf-8 -*-
"""Importacao de funcionarios por CSV (previa e confirmacao)."""

from datetime import datetime
import csv
import io
import os
import secrets
import uuid
from flask import session
from werkzeug.security import generate_password_hash
from ponto.auditoria import registrar_auditoria
from ponto.calculos import email_valido, normalizar_cpf, validar_cpf
from ponto.config import INSTANCE_PATH
from ponto.db import fechar_recursos, get_connection
from ponto.relogio import obter_horario_oficial

IMPORTACAO_CSV_MAX_LINHAS = 500


IMPORTACAO_CSV_MAX_TAMANHO = 2 * 1024 * 1024


IMPORTACAO_CSV_PREVIA_MINUTOS = 20


def diretorio_importacoes_csv():

    diretorio = os.path.join(
        str(INSTANCE_PATH),
        "importacoes_funcionarios"
    )

    os.makedirs(
        diretorio,
        exist_ok=True
    )

    return diretorio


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
                RETURNING id
                """,
                (
                    linha["nome"],
                    linha["email"],
                    senha_hash
                )
            )

            usuario_id = cursor.fetchone()[0]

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
