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
