# Análise: de onde vem o custo do Laravel Rust na carga `pedidos`

Na rodada rápida na VM (ADR 0006), o Laravel Rust atendeu cerca de 13 mil req/s no `pedidos`,
contra cerca de 31 mil do Gin. Antes de publicar, separamos o custo em partes, para não atribuir
ao framework um custo que fosse de uma escolha nossa (por exemplo, o crate de JWT).

## Como medimos

Uma cópia experimental do servidor Laravel Rust (fora do repositório), com rotas que isolam
cada etapa. Mesmas condições da rodada: servidor nos núcleos 0–1 (2 CPUs), `oha` nos núcleos
4–6, 64 conexões, 5 s de aquecimento e 15 s de medição, com os mesmos corpos de pedido
(`corpos-pedidos.txt`). Custo por requisição = 2 CPUs ÷ vazão (o servidor fica saturado em
todas as variantes). Data: 03/12/2026, Laravel Rust 0.1.4.

| Rota experimental | O que faz | req/s | µs de CPU por requisição |
|---|---|---:|---:|
| `GET /api/json` | referência: JSON fixo | 36.801 | 54,3 |
| `POST /exp/vazio` | POST com o corpo do pedido, sem lê-lo | 35.191 | 56,8 |
| `POST /exp/sem-regras` | lê o corpo para um `#[laravel::input]` **sem nenhuma regra** | 15.690 | 127,5 |
| `POST /exp/validar` | lê e valida com as regras do contrato, sem auth | 14.949 | 133,8 |
| `POST /exp/so-auth` | só o guard JWT (`Authenticate::via`), sem ler o corpo | 28.272 | 70,7 |
| `POST /exp/auth-valid` | guard JWT + leitura + validação | 13.444 | 148,8 |
| `POST /api/pedidos` | a rota do benchmark | 13.290 | 150,5 |

## Conclusão

- **Cerca de 70 µs dos ~95 µs a mais do `pedidos` estão na leitura do corpo** para o tipo de
  entrada do Laravel Rust (`Valid<T>` com `#[laravel::input]`), mesmo sem nenhuma regra. As
  regras de validação custam cerca de 6 µs, e o guard JWT, cerca de 14 µs.
- A diferença para o Gin vem, portanto, da camada de entrada do framework, não do crate de JWT
  escolhido (`jsonwebtoken`). Esse é o caminho que a documentação do Laravel Rust manda usar
  ("Never use Axum's `Json<T>`… Always use Laravel's `Valid<T>`"), então o número do benchmark
  representa o uso idiomático.
- Não investigamos o interior dessa camada (por exemplo, os *transforms* de entrada aplicados
  por padrão). Fica como pista para quem quiser otimizar o framework.
