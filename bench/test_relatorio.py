"""Testes das partes puras do gerador de relatório."""

import unittest

import relatorio


class Numeros(unittest.TestCase):
    def test_formato_brasileiro(self):
        self.assertEqual(relatorio.numero(12345.678, 1), "12.345,7")
        self.assertEqual(relatorio.numero(0.5, 2), "0,50")
        self.assertEqual(relatorio.numero(1234567), "1.234.567")


class Gargalo(unittest.TestCase):
    def test_banco_tem_precedencia_e_limiar_e_inclusivo(self):
        self.assertEqual(relatorio.gargalo(170, 165), "banco")
        self.assertEqual(relatorio.gargalo(160, 40), "servidor")
        self.assertEqual(relatorio.gargalo(159.9, 159.9), "outro")
        self.assertEqual(relatorio.gargalo(None, None), "outro")


class LimiteDaCarga(unittest.TestCase):
    def test_maioria_e_empate_de_tres(self):
        self.assertEqual(relatorio.limite_da_carga(["servidor", "servidor", "banco"]), "servidor")
        self.assertEqual(relatorio.limite_da_carga(["servidor", "banco", "outro"]), "varia")
        self.assertEqual(relatorio.limite_da_carga(["outro"]), "outro")


class Instabilidade(unittest.TestCase):
    @staticmethod
    def taxa(*p99s):
        return {"rodadas": [{"latencia_ms": {"p99": v}} for v in p99s]}

    def test_pior_acima_de_tres_vezes_a_melhor(self):
        self.assertEqual(relatorio.faixa_p99(self.taxa(9.9, 924.3, 1188.1)), (9.9, 1188.1))
        self.assertTrue(relatorio.instavel(self.taxa(9.9, 924.3, 1188.1)))
        self.assertFalse(relatorio.instavel(self.taxa(1.0, 2.9, 3.0)))
        self.assertFalse(relatorio.instavel(self.taxa()))


class Relativos(unittest.TestCase):
    def test_relativo_a_referencia(self):
        def servidor(mediana, minimo, maximo):
            return {"maximo": {"rps_mediana": mediana, "rps_min": minimo, "rps_max": maximo}}

        carga = {"servidores": {"laravel-rust": servidor(50, 40, 60), "gin-pgx": servidor(100, 90, 110),
                                "gin-gorm": servidor(100, 100, 100)}}
        resultado = relatorio.relativos(carga)
        self.assertEqual(resultado["gin-pgx"], (1.0, 0.9, 1.1))
        self.assertEqual(resultado["laravel-rust"], (0.5, 0.4, 0.6))


class Barra(unittest.TestCase):
    def test_barra_minima_nao_quebra_o_caminho(self):
        self.assertIn('fill="var(--c-gin-pgx)"', relatorio.barra(0, 0, 0, 10, "gin-pgx"))


if __name__ == "__main__":
    unittest.main()
