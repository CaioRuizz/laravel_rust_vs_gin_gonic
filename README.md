# Laravel Rust × Gin — benchmark de backend

Comparação de desempenho entre o [Laravel Rust](https://laravel.com/rust) (framework oficial do
Laravel escrito em Rust, sobre Axum e Tokio) e o [Gin](https://gin-gonic.com) (Go), com
pgx e com GORM no acesso ao banco.

> **Estado:** rodada completa feita em 03/12/2026, com o Laravel Rust 0.1.4 (beta) e o Gin 1.12.0.
> Relatório completo, com gráficos e método, em [`docs/relatorio.md`](docs/relatorio.md).

## Resultados em resumo

Vazão máxima (req/s, mediana de 3 rodadas de 60 s; servidor com 2 CPUs, 64 conexões):

| Carga | Laravel Rust | Gin + pgx | Gin + GORM |
|:--|--:|--:|--:|
| JSON simples | 36.978 | **66.462** | 65.585 |
| CPU pesada (payload de 113 KB + SHA-256) | **2.228** | 1.291 | 1.294 |
| CRUD: buscar por id | 16.676 | **32.413** | 23.418 |
| CRUD: listar por categoria | 11.450 | **13.387** | 11.921 |
| CRUD: criar | 5.787 | 5.289 | 5.380 |
| CRUD: atualizar | 5.248 | 5.340 | 4.606 |
| Validação + auth (JWT) | 13.070 | **30.812** | 28.949 |

- O Gin atende cerca de 2× mais requisições quando o custo é do próprio framework. A maior
  diferença está em validação + auth, e vem da camada de entrada do Laravel Rust
  ([`docs/analise-pedidos.md`](docs/analise-pedidos.md)).
- O Laravel Rust rende 1,7× mais no cálculo pesado.
- Nas escritas, os três ficam presos ao disco (cerca de 5 mil req/s), e as diferenças estão
  dentro do ruído.
- Na mesma taxa fixa (metade da menor vazão), o p99 do Laravel Rust e do Gin + pgx fica entre
  1,3 e 2,5 ms nas cargas sem escrita, fora a CPU pesada (2,3 ms contra 6,8 ms, a favor do
  Laravel Rust). O Gin + GORM fica mais alto nas leituras do banco (4 a 6 ms).
- O Laravel Rust usa mais memória (22 a 38 MiB no pico, contra 10 a 21 MiB), mas é pouco para
  os três.

Leia os cuidados no [relatório](docs/relatorio.md) antes de tirar conclusões.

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
- A latência de cauda das escritas varia muito entre rodadas, por pausas do disco da máquina
  (compartilhado), e não serve para comparar os servidores.

## Decisões

As decisões ficam em [`docs/adr/`](docs/adr/).

## Licença

[MIT](LICENSE).
