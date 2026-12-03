package main

import (
	"context"
	"errors"

	"gorm.io/driver/postgres"
	"gorm.io/gorm"
	"gorm.io/gorm/logger"
)

// repositorioGorm usa o GORM com as opções padrão (ADR 0001), salvo o log de SQL desligado.
type repositorioGorm struct {
	db *gorm.DB
}

func abrirGorm(url string, maxConexoes int) (*repositorioGorm, error) {
	db, err := gorm.Open(postgres.Open(url), &gorm.Config{Logger: logger.Default.LogMode(logger.Silent)})
	if err != nil {
		return nil, err
	}

	sqlDB, err := db.DB()
	if err != nil {
		return nil, err
	}
	sqlDB.SetMaxOpenConns(maxConexoes)
	sqlDB.SetMaxIdleConns(maxConexoes)

	return &repositorioGorm{db: db}, nil
}

func (r *repositorioGorm) Buscar(ctx context.Context, id int64) (Item, error) {
	var item Item
	err := r.db.WithContext(ctx).First(&item, id).Error
	return item, traduzirErro(err)
}

func (r *repositorioGorm) Listar(ctx context.Context, categoria string, limite int) ([]Item, error) {
	itens := []Item{}
	err := r.db.WithContext(ctx).Where("categoria = ?", categoria).Order("id").Limit(limite).Find(&itens).Error
	return itens, err
}

func (r *repositorioGorm) Criar(ctx context.Context, item Item) (Item, error) {
	err := r.db.WithContext(ctx).Create(&item).Error
	return item, err
}

func (r *repositorioGorm) Atualizar(ctx context.Context, dados Item) (Item, error) {
	var item Item
	if err := r.db.WithContext(ctx).First(&item, dados.ID).Error; err != nil {
		return Item{}, traduzirErro(err)
	}

	item.Nome, item.Categoria, item.PrecoCentavos, item.Estoque = dados.Nome, dados.Categoria, dados.PrecoCentavos, dados.Estoque
	err := r.db.WithContext(ctx).Save(&item).Error
	return item, err
}

func traduzirErro(err error) error {
	if errors.Is(err, gorm.ErrRecordNotFound) {
		return errNaoEncontrado
	}
	return err
}
