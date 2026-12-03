# ADR 0004 — Acesso ao banco em cada implementação

- Status: aceita
- Data: 02/12/2026

## Contexto

A carga de CRUD compara três formas de falar com o Postgres. Cada uma segue o uso idiomático da
sua ferramenta (ADR 0001), e por isso elas não mandam o mesmo SQL. O relatório precisa dizer o
que cada uma executa, senão a comparação fica opaca.

O SQL abaixo foi capturado com `log_statement = 'all'` no Postgres do benchmark, em 02/12/2026,
com uma requisição de cada rota.

| Rota | Laravel Rust 0.1.4 (ORM sobre sqlx) | Gin + pgx v5.12.0 | Gin + GORM v1.31.2 |
|---|---|---|---|
| `GET /itens/{id}` | `SELECT itens.* … WHERE id = $1 LIMIT 1` | `SELECT <colunas> … WHERE id = $1` | `SELECT * … WHERE id = $1 ORDER BY id LIMIT $2` |
| `GET /itens?categoria=` | `SELECT itens.* … ORDER BY id ASC LIMIT n` | `SELECT <colunas> … ORDER BY id LIMIT $2` | `SELECT * … ORDER BY id LIMIT $2` |
| `POST /itens` | `INSERT … RETURNING *` | `INSERT … RETURNING <colunas>` | `BEGIN`; `INSERT … RETURNING id`; `COMMIT` |
| `PUT /itens/{id}` | `SELECT` (binding do modelo na rota) + `UPDATE` | `UPDATE … RETURNING <colunas>` | `SELECT` + `BEGIN`; `UPDATE`; `COMMIT` |

Todos usam *prepared statements* com cache por conexão (padrão do sqlx e do pgx; o GORM usa o
pgx por baixo).

## Alternativas

1. Deixar cada um no seu jeito idiomático e documentar.
2. Forçar o mesmo SQL nos três (por exemplo, SQL cru no Laravel Rust, ou `SkipDefaultTransaction`
   no GORM).

## Critérios

O benchmark quer responder "quanto custa usar cada framework como ele foi pensado para ser usado".
Forçar o mesmo SQL esconderia justamente o custo das abstrações.

## Decisão

Alternativa 1. Configurações padrão em todos, com duas exceções registradas:
- o log de SQL do GORM fica desligado (`logger.Silent`), como o log de acesso (ADR 0002);
- o pool tem o mesmo tamanho nos três (`DB_MAX_CONNECTIONS`).

## Consequências

- O `PUT` do Laravel Rust e do GORM faz duas idas ao banco; o do pgx, uma. O relatório mostra
  essa diferença ao lado dos números.
- O GORM paga `BEGIN`/`COMMIT` nas escritas.
- Mudança de versão de qualquer um deles pede uma nova captura do SQL.
