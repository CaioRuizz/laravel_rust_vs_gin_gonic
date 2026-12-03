package main

import (
	"context"
	"errors"
	"fmt"
	"net/http"
	"strconv"

	"github.com/gin-gonic/gin"
)

// Item segue a ordem de campos do contrato (docs/contrato-api.md).
type Item struct {
	ID            int64  `json:"id" gorm:"primaryKey"`
	Nome          string `json:"nome"`
	Categoria     string `json:"categoria"`
	PrecoCentavos int64  `json:"preco_centavos"`
	Estoque       int32  `json:"estoque"`
}

func (Item) TableName() string { return "itens" }

type dadosItem struct {
	Nome          string `json:"nome" binding:"required,max=255"`
	Categoria     string `json:"categoria" binding:"required,max=50"`
	PrecoCentavos *int64 `json:"preco_centavos" binding:"required,min=0"`
	Estoque       *int32 `json:"estoque" binding:"required,min=0"`
}

var errNaoEncontrado = errors.New("item não encontrado")

// Repositorio isola o acesso ao banco: uma implementação com pgx e outra com GORM.
type Repositorio interface {
	Buscar(ctx context.Context, id int64) (Item, error)
	Listar(ctx context.Context, categoria string, limite int) ([]Item, error)
	Criar(ctx context.Context, item Item) (Item, error)
	Atualizar(ctx context.Context, item Item) (Item, error)
}

func abrirRepositorio(ctx context.Context, modo, url string, maxConexoes int) (Repositorio, error) {
	switch modo {
	case "pgx":
		return abrirPgx(ctx, url, maxConexoes)
	case "gorm":
		return abrirGorm(url, maxConexoes)
	default:
		return nil, fmt.Errorf("DB_MODE deve ser pgx ou gorm, veio %q", modo)
	}
}

type handlersItens struct {
	repositorio Repositorio
}

const (
	limitePadrao = 20
	limiteMaximo = 100
)

func (h handlersItens) index(c *gin.Context) {
	categoria := c.Query("categoria")
	if categoria == "" {
		c.AbortWithStatusJSON(http.StatusBadRequest, gin.H{"message": "Bad request."})
		return
	}

	itens, err := h.repositorio.Listar(c, categoria, limiteDaConsulta(c.Query("limite")))
	if err != nil {
		c.AbortWithStatus(http.StatusInternalServerError)
		return
	}
	c.JSON(http.StatusOK, gin.H{"dados": itens})
}

// limiteDaConsulta volta ao padrão quando o valor falta ou é inválido (como o Laravel Rust).
func limiteDaConsulta(valor string) int {
	limite, err := strconv.Atoi(valor)
	if err != nil || limite < 1 || limite > limiteMaximo {
		return limitePadrao
	}
	return limite
}

func (h handlersItens) show(c *gin.Context) {
	id, ok := idDaRota(c)
	if !ok {
		return
	}

	item, err := h.repositorio.Buscar(c, id)
	if responderErro(c, err) {
		return
	}
	c.JSON(http.StatusOK, item)
}

func (h handlersItens) store(c *gin.Context) {
	var dados dadosItem
	if err := c.ShouldBindJSON(&dados); err != nil {
		responderInvalido(c, err)
		return
	}

	item, err := h.repositorio.Criar(c, dados.item(0))
	if responderErro(c, err) {
		return
	}
	c.JSON(http.StatusCreated, item)
}

func (h handlersItens) update(c *gin.Context) {
	id, ok := idDaRota(c)
	if !ok {
		return
	}

	var dados dadosItem
	if err := c.ShouldBindJSON(&dados); err != nil {
		responderInvalido(c, err)
		return
	}

	item, err := h.repositorio.Atualizar(c, dados.item(id))
	if responderErro(c, err) {
		return
	}
	c.JSON(http.StatusOK, item)
}

func (d dadosItem) item(id int64) Item {
	return Item{ID: id, Nome: d.Nome, Categoria: d.Categoria, PrecoCentavos: *d.PrecoCentavos, Estoque: *d.Estoque}
}

func idDaRota(c *gin.Context) (int64, bool) {
	id, err := strconv.ParseInt(c.Param("id"), 10, 64)
	if err != nil {
		c.AbortWithStatusJSON(http.StatusNotFound, gin.H{"message": "Not found."})
		return 0, false
	}
	return id, true
}

func responderErro(c *gin.Context, err error) bool {
	switch {
	case err == nil:
		return false
	case errors.Is(err, errNaoEncontrado):
		c.AbortWithStatusJSON(http.StatusNotFound, gin.H{"message": "Not found."})
	default:
		c.AbortWithStatus(http.StatusInternalServerError)
	}
	return true
}

func responderInvalido(c *gin.Context, err error) {
	c.AbortWithStatusJSON(http.StatusUnprocessableEntity, gin.H{"message": err.Error()})
}
