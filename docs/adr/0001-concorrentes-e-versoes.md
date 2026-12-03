# ADR 0001 — Concorrentes e versões

- Status: aceita
- Data: 02/12/2026

## Contexto

Queremos medir o desempenho de um backend escrito com **Laravel Rust** (framework oficial do
Laravel, reescrito em Rust sobre Axum e Tokio, licença MIT) contra o **Gin** (Go). Os números
que o Laravel divulga foram medidos na Laravel Cloud e comparam só com o Laravel PHP.

O Laravel Rust é muito novo: a primeira versão do crate `laravel-rust` (0.1.1) saiu em
30/11/2026 e a 0.1.4 em 01/12/2026. A documentação diz que o projeto está em **beta** e que
versões antes da 1.0 podem quebrar APIs.

## Alternativas

1. Laravel Rust × Gin com pgx.
2. Laravel Rust × Gin com GORM.
3. Laravel Rust × Gin com pgx e com GORM.
4. Incluir também o Laravel PHP (Octane) como referência.

## Critérios

- Comparar o uso idiomático de cada framework, como um time o usaria num backend real.
- No CRUD, o Laravel Rust usa o próprio ORM (sobre sqlx). Comparar ORM com ORM é justo;
  comparar com o driver puro mostra o teto do Go.
- Escopo enxuto, que caiba em fases curtas.

## Decisão

Alternativa 3: **Laravel Rust** contra **Gin + pgx** e **Gin + GORM**. Fora do CRUD, os dois
sabores do Gin são o mesmo código. O Laravel PHP fica fora; pode entrar depois em outra ADR.

Versões fixadas (pin exato):

| Peça | Versão | Lançamento |
|---|---|---|
| `laravel-rust` | 0.1.4 | 01/12/2026 (exceção, abaixo) |
| Rust (imagem `rust:1.99.1-slim-trixie`) | 1.99.1 | nov/2026 |
| `mimalloc` (alocador do esqueleto oficial) | 0.1.52 | 22/05/2026 |
| Gin | v1.12.0 | 28/02/2026 |
| pgx | v5.12.0 | 31/10/2026 |
| GORM / driver Postgres | v1.31.2 / v1.6.3 | 22/06/2026 / 14/09/2026 |
| golang-jwt | v5.3.1 | 28/01/2026 |
| `jsonwebtoken` (Rust) | 11.1.0 | 16/09/2026 |
| Go (imagem `golang:1.27.3-trixie`) | 1.27.3 | nov/2026 |
| Postgres (imagem) | 17.12 | nov/2026 |
| Imagem final | `debian:trixie-20261104-slim` | 04/11/2026 |
| oha (gerador de carga) | 1.16.0 | 23/08/2026 |

**Exceção à regra de versões com algumas semanas:** o `laravel-rust` é o objeto do benchmark e
não existe versão com mais de dois dias. Fixamos a 0.1.4 (a mais recente, com as correções das
anteriores) e registramos a data no relatório. pgx v5.13.0 e golang-jwt v5.4.0 ficaram de fora
por serem recentes demais.

## Consequências

- O resultado vale para essas versões. Uma versão nova do Laravel Rust pede uma nova rodada,
  porque a beta pode mudar desempenho e API.
- Rust e Go rodam com as configurações padrão de release (`cargo build --release`;
  `go build -trimpath -ldflags="-s -w"`), sem ajuste fino de compilador em nenhum dos dois.
