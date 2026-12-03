# ADR 0003 — Autenticação e validação

- Status: aceita
- Data: 02/12/2026

## Contexto

A carga "validação + auth" simula uma API real: um `POST` com payload validado, protegido por
token. O Laravel Rust 0.1.4 traz guard de sessão e documenta `RequestGuard` para tokens de API
(o exemplo busca o hash do token no banco). Ele não traz JWT. O Gin também não: usa-se o
`golang-jwt` num middleware.

## Alternativas

1. Token de API com hash SHA-256 buscado no banco (exemplo da documentação do Laravel Rust).
2. JWT HS256 conferido sem ir ao banco, nos dois.

## Critérios

- Isolar o custo de validação + auth do custo do banco (o banco já tem a carga de CRUD).
- Usar o caminho idiomático de cada framework para pendurar a autenticação.

## Decisão

Alternativa 2: **JWT HS256** conferido sem banco.
- Laravel Rust: `RequestGuard` próprio com o crate `jsonwebtoken`, aplicado com
  `Authenticate::via`; payload com `#[laravel::input]` e `Valid<T>`.
- Gin: middleware com `golang-jwt/v5`; payload com `ShouldBindJSON` e as tags do
  `validator/v10` que acompanha o Gin.
- Mesmas regras de validação e as mesmas respostas (status e corpo) nos dois, definidas em
  `docs/contrato-api.md`. O segredo é público, sem valor real, e serve só ao benchmark.

## Consequências

- O guard do Laravel Rust precisa devolver um usuário. Se o tipo exigir um modelo, montamos o
  usuário a partir das *claims*, sem consultar o banco; o detalhe fica registrado na fase 1.
- O caso com consulta ao banco por requisição fica fora; pode entrar depois em outra ADR.
