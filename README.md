# Laravel Rust × Gin — benchmark de backend

Comparação de desempenho entre o [Laravel Rust](https://laravel.com/rust) (framework oficial do
Laravel escrito em Rust, sobre Axum e Tokio) e o [Gin](https://gin-gonic.com) (Go), com
pgx e com GORM no acesso ao banco.

> **Estado:** em construção (fase 2 de 3). Ainda não há resultados. Veja
> [`docs/fases.md`](docs/fases.md).

## Cargas medidas

1. **JSON simples** — overhead puro do framework.
2. **CPU pesada** — serialização de payload grande e hash.
3. **CRUD com Postgres** — leitura, listagem, inserção e atualização com pool de conexões.
4. **Validação + auth** — payload validado e token JWT.

O CRUD é medido em quatro cargas separadas (ler, listar, criar, atualizar). O contrato das rotas está em [`docs/contrato-api.md`](docs/contrato-api.md), e o método em
[`docs/adr/0002-ambiente-e-metodo-de-medicao.md`](docs/adr/0002-ambiente-e-metodo-de-medicao.md).

## Como rodar

Precisa só de Docker (com BuildKit) e `make`. Nada é instalado na máquina.

As medições de referência rodam numa VM dedicada (8 vCPU, cada peça em núcleos próprios; ADR
0006): `make vm-preparar`, `make vm-bench PERFIL=completo` e `make vm-resultados`.

```sh
make setup   # constrói as imagens
make lint    # formatação e análise estática
make test    # testes unitários e de equivalência entre os três servidores
make smoke   # sobe tudo e confere que os servidores respondem igual
make bench PERFIL=rapido    # rodada curta (~20 min), para validar o método
make bench PERFIL=completo  # rodada do relatório (~2 h 40 min)
make down    # para o ambiente
make limpar  # remove containers, imagens e volumes do projeto
```

## Limitações conhecidas

- O Laravel Rust está em **beta** (0.1.x); os resultados valem para as versões fixadas em
  [`docs/adr/0001-concorrentes-e-versoes.md`](docs/adr/0001-concorrentes-e-versoes.md).
- O gerador de carga roda na mesma máquina que os servidores, em núcleos separados: os números
  comparam os concorrentes entre si, não são valores absolutos.

## Decisões

As decisões ficam em [`docs/adr/`](docs/adr/).

## Licença

[MIT](LICENSE).
