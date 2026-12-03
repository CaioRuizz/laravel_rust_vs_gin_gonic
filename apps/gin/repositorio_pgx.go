package main

import (
	"context"
	"errors"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"
)

const colunasItem = "id, nome, categoria, preco_centavos, estoque"

type repositorioPgx struct {
	pool *pgxpool.Pool
}

func abrirPgx(ctx context.Context, url string, maxConexoes int) (*repositorioPgx, error) {
	config, err := pgxpool.ParseConfig(url)
	if err != nil {
		return nil, err
	}
	config.MaxConns = int32(maxConexoes)

	pool, err := pgxpool.NewWithConfig(ctx, config)
	if err != nil {
		return nil, err
	}
	return &repositorioPgx{pool: pool}, nil
}

func (r *repositorioPgx) Buscar(ctx context.Context, id int64) (Item, error) {
	linha := r.pool.QueryRow(ctx, "SELECT "+colunasItem+" FROM itens WHERE id = $1", id)
	return lerItem(linha)
}

func (r *repositorioPgx) Listar(ctx context.Context, categoria string, limite int) ([]Item, error) {
	linhas, err := r.pool.Query(ctx,
		"SELECT "+colunasItem+" FROM itens WHERE categoria = $1 ORDER BY id LIMIT $2", categoria, limite)
	if err != nil {
		return nil, err
	}
	return pgx.CollectRows(linhas, pgx.RowToStructByPos[Item])
}

func (r *repositorioPgx) Criar(ctx context.Context, item Item) (Item, error) {
	linha := r.pool.QueryRow(ctx,
		"INSERT INTO itens (nome, categoria, preco_centavos, estoque) VALUES ($1, $2, $3, $4) RETURNING "+colunasItem,
		item.Nome, item.Categoria, item.PrecoCentavos, item.Estoque)
	return lerItem(linha)
}

func (r *repositorioPgx) Atualizar(ctx context.Context, item Item) (Item, error) {
	linha := r.pool.QueryRow(ctx,
		"UPDATE itens SET nome = $1, categoria = $2, preco_centavos = $3, estoque = $4 WHERE id = $5 RETURNING "+colunasItem,
		item.Nome, item.Categoria, item.PrecoCentavos, item.Estoque, item.ID)
	return lerItem(linha)
}

func lerItem(linha pgx.Row) (Item, error) {
	var item Item
	err := linha.Scan(&item.ID, &item.Nome, &item.Categoria, &item.PrecoCentavos, &item.Estoque)
	if errors.Is(err, pgx.ErrNoRows) {
		return Item{}, errNaoEncontrado
	}
	return item, err
}
