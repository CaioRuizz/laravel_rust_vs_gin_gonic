package main

import (
	"net/http"
	"strings"

	"github.com/gin-gonic/gin"
	"github.com/golang-jwt/jwt/v5"
)

const chaveUsuario = "usuario"

type linhaPedido struct {
	ItemID     *int64 `json:"item_id" binding:"required,min=1"`
	Quantidade *int64 `json:"quantidade" binding:"required,min=1,max=100"`
}

type novoPedido struct {
	ClienteEmail string        `json:"cliente_email" binding:"required,email,max=255"`
	Itens        []linhaPedido `json:"itens" binding:"required,min=1,max=50,dive"`
	Observacao   *string       `json:"observacao" binding:"omitempty,max=500"`
}

type resumoPedido struct {
	Usuario         string `json:"usuario"`
	Linhas          int    `json:"linhas"`
	TotalQuantidade int64  `json:"total_quantidade"`
}

// autenticarJWT confere o token HS256 sem ir ao banco (ADR 0003).
func autenticarJWT(segredo []byte) gin.HandlerFunc {
	parser := jwt.NewParser(jwt.WithValidMethods([]string{"HS256"}), jwt.WithExpirationRequired())
	chave := func(*jwt.Token) (any, error) { return segredo, nil }

	return func(c *gin.Context) {
		token, ok := strings.CutPrefix(c.GetHeader("Authorization"), "Bearer ")
		if !ok {
			naoAutenticado(c)
			return
		}

		claims := jwt.MapClaims{}
		if _, err := parser.ParseWithClaims(token, claims, chave); err != nil {
			naoAutenticado(c)
			return
		}
		usuario, ok := claims["sub"].(string)
		if !ok {
			naoAutenticado(c)
			return
		}

		c.Set(chaveUsuario, usuario)
		c.Next()
	}
}

func naoAutenticado(c *gin.Context) {
	c.AbortWithStatusJSON(http.StatusUnauthorized, gin.H{"message": "Unauthenticated."})
}

func criarPedido(c *gin.Context) {
	var pedido novoPedido
	if err := c.ShouldBindJSON(&pedido); err != nil {
		responderInvalido(c, err)
		return
	}

	var total int64
	for _, linha := range pedido.Itens {
		total += *linha.Quantidade
	}

	c.JSON(http.StatusCreated, resumoPedido{
		Usuario:         c.GetString(chaveUsuario),
		Linhas:          len(pedido.Itens),
		TotalQuantidade: total,
	})
}
