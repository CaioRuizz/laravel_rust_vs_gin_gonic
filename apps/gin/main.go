// Servidor Gin do benchmark. Implementa o mesmo contrato de API do Laravel Rust
// (docs/contrato-api.md). O modo de acesso ao banco (pgx ou GORM) vem de DB_MODE.
package main

import (
	"log"
	"net/http"
	"os"

	"github.com/gin-gonic/gin"
)

func main() {
	gin.SetMode(gin.ReleaseMode)

	router := novoRouter()

	endereco := ":" + valorOuPadrao(os.Getenv("SERVER_PORT"), "8000")
	if err := router.Run(endereco); err != nil {
		log.Fatal(err)
	}
}

func novoRouter() *gin.Engine {
	// gin.New() + Recovery: sem log de acesso por requisição (ADR 0002).
	router := gin.New()
	router.Use(gin.Recovery())

	router.GET("/up", func(c *gin.Context) { c.Status(http.StatusOK) })

	api := router.Group("/api")
	api.GET("/json", func(c *gin.Context) {
		c.JSON(http.StatusOK, gin.H{"mensagem": "Olá, mundo!"})
	})

	return router
}

func valorOuPadrao(valor, padrao string) string {
	if valor == "" {
		return padrao
	}
	return valor
}
