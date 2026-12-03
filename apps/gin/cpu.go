package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"net/http"

	"github.com/gin-gonic/gin"
)

const (
	itensCatalogo = 1000
	rodadasExtras = 9
)

type itemCatalogo struct {
	ID            int64     `json:"id"`
	Nome          string    `json:"nome"`
	Categoria     string    `json:"categoria"`
	PrecoCentavos int64     `json:"preco_centavos"`
	Estoque       int64     `json:"estoque"`
	Tags          [3]string `json:"tags"`
}

type resultadoCPU struct {
	Itens  int    `json:"itens"`
	Bytes  int    `json:"bytes"`
	SHA256 string `json:"sha256"`
}

func cpu(c *gin.Context) {
	resultado, err := calcularCPU()
	if err != nil {
		c.AbortWithStatus(http.StatusInternalServerError)
		return
	}
	c.JSON(http.StatusOK, resultado)
}

func calcularCPU() (resultadoCPU, error) {
	catalogo := make([]itemCatalogo, 0, itensCatalogo)
	for i := int64(1); i <= itensCatalogo; i++ {
		catalogo = append(catalogo, novoItemCatalogo(i))
	}

	payload, err := json.Marshal(catalogo)
	if err != nil {
		return resultadoCPU{}, err
	}

	hash := sha256.Sum256(payload)
	for range rodadasExtras {
		rodada := sha256.New()
		rodada.Write(hash[:])
		rodada.Write(payload)
		copy(hash[:], rodada.Sum(nil))
	}

	return resultadoCPU{Itens: itensCatalogo, Bytes: len(payload), SHA256: hex.EncodeToString(hash[:])}, nil
}

func novoItemCatalogo(i int64) itemCatalogo {
	return itemCatalogo{
		ID:            i,
		Nome:          fmt.Sprintf("item-%06d", i),
		Categoria:     fmt.Sprintf("cat-%02d", i%20),
		PrecoCentavos: (i * 7919) % 100000,
		Estoque:       (i * 31) % 500,
		Tags:          [3]string{fmt.Sprintf("t%d", i%3), fmt.Sprintf("t%d", i%5), fmt.Sprintf("t%d", i%7)},
	}
}
