package main

import (
	"net/http"
	"net/http/httptest"
	"testing"
)

func TestJSONSimples(t *testing.T) {
	router := novoRouter()

	resposta := httptest.NewRecorder()
	router.ServeHTTP(resposta, httptest.NewRequest(http.MethodGet, "/api/json", nil))

	if resposta.Code != http.StatusOK {
		t.Fatalf("status = %d, esperado 200", resposta.Code)
	}
	esperado := `{"mensagem":"Olá, mundo!"}`
	if resposta.Body.String() != esperado {
		t.Fatalf("corpo = %s, esperado %s", resposta.Body.String(), esperado)
	}
}
