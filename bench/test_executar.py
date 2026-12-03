"""Testes das partes puras do orquestrador (sem Docker)."""

import base64
import hashlib
import hmac
import json
import tempfile
import unittest
from pathlib import Path

import executar


class ConversaoDeMemoria(unittest.TestCase):
    def test_unidades_do_docker_stats(self):
        self.assertAlmostEqual(executar.memoria_mib("15.5MiB / 1GiB"), 15.5)
        self.assertAlmostEqual(executar.memoria_mib("1.5GiB / 2GiB"), 1536)
        self.assertAlmostEqual(executar.memoria_mib("512KiB / 1GiB"), 0.5)
        self.assertAlmostEqual(executar.memoria_mib("0B / 1GiB"), 0)

    def test_cpu(self):
        self.assertEqual(executar.cpu_percentual("123.45%"), 123.45)
        self.assertEqual(executar.cpu_percentual("%"), 0)


class ResumoDaMedicao(unittest.TestCase):
    def medicao(self, status, erros):
        return {
            "oha": {
                "summary": {"requestsPerSec": 1000.04},
                "statusCodeDistribution": status,
                "errorDistribution": erros,
                "latencyPercentiles": {"p50": 0.001, "p99": 0.0105, "p99.9": None},
            },
            "servidor_recursos": {},
            "gerador_recursos": {},
            "banco_recursos": {},
            "inicio_local": "10:00:00",
        }

    def test_conta_falhas_e_ignora_as_cortadas_pelo_fim_do_tempo(self):
        carga = executar.Carga("x", "x", status_esperado=201)
        resumo = executar.resumir_medicao(
            self.medicao({"201": 90, "422": 3}, {"aborted due to deadline": 50, "connection reset": 2}), carga)
        self.assertEqual(resumo["respostas_esperadas"], 90)
        self.assertEqual(resumo["falhas"], 5)
        self.assertEqual(resumo["erros"], {"connection reset": 2})
        self.assertEqual(resumo["latencia_ms"], {"p50": 1.0, "p99": 10.5, "p99.9": 0})
        self.assertEqual(resumo["rps"], 1000.0)


class RodadasDeTaxa(unittest.TestCase):
    def test_valida_so_quem_atinge_a_taxa_sem_falhas(self):
        self.assertTrue(executar.rodada_de_taxa_valida({"falhas": 0, "rps": 980.0}, 1000))
        self.assertFalse(executar.rodada_de_taxa_valida({"falhas": 0, "rps": 979.0}, 1000))
        self.assertFalse(executar.rodada_de_taxa_valida({"falhas": 1, "rps": 1000.0}, 1000))

    def test_mediana_por_percentil(self):
        rodadas = [{"latencia_ms": {"p50": 1, "p99": 9}}, {"latencia_ms": {"p50": 3, "p99": 5}},
                   {"latencia_ms": {"p50": 2, "p99": 7}}]
        self.assertEqual(executar.mediana_das_latencias(rodadas), {"p50": 2, "p99": 7})
        self.assertEqual(executar.mediana_das_latencias([]), {})


class Entradas(unittest.TestCase):
    def gerar(self, semente):
        pasta = Path(tempfile.mkdtemp())
        executar.gerar_entradas(pasta, ["laravel-rust", "gin-pgx"], semente)
        return pasta

    def test_reprodutiveis_e_iguais_entre_servidores(self):
        a, b = self.gerar(1), self.gerar(1)
        for arquivo in a.iterdir():
            self.assertEqual(arquivo.read_text(), (b / arquivo.name).read_text(), arquivo.name)

        caminhos = lambda servidor: [linha.split(":8000")[1] for linha in
                                     (a / f"urls-atualizar-{servidor}.txt").read_text().splitlines()]
        self.assertEqual(caminhos("laravel-rust"), caminhos("gin-pgx"))
        self.assertTrue((a / "urls-ler-gin-pgx.txt").read_text().startswith("http://gin-pgx:8000/api/itens/"))

    def test_corpos_validos_pelo_contrato(self):
        pasta = self.gerar(2)
        corpos = [json.loads(l) for l in (pasta / "corpos-atualizar.txt").read_text().splitlines()]
        self.assertEqual(len(corpos), executar.LINHAS_ENTRADA)
        for corpo in corpos:
            self.assertEqual(set(corpo), {"nome", "categoria", "preco_centavos", "estoque"})
            self.assertGreaterEqual(corpo["preco_centavos"], 0)
            self.assertGreaterEqual(corpo["estoque"], 0)
        # Valores quase nunca se repetem, para cada PUT de fato escrever (ADR 0005).
        self.assertGreater(len({c["estoque"] for c in corpos}), 0.99 * len(corpos))

        for linha in (pasta / "corpos-pedidos.txt").read_text().splitlines():
            pedido = json.loads(linha)
            self.assertTrue(1 <= len(pedido["itens"]) <= 50)
            self.assertTrue(all(1 <= i["quantidade"] <= 100 and i["item_id"] >= 1 for i in pedido["itens"]))


class TokenJWT(unittest.TestCase):
    def test_assinatura_hs256_com_o_segredo_do_benchmark(self):
        cabecalho, corpo, assinatura = executar.token_jwt().split(".")
        esperada = hmac.new(executar.SEGREDO_JWT, f"{cabecalho}.{corpo}".encode(), hashlib.sha256).digest()
        self.assertEqual(assinatura, base64.urlsafe_b64encode(esperada).rstrip(b"=").decode())
        claims = json.loads(base64.urlsafe_b64decode(corpo + "=="))
        self.assertEqual(claims["sub"], "bench")
        self.assertGreater(claims["exp"], 4_000_000_000)


if __name__ == "__main__":
    unittest.main()
