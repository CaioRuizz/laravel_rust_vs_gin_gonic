// Servidor Gin do benchmark. Implementa o mesmo contrato de API do Laravel Rust
// (docs/contrato-api.md). O acesso ao banco (pgx ou GORM) vem de DB_MODE.
package main

import (
	"context"
	"log"
	"net/http"
	"os"
	"strconv"

	"github.com/gin-gonic/gin"
)

func main() {
	gin.SetMode(gin.ReleaseMode)

	maxConexoes, err := strconv.Atoi(valorOuPadrao(os.Getenv("DB_MAX_CONNECTIONS"), "10"))
	if err != nil {
		log.Fatalf("DB_MAX_CONNECTIONS inválido: %v", err)
	}

	repositorio, err := abrirRepositorio(context.Background(), os.Getenv("DB_MODE"), os.Getenv("DATABASE_URL"), maxConexoes)
	if err != nil {
		log.Fatal(err)
	}

	segredo := os.Getenv("JWT_SECRET")
	if segredo == "" {
		log.Fatal("JWT_SECRET não definido")
	}

	router := novoRouter(repositorio, []byte(segredo))

	endereco := ":" + valorOuPadrao(os.Getenv("SERVER_PORT"), "8000")
	if err := router.Run(endereco); err != nil {
		log.Fatal(err)
	}
}

func novoRouter(repositorio Repositorio, segredoJWT []byte) *gin.Engine {
	// gin.New() + Recovery: sem log de acesso por requisição (ADR 0002).
	router := gin.New()
	router.Use(gin.Recovery())

	router.GET("/up", func(c *gin.Context) { c.Status(http.StatusOK) })

	api := router.Group("/api")
	api.GET("/json", func(c *gin.Context) {
		c.JSON(http.StatusOK, gin.H{"mensagem": "Olá, mundo!"})
	})
	api.GET("/cpu", cpu)

	itens := handlersItens{repositorio: repositorio}
	api.GET("/itens", itens.index)
	api.POST("/itens", itens.store)
	api.GET("/itens/:id", itens.show)
	api.PUT("/itens/:id", itens.update)

	api.POST("/pedidos", autenticarJWT(segredoJWT), criarPedido)

	return router
}

func valorOuPadrao(valor, padrao string) string {
	if valor == "" {
		return padrao
	}
	return valor
}
