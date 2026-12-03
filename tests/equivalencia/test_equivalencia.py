"""Testes de equivalência: as mesmas requisições aos três servidores, conferindo o contrato.

Compara o status de toda resposta e o corpo dos 2xx e 401 (docs/contrato-api.md).
Só biblioteca padrão; roda num container Python na rede do compose (make test-equivalencia).
"""

import base64
import hashlib
import hmac
import json
import os
import unittest
import urllib.error
import urllib.request
import uuid

SERVIDORES = {
    "laravel-rust": os.environ.get("URL_LARAVEL_RUST", "http://laravel-rust:8000"),
    "gin-pgx": os.environ.get("URL_GIN_PGX", "http://gin-pgx:8000"),
    "gin-gorm": os.environ.get("URL_GIN_GORM", "http://gin-gorm:8000"),
}
SEGREDO = os.environ.get("JWT_SECRET", "benchmark-segredo-publico-nao-usar-em-producao").encode()
VALIDADE = 4102444800  # 01/01/2100
NAO_AUTENTICADO = {"message": "Unauthenticated."}


def _b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).rstrip(b"=").decode()


def token(claims: dict, segredo: bytes = SEGREDO, alg: str = "HS256") -> str:
    digest = {"HS256": hashlib.sha256, "HS512": hashlib.sha512}[alg]
    cabecalho = _b64(json.dumps({"alg": alg, "typ": "JWT"}).encode())
    corpo = _b64(json.dumps(claims).encode())
    assinatura = hmac.new(segredo, f"{cabecalho}.{corpo}".encode(), digest).digest()
    return f"Bearer {cabecalho}.{corpo}.{_b64(assinatura)}"


def requisitar(base: str, metodo: str, caminho: str, corpo=None, cabecalhos=None):
    dados = json.dumps(corpo).encode() if corpo is not None else None
    requisicao = urllib.request.Request(
        base + caminho,
        data=dados,
        method=metodo,
        headers={"Content-Type": "application/json", "Accept": "application/json", **(cabecalhos or {})},
    )
    try:
        with urllib.request.urlopen(requisicao, timeout=10) as resposta:
            return resposta.status, resposta.read()
    except urllib.error.HTTPError as erro:
        return erro.code, erro.read()


class Equivalencia(unittest.TestCase):
    def todos(self, metodo, caminho, corpo=None, cabecalhos=None):
        return {nome: requisitar(base, metodo, caminho, corpo, cabecalhos) for nome, base in SERVIDORES.items()}

    def conferir(self, metodo, caminho, status, corpo=None, cabecalhos=None, esperado=None):
        """Confere o status nos três; nos 2xx e 401, confere que os corpos são iguais entre si."""
        respostas = self.todos(metodo, caminho, corpo, cabecalhos)
        for nome, (obtido, bruto) in respostas.items():
            self.assertEqual(obtido, status, f"{nome} {metodo} {caminho}: {bruto[:200]!r}")

        if not (200 <= status < 300 or status == 401):
            return None
        corpos = {nome: json.loads(bruto) for nome, (_, bruto) in respostas.items()}
        referencia = corpos["laravel-rust"]
        for nome, json_corpo in corpos.items():
            self.assertEqual(json_corpo, referencia, f"{nome} difere do laravel-rust em {metodo} {caminho}")
        if esperado is not None:
            self.assertEqual(referencia, esperado)
        return referencia

    # 1. JSON simples
    def test_json_simples(self):
        self.conferir("GET", "/api/json", 200, esperado={"mensagem": "Olá, mundo!"})

    # 2. CPU pesada
    def test_cpu(self):
        self.conferir("GET", "/api/cpu", 200, esperado={
            "itens": 1000,
            "bytes": 113561,
            "sha256": "aeba0665db1b9aa895f070e9a79d601702f76a4ae7a30dbf4d82c47479fb5b72",
        })

    # 3. CRUD
    def test_buscar_item_da_semente(self):
        self.conferir("GET", "/api/itens/42", 200, esperado={
            "id": 42, "nome": "item-000042", "categoria": "cat-02", "preco_centavos": 32598, "estoque": 302,
        })

    def test_buscar_item_inexistente_ou_id_invalido(self):
        self.conferir("GET", "/api/itens/9999999", 404)
        self.conferir("GET", "/api/itens/abc", 404)

    def test_listar_por_categoria(self):
        corpo = self.conferir("GET", "/api/itens?categoria=cat-03&limite=5", 200)
        self.assertEqual([item["id"] for item in corpo["dados"]], [3, 23, 43, 63, 83])
        self.assertTrue(all(item["categoria"] == "cat-03" for item in corpo["dados"]))

    def test_listar_com_limite_padrao_ou_invalido(self):
        for limite in ("", "&limite=abc", "&limite=0", "&limite=101"):
            corpo = self.conferir("GET", f"/api/itens?categoria=cat-03{limite}", 200)
            self.assertEqual(len(corpo["dados"]), 20, limite)
        corpo = self.conferir("GET", "/api/itens?categoria=cat-03&limite=100", 200)
        self.assertEqual(len(corpo["dados"]), 100)

    def test_listar_categoria_vazia_ou_ausente(self):
        self.conferir("GET", "/api/itens?categoria=nenhuma", 200, esperado={"dados": []})
        self.conferir("GET", "/api/itens", 400)
        self.conferir("GET", "/api/itens?categoria=", 400)

    def test_criar_item(self):
        dados = {"nome": f"novo-{uuid.uuid4().hex[:8]}", "categoria": "cat-99", "preco_centavos": 0, "estoque": 7}
        for nome, (status, bruto) in self.todos("POST", "/api/itens", dados).items():
            self.assertEqual(status, 201, f"{nome}: {bruto[:200]!r}")
            criado = json.loads(bruto)
            self.assertGreater(criado.pop("id"), 100000, nome)
            self.assertEqual(criado, dados, nome)

    def test_criar_item_invalido(self):
        validos = {"nome": "x", "categoria": "c", "preco_centavos": 1, "estoque": 1}
        invalidos = [
            {**validos, "preco_centavos": -1},
            {**validos, "estoque": -1},
            {**validos, "nome": ""},
            {**validos, "nome": "x" * 256},
            {**validos, "categoria": "c" * 51},
            {k: v for k, v in validos.items() if k != "preco_centavos"},
            {k: v for k, v in validos.items() if k != "categoria"},
        ]
        for corpo in invalidos:
            with self.subTest(corpo=corpo):
                self.conferir("POST", "/api/itens", 422, corpo)

    def test_atualizar_item(self):
        dados = {"nome": f"alterado-{uuid.uuid4().hex[:8]}", "categoria": "cat-07", "preco_centavos": 5, "estoque": 6}
        self.conferir("PUT", "/api/itens/7", 200, dados, esperado={"id": 7, **dados})
        self.conferir("GET", "/api/itens/7", 200, esperado={"id": 7, **dados})

    def test_atualizar_item_inexistente_ou_invalido(self):
        dados = {"nome": "x", "categoria": "c", "preco_centavos": 1, "estoque": 1}
        self.conferir("PUT", "/api/itens/9999999", 404, dados)
        self.conferir("PUT", "/api/itens/8", 422, {"nome": "só o nome"})

    # 4. Validação + auth
    PEDIDO = {"cliente_email": "ana@exemplo.com", "itens": [{"item_id": 1, "quantidade": 2}, {"item_id": 5, "quantidade": 3}]}

    def test_pedido_valido(self):
        self.conferir("POST", "/api/pedidos", 201, self.PEDIDO,
                      {"Authorization": token({"sub": "7", "exp": VALIDADE})},
                      esperado={"usuario": "7", "linhas": 2, "total_quantidade": 5})

    def test_pedido_sem_token_valido(self):
        casos = {
            "sem token": {},
            "esquema errado": {"Authorization": token({"sub": "7", "exp": VALIDADE}).replace("Bearer", "Basic")},
            "segredo errado": {"Authorization": token({"sub": "7", "exp": VALIDADE}, segredo=b"outro")},
            "algoritmo errado": {"Authorization": token({"sub": "7", "exp": VALIDADE}, alg="HS512")},
            "vencido": {"Authorization": token({"sub": "7", "exp": 1000})},
            "sem exp": {"Authorization": token({"sub": "7"})},
            "sem sub": {"Authorization": token({"exp": VALIDADE})},
        }
        for nome, cabecalhos in casos.items():
            with self.subTest(nome):
                self.conferir("POST", "/api/pedidos", 401, self.PEDIDO, cabecalhos, esperado=NAO_AUTENTICADO)

    def test_token_e_conferido_antes_do_corpo(self):
        self.conferir("POST", "/api/pedidos", 401, {"cliente_email": "ana"}, esperado=NAO_AUTENTICADO)

    def test_pedido_invalido(self):
        autorizacao = {"Authorization": token({"sub": "7", "exp": VALIDADE})}
        linha = {"item_id": 1, "quantidade": 1}
        invalidos = {
            "sem e-mail": {"itens": [linha]},
            "e-mail inválido": {"cliente_email": "ana", "itens": [linha]},
            "sem itens": {"cliente_email": "ana@exemplo.com"},
            "lista vazia": {"cliente_email": "ana@exemplo.com", "itens": []},
            "51 itens": {"cliente_email": "ana@exemplo.com", "itens": [linha] * 51},
            "item_id zero": {"cliente_email": "ana@exemplo.com", "itens": [{"item_id": 0, "quantidade": 1}]},
            "quantidade zero": {"cliente_email": "ana@exemplo.com", "itens": [{"item_id": 1, "quantidade": 0}]},
            "quantidade 101": {"cliente_email": "ana@exemplo.com", "itens": [{"item_id": 1, "quantidade": 101}]},
            "sem quantidade": {"cliente_email": "ana@exemplo.com", "itens": [{"item_id": 1}]},
            "observação longa": {"cliente_email": "ana@exemplo.com", "itens": [linha], "observacao": "x" * 501},
        }
        for nome, corpo in invalidos.items():
            with self.subTest(nome):
                self.conferir("POST", "/api/pedidos", 422, corpo, autorizacao)

    def test_pedido_nos_limites(self):
        autorizacao = {"Authorization": token({"sub": "abc", "exp": VALIDADE})}
        corpo = {"cliente_email": "ana@exemplo.com", "itens": [{"item_id": 1, "quantidade": 100}] * 50, "observacao": "x" * 500}
        self.conferir("POST", "/api/pedidos", 201, corpo, autorizacao,
                      esperado={"usuario": "abc", "linhas": 50, "total_quantidade": 5000})


if __name__ == "__main__":
    unittest.main()
