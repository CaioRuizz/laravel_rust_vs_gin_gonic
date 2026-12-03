package main

import (
	"context"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"github.com/golang-jwt/jwt/v5"
)

var segredoTeste = []byte("segredo-de-teste")

// repositorioFalso guarda os itens em memória, para os testes sem banco.
type repositorioFalso struct{ itens map[int64]Item }

func (r *repositorioFalso) Buscar(_ context.Context, id int64) (Item, error) {
	item, ok := r.itens[id]
	if !ok {
		return Item{}, errNaoEncontrado
	}
	return item, nil
}

func (r *repositorioFalso) Listar(context.Context, string, int) ([]Item, error) {
	return []Item{}, nil
}

func (r *repositorioFalso) Criar(_ context.Context, item Item) (Item, error) {
	item.ID = int64(len(r.itens) + 1)
	r.itens[item.ID] = item
	return item, nil
}

func (r *repositorioFalso) Atualizar(_ context.Context, item Item) (Item, error) {
	if _, ok := r.itens[item.ID]; !ok {
		return Item{}, errNaoEncontrado
	}
	r.itens[item.ID] = item
	return item, nil
}

func requisitar(t *testing.T, metodo, caminho, corpo string, cabecalhos map[string]string) *httptest.ResponseRecorder {
	t.Helper()
	router := novoRouter(&repositorioFalso{itens: map[int64]Item{}}, segredoTeste)

	requisicao := httptest.NewRequest(metodo, caminho, strings.NewReader(corpo))
	requisicao.Header.Set("Content-Type", "application/json")
	for nome, valor := range cabecalhos {
		requisicao.Header.Set(nome, valor)
	}

	resposta := httptest.NewRecorder()
	router.ServeHTTP(resposta, requisicao)
	return resposta
}

func conferir(t *testing.T, resposta *httptest.ResponseRecorder, status int, corpo string) {
	t.Helper()
	if resposta.Code != status {
		t.Fatalf("status = %d, esperado %d (corpo %s)", resposta.Code, status, resposta.Body.String())
	}
	if corpo != "" && resposta.Body.String() != corpo {
		t.Fatalf("corpo = %s, esperado %s", resposta.Body.String(), corpo)
	}
}

func tokenTeste(t *testing.T, segredo []byte, metodo jwt.SigningMethod, claims jwt.MapClaims) string {
	t.Helper()
	token, err := jwt.NewWithClaims(metodo, claims).SignedString(segredo)
	if err != nil {
		t.Fatal(err)
	}
	return token
}

func TestJSONSimples(t *testing.T) {
	conferir(t, requisitar(t, "GET", "/api/json", "", nil), 200, `{"mensagem":"Olá, mundo!"}`)
}

func TestCPUBateComAReferencia(t *testing.T) {
	// Referência calculada fora do Go (Python, docs/contrato-api.md).
	conferir(t, requisitar(t, "GET", "/api/cpu", "", nil), 200,
		`{"itens":1000,"bytes":113561,"sha256":"aeba0665db1b9aa895f070e9a79d601702f76a4ae7a30dbf4d82c47479fb5b72"}`)
}

func TestItemInexistenteOuIDInvalidoDa404(t *testing.T) {
	conferir(t, requisitar(t, "GET", "/api/itens/999", "", nil), 404, "")
	conferir(t, requisitar(t, "GET", "/api/itens/abc", "", nil), 404, "")
}

func TestListagemExigeCategoria(t *testing.T) {
	conferir(t, requisitar(t, "GET", "/api/itens", "", nil), 400, "")
}

func TestCriarItemValidaOCorpo(t *testing.T) {
	conferir(t, requisitar(t, "POST", "/api/itens", `{"nome":"a","categoria":"b","preco_centavos":0,"estoque":0}`, nil),
		201, `{"id":1,"nome":"a","categoria":"b","preco_centavos":0,"estoque":0}`)
	conferir(t, requisitar(t, "POST", "/api/itens", `{"nome":"a","categoria":"b","preco_centavos":-1,"estoque":0}`, nil), 422, "")
	conferir(t, requisitar(t, "POST", "/api/itens", `{"nome":"a","categoria":"b","estoque":0}`, nil), 422, "")
}

func TestLimiteDaConsulta(t *testing.T) {
	casos := map[string]int{"": 20, "abc": 20, "0": 20, "101": 20, "1": 1, "100": 100}
	for valor, esperado := range casos {
		if obtido := limiteDaConsulta(valor); obtido != esperado {
			t.Errorf("limiteDaConsulta(%q) = %d, esperado %d", valor, obtido, esperado)
		}
	}
}

func TestPedidoExigeTokenValido(t *testing.T) {
	corpo := `{"cliente_email":"ana@exemplo.com","itens":[{"item_id":1,"quantidade":2}]}`
	validade := time.Now().Add(time.Hour).Unix()
	naoAutenticado := `{"message":"Unauthenticated."}`

	casos := map[string]string{
		"sem token":        "",
		"segredo errado":   "Bearer " + tokenTeste(t, []byte("outro"), jwt.SigningMethodHS256, jwt.MapClaims{"sub": "7", "exp": validade}),
		"algoritmo errado": "Bearer " + tokenTeste(t, segredoTeste, jwt.SigningMethodHS512, jwt.MapClaims{"sub": "7", "exp": validade}),
		"vencido":          "Bearer " + tokenTeste(t, segredoTeste, jwt.SigningMethodHS256, jwt.MapClaims{"sub": "7", "exp": time.Now().Add(-time.Hour).Unix()}),
		"sem exp":          "Bearer " + tokenTeste(t, segredoTeste, jwt.SigningMethodHS256, jwt.MapClaims{"sub": "7"}),
		"sem sub":          "Bearer " + tokenTeste(t, segredoTeste, jwt.SigningMethodHS256, jwt.MapClaims{"exp": validade}),
	}
	for nome, autorizacao := range casos {
		t.Run(nome, func(t *testing.T) {
			conferir(t, requisitar(t, "POST", "/api/pedidos", corpo, map[string]string{"Authorization": autorizacao}), 401, naoAutenticado)
		})
	}
}

func TestPedidoValidaOCorpo(t *testing.T) {
	autorizacao := map[string]string{"Authorization": "Bearer " + tokenTeste(t, segredoTeste, jwt.SigningMethodHS256,
		jwt.MapClaims{"sub": "7", "exp": time.Now().Add(time.Hour).Unix()})}

	conferir(t, requisitar(t, "POST", "/api/pedidos",
		`{"cliente_email":"ana@exemplo.com","itens":[{"item_id":1,"quantidade":2},{"item_id":5,"quantidade":3}]}`, autorizacao),
		201, `{"usuario":"7","linhas":2,"total_quantidade":5}`)

	invalidos := map[string]string{
		"e-mail inválido":        `{"cliente_email":"ana","itens":[{"item_id":1,"quantidade":2}]}`,
		"sem itens":              `{"cliente_email":"ana@exemplo.com","itens":[]}`,
		"quantidade acima":       `{"cliente_email":"ana@exemplo.com","itens":[{"item_id":1,"quantidade":101}]}`,
		"item_id zero":           `{"cliente_email":"ana@exemplo.com","itens":[{"item_id":0,"quantidade":1}]}`,
		"sem quantidade":         `{"cliente_email":"ana@exemplo.com","itens":[{"item_id":1}]}`,
		"observação muito longa": `{"cliente_email":"ana@exemplo.com","itens":[{"item_id":1,"quantidade":1}],"observacao":"` + strings.Repeat("x", 501) + `"}`,
	}
	for nome, corpo := range invalidos {
		t.Run(nome, func(t *testing.T) {
			conferir(t, requisitar(t, "POST", "/api/pedidos", corpo, autorizacao), 422, "")
		})
	}
}
