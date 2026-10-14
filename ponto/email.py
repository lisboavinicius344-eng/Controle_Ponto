# -*- coding: utf-8 -*-
"""Envio de e-mail de recuperacao de senha via SMTP."""

from ponto.config import (
    EMAIL_REMETENTE,
    SMTP_HOST,
    SMTP_PORT,
    SMTP_SENHA,
    SMTP_USUARIO,
)

from email.message import EmailMessage
from html import escape
import smtplib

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
