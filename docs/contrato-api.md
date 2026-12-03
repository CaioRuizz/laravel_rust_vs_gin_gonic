# Contrato da API

Os três servidores (Laravel Rust, Gin + pgx, Gin + GORM) implementam as mesmas rotas, com as
mesmas respostas. Os testes de equivalência (fase 1) conferem isso. Todas as rotas ficam sob
`/api`; `/up` é a checagem de saúde.

| Carga | Rota | Estado |
|---|---|---|
| JSON simples | `GET /api/json` → `200 {"mensagem":"Olá, mundo!"}` | fase 0 |
| CPU pesada | `GET /api/cpu` → monta e serializa uma resposta de cerca de 100 KB e calcula SHA-256 em rodadas | fase 1 |
| CRUD | `GET /api/itens/{id}`, `GET /api/itens?categoria=&limite=`, `POST /api/itens`, `PUT /api/itens/{id}` | fase 1 |
| Validação + auth | `POST /api/pedidos` com `Authorization: Bearer <JWT HS256>` | fase 1 |

Os detalhes de cada rota (campos, regras de validação, códigos de erro) entram na fase 1.
