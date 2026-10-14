# -*- coding: utf-8 -*-
"""Testes da logica pura do sistema (nao dependem de banco).

Execucao:
    python -m unittest discover -s tests -v
"""

import os
import sys
import unittest
from datetime import datetime, time, timedelta

sys.path.insert(
    0,
    os.path.dirname(
        os.path.dirname(
            os.path.abspath(__file__)
        )
    )
)

# a configuracao exige estas variaveis antes de importar os modulos
os.environ.setdefault("DATABASE_URL", "postgres://localhost/teste")
os.environ.setdefault("SECRET_KEY", "teste")
os.environ.setdefault("MASTER_EMAIL", "master@teste")
os.environ.setdefault("MASTER_SENHA", "teste")

from ponto.calculos import (  # noqa: E402
    calcular_horas_trabalhadas,
    calcular_saldo,
    email_valido,
    formatar_minutos,
    formatar_tipo_registro,
    normalizar_cpf,
    obter_proxima_acao,
    validar_cpf,
)
from ponto.services.jornadas import (  # noqa: E402
    _para_hora,
    _validar_nova_jornada,
)


class TestFormatacao(unittest.TestCase):

    def test_formatar_minutos(self):
        self.assertEqual(formatar_minutos(0), "0h 00min")
        self.assertEqual(formatar_minutos(90), "1h 30min")
        self.assertEqual(formatar_minutos(-30), "-0h 30min")
        self.assertEqual(formatar_minutos(None), "0h 00min")

    def test_calcular_saldo(self):
        self.assertEqual(calcular_saldo(480, 480), 0)
        self.assertEqual(calcular_saldo(510, 480), 30)
        self.assertEqual(calcular_saldo(450, 480), -30)

    def test_formatar_tipo_registro(self):
        self.assertEqual(formatar_tipo_registro("entrada"), "Entrada")
        self.assertEqual(
            formatar_tipo_registro("inicio_intervalo"),
            "Início do intervalo"
        )
        self.assertEqual(formatar_tipo_registro("outro"), "outro")

    def test_obter_proxima_acao(self):
        self.assertEqual(obter_proxima_acao([]), "Entrada")
        self.assertEqual(
            obter_proxima_acao([{"tipo": "entrada"}]),
            "Início do intervalo"
        )
        self.assertEqual(
            obter_proxima_acao([
                {"tipo": "entrada"},
                {"tipo": "inicio_intervalo"}
            ]),
            "Fim do intervalo"
        )
        self.assertEqual(
            obter_proxima_acao([
                {"tipo": "entrada"},
                {"tipo": "inicio_intervalo"},
                {"tipo": "fim_intervalo"}
            ]),
            "Saída"
        )
        self.assertEqual(
            obter_proxima_acao([
                {"tipo": "entrada"},
                {"tipo": "saida"}
            ]),
            "Jornada encerrada"
        )


class TestCalculoDeHoras(unittest.TestCase):

    def test_jornada_completa(self):
        base = datetime(2026, 10, 12)

        registros = [
            {
                "tipo": "entrada",
                "registrado_em": base.replace(hour=8)
            },
            {
                "tipo": "inicio_intervalo",
                "registrado_em": base.replace(hour=12)
            },
            {
                "tipo": "fim_intervalo",
                "registrado_em": base.replace(hour=13)
            },
            {
                "tipo": "saida",
                "registrado_em": base.replace(hour=17)
            }
        ]

        self.assertEqual(
            calcular_horas_trabalhadas(
                registros,
                agora=base.replace(hour=18)
            ),
            480
        )

    def test_jornada_em_andamento(self):
        base = datetime(2026, 10, 12)

        registros = [
            {
                "tipo": "entrada",
                "registrado_em": base.replace(hour=8)
            }
        ]

        self.assertEqual(
            calcular_horas_trabalhadas(
                registros,
                agora=base.replace(hour=10)
            ),
            120
        )

    def test_dia_passado_sem_saida_conta_zero(self):
        base = datetime(2026, 10, 12)

        registros = [
            {
                "tipo": "entrada",
                "registrado_em": base.replace(hour=8)
            }
        ]

        self.assertEqual(
            calcular_horas_trabalhadas(
                registros,
                agora=datetime(2026, 10, 13, 8)
            ),
            0
        )


class TestCpfEEmail(unittest.TestCase):

    def test_normalizar_cpf(self):
        self.assertEqual(
            normalizar_cpf("123.456.789-09"),
            "12345678909"
        )

    def test_validar_cpf(self):
        self.assertTrue(validar_cpf("529.982.247-25"))
        self.assertTrue(validar_cpf("52998224725"))
        self.assertFalse(validar_cpf("111.111.111-11"))
        self.assertFalse(validar_cpf("123"))
        self.assertFalse(validar_cpf(""))

    def test_email_valido(self):
        self.assertTrue(email_valido("a@b.com"))
        self.assertFalse(email_valido("abc"))
        self.assertFalse(email_valido("a@b"))
        self.assertFalse(email_valido(""))


class TestParaHora(unittest.TestCase):

    def test_time_do_postgres(self):
        self.assertEqual(_para_hora(time(8, 30)), time(8, 30))

    def test_timedelta_do_mysql(self):
        self.assertEqual(
            _para_hora(timedelta(hours=8, minutes=30)),
            time(8, 30)
        )

    def test_texto_hh_mm(self):
        self.assertEqual(_para_hora("08:30"), time(8, 30))
        self.assertEqual(_para_hora("8:30"), time(8, 30))

    def test_texto_com_segundos(self):
        self.assertEqual(_para_hora("08:30:00"), time(8, 30))

    def test_invalido(self):
        with self.assertRaises(ValueError):
            _para_hora("abc")


class TestValidarNovaJornada(unittest.TestCase):

    def dia(self, dia_semana=1, entrada="08:00", saida="17:00",
            inicio="12:00", fim="13:00"):
        return {
            "dia_semana": dia_semana,
            "hora_entrada": entrada,
            "hora_saida": saida,
            "inicio_intervalo": inicio,
            "fim_intervalo": fim
        }

    def test_jornada_valida(self):
        valido, resultado = _validar_nova_jornada(
            "Comercial",
            "Seg a sex",
            "8",
            [self.dia()]
        )

        self.assertTrue(valido)
        self.assertEqual(resultado["nome"], "Comercial")
        self.assertEqual(resultado["carga_minutos"], 480)
        self.assertEqual(len(resultado["dados_dias"]), 1)

    def test_nome_obrigatorio(self):
        valido, mensagem = _validar_nova_jornada(
            "   ",
            "",
            "8",
            [self.dia()]
        )

        self.assertFalse(valido)
        self.assertEqual(mensagem, "Informe o nome da jornada.")

    def test_carga_minima(self):
        valido, mensagem = _validar_nova_jornada(
            "Jornada",
            "",
            "0.2",
            [self.dia()]
        )

        self.assertFalse(valido)
        self.assertIn("0,5 hora", mensagem)

    def test_carga_maxima(self):
        valido, mensagem = _validar_nova_jornada(
            "Jornada",
            "",
            "25",
            [self.dia()]
        )

        self.assertFalse(valido)
        self.assertIn("24 horas", mensagem)

    def test_dia_duplicado(self):
        valido, mensagem = _validar_nova_jornada(
            "Jornada",
            "",
            "8",
            [self.dia(), self.dia()]
        )

        self.assertFalse(valido)
        self.assertIn("mais de uma vez", mensagem)

    def test_entrada_maior_que_saida(self):
        valido, mensagem = _validar_nova_jornada(
            "Jornada",
            "",
            "8",
            [self.dia(entrada="18:00", saida="09:00")]
        )

        self.assertFalse(valido)
        self.assertIn("anterior", mensagem)

    def test_intervalo_incompleto(self):
        valido, mensagem = _validar_nova_jornada(
            "Jornada",
            "",
            "8",
            [self.dia(inicio="12:00", fim="")]
        )

        self.assertFalse(valido)
        self.assertIn("intervalo", mensagem)

    def test_sem_dias(self):
        valido, mensagem = _validar_nova_jornada(
            "Jornada",
            "",
            "8",
            []
        )

        self.assertFalse(valido)
        self.assertEqual(mensagem, "Ative pelo menos um dia da jornada.")


if __name__ == "__main__":

    unittest.main()
