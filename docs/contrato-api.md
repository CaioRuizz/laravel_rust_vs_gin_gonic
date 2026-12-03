# Contrato da API

Os três servidores (Laravel Rust, Gin + pgx, Gin + GORM) implementam as mesmas rotas, com as
mesmas respostas. Os testes de equivalência (`tests/equivalencia`) mandam as mesmas requisições
aos três e comparam:

- o **status** de toda resposta;
- o **corpo** das respostas de sucesso (2xx) e dos `401`.

Os corpos de erro de validação (`400`, `404`, `422`) seguem o formato de cada framework e não
entram na comparação; o benchmark mede o caminho feliz.

Todas as rotas ficam sob `/api`; `/up` é a checagem de saúde. JSON compacto, UTF-8.

## Diferenças conhecidas fora do contrato

- O Laravel Rust aceita número enviado como texto no corpo (`"preco_centavos": "1"`), como o
  Laravel PHP; o Gin recusa com `422`. O benchmark sempre manda números.
- A ordem das checagens de `404` e `422` num `PUT` não é definida (abaixo).

## Dados

Tabela `itens` (`db/init.sql`), com 100.000 linhas geradas de forma determinística:

| Coluna | Tipo | Valor da semente (linha `i`) |
|---|---|---|
| `id` | `bigserial` | `i` |
| `nome` | `varchar(255)` | `item-` + `i` com 6 dígitos (`item-000042`) |
| `categoria` | `varchar(50)` | `cat-` + `i % 20` com 2 dígitos (`cat-02`) |
| `preco_centavos` | `bigint` | `(i * 7919) % 100000` |
| `estoque` | `integer` | `(i * 31) % 500` |

Índice em `(categoria, id)`.

Um **item** em JSON tem os campos nesta ordem:
`{"id":1,"nome":"item-000001","categoria":"cat-01","preco_centavos":7919,"estoque":31}`.

## 1. JSON simples

`GET /api/json` → `200 {"mensagem":"Olá, mundo!"}`.

## 2. CPU pesada

`GET /api/cpu` → `200 {"itens":1000,"bytes":<n>,"sha256":"<hex>"}`.

O servidor, a cada requisição:
1. monta uma lista de 1.000 objetos, `i` de 1 a 1.000, com campos nesta ordem:
   `id` = `i`; `nome` = `item-` + `i` com 6 dígitos; `categoria` = `cat-` + `i % 20` com 2 dígitos;
   `preco_centavos` = `(i * 7919) % 100000`; `estoque` = `(i * 31) % 500`;
   `tags` = `["t" + i % 3, "t" + i % 5, "t" + i % 7]`;
2. serializa a lista em JSON compacto (cerca de 110 KB); `bytes` é o tamanho;
3. calcula `h = SHA-256(payload)` e depois, 9 vezes, `h = SHA-256(h ‖ payload)` (os 32 bytes de
   `h` seguidos do payload); `sha256` é o `h` final em hexadecimal minúsculo.

O resultado é igual nas três implementações; os testes conferem o hash.

## 3. CRUD com Postgres

| Rota | Sucesso | Erros |
|---|---|---|
| `GET /api/itens/{id}` | `200` item | `404` se não existe ou `id` não é inteiro |
| `GET /api/itens?categoria=<c>&limite=<n>` | `200 {"dados":[item…]}`, filtrado por categoria, por `id` crescente, até `limite` itens | `400` sem `categoria` |
| `POST /api/itens` | `201` item criado | `422` se o corpo for inválido |
| `PUT /api/itens/{id}` | `200` item atualizado | `404` se não existe; `422` se o corpo for inválido |

- `limite`: padrão 20, de 1 a 100.
- Corpo de `POST` e `PUT` (todos obrigatórios): `nome` (texto, até 255), `categoria` (texto, até
  50), `preco_centavos` (inteiro ≥ 0), `estoque` (inteiro ≥ 0).
- Num `PUT` para um `id` inexistente **e** com corpo inválido, a ordem das checagens não é
  definida pelo contrato.

## 4. Validação + auth

`POST /api/pedidos` com `Authorization: Bearer <JWT>`.

- **Token:** JWT HS256 assinado com `JWT_SECRET`, com `sub` (texto) e `exp` obrigatórios.
  Sem token, com assinatura errada, com outro algoritmo ou vencido → `401
  {"message":"Unauthenticated."}`. O token é conferido antes do corpo.
- **Corpo:**
  - `cliente_email`: obrigatório, e-mail válido, até 255;
  - `itens`: obrigatório, de 1 a 50 elementos, cada um com `item_id` (inteiro ≥ 1) e
    `quantidade` (inteiro de 1 a 100), os dois obrigatórios;
  - `observacao`: opcional, até 500.
  Inválido → `422`.
- **Sucesso:** `201 {"usuario":"<sub>","linhas":<n de itens>,"total_quantidade":<soma>}`. Não
  há acesso ao banco nesta rota (ADR 0003).
