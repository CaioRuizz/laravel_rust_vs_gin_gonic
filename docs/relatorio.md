# Relatório: Laravel Rust × Gin

> Gerado por `make relatorio` a partir de `resultados/20261203-073519-completo/resumo.json`. Não edite à mão: a
> interpretação fica em [`relatorio-leitura.md`](relatorio-leitura.md).

**Rodada:** perfil `completo`, de 2026-12-03T07:35:22+00:00 a 2026-12-03T10:16:39+00:00 (UTC), commit
`9901a12`.
**Máquina:** AMD Ryzen 7 5825U with Radeon Graphics, VM com 8 vCPU e 7,7 GiB
(`vm-benchmarks`), Docker 29.1.3, kernel 7.0.0-27-generic.
**Método:** 3 rodadas de 60 s de vazão máxima com
64 conexões, após 30 s de aquecimento; depois
3 rodadas válidas de 60 s a taxa fixa
(50% da menor vazão máxima), com 256 conexões e
correção de *coordinated omission*. Servidor com 2 CPUs, Postgres com 2, gerador (`oha`) com
3, cada um em núcleos próprios. Detalhes nas ADRs [0002](adr/0002-ambiente-e-metodo-de-medicao.md),
[0005](adr/0005-detalhes-do-metodo-de-carga.md) e [0006](adr/0006-vm-de-benchmark-como-referencia.md).

## Leitura dos resultados

Resumo em uma frase: **o Gin atende mais requisições por segundo em quase tudo o que é
trabalho do framework, o Laravel Rust ganha com folga no cálculo pesado, e nas escritas os
três ficam presos ao disco.** Os números abaixo são da tabela de vazão máxima; "×" é relativo
ao Gin + pgx.

### Onde cada um ganha

- **JSON simples (Laravel Rust 0,56×).** É o custo fixo de cada requisição. O Gin atende cerca
  de 66 mil req/s, e o Laravel Rust, cerca de 37 mil, os três com a CPU do servidor no teto.
  A taxa fixa conta outra história: no p99, o Laravel Rust fica em 1,4 ms, contra 2,0 ms dos
  dois Gin. No p99,9, porém, ele fica em 22 ms, contra 11 a 14 ms do Gin.
- **CPU pesada (Laravel Rust 1,73×).** Serializar um payload de 113 KB e calcular o SHA-256 é
  trabalho de linguagem, não de framework. Aqui o Rust rende 2.228 req/s, contra cerca de
  1.290 do Go. O p99 a taxa fixa também é menor: 2,3 ms, contra 6,5 a 6,8 ms.
- **CRUD, buscar por id (Laravel Rust 0,51×, Gin + GORM 0,72×).** Uma consulta por chave
  primária custa pouco ao Postgres, e o limite volta a ser a CPU do servidor. O custo por
  requisição do Laravel Rust (rota, *model binding*, ORM e serialização) é o dobro do Gin +
  pgx. O GORM fica no meio. A taxa fixa empata Laravel Rust e Gin + pgx no p99 (1,5 ms); o
  GORM fica em 4,1 ms.
- **Validação + auth (Laravel Rust 0,42×).** É a maior diferença do benchmark. Medimos por
  partes em [`analise-pedidos.md`](analise-pedidos.md): cerca de 70 µs dos ~95 µs a mais por
  requisição estão na leitura do corpo pelo tipo de entrada do framework (`Valid<T>` com
  `#[laravel::input]`), mesmo sem nenhuma regra. A validação custa cerca de 6 µs, e o JWT,
  cerca de 14 µs. É o caminho que a documentação do Laravel Rust manda usar. Na taxa fixa de
  6.535 req/s, os três ficam iguais no p99 (1,3 ms).

### Onde o banco ou o disco decide

- **CRUD, listar por categoria (0,86× e 0,89×).** Cada servidor bate num limite diferente: a
  CPU do Laravel Rust, a CPU do Postgres no Gin + pgx, e quase os dois no Gin + GORM. As
  diferenças são menores que nas cargas sem banco. O plano e os blocos lidos são os mesmos
  nas três implementações ([`validacao-do-metodo.md`](validacao-do-metodo.md)).
- **CRUD, criar e atualizar (cerca de 5 mil req/s para os três).** Nenhuma CPU chega ao teto: o
  limite é a gravação do WAL em disco (`fsync`) a cada *commit*. As faixas entre rodadas se
  sobrepõem, e as diferenças de vazão estão dentro do ruído.
- **A latência de cauda das escritas não serve para comparar.** Na taxa fixa, o p50 dos três
  fica entre 4,5 e 5,8 ms em todas as rodadas. Mas cada servidor teve rodadas com p99 perto de
  10 ms e outras com p99 de centenas de milissegundos, sem padrão por servidor. O Laravel Rust
  no `crud-criar`, por exemplo, variou de 9,9 ms a 1,2 s; no `crud-atualizar`, de 9,0 a
  326 ms. São pausas do disco do Umbrel, que é compartilhado com outras VMs e apps, e não do
  servidor. Por isso essas medianas aparecem marcadas com ⚠ e ficam fora das conclusões.

### Memória e imagem

O Laravel Rust usa mais memória que o Gin: 16 MiB parado e de 22 a 38 MiB no pico, contra 3 a
5 MiB parado e de 10 a 21 MiB no pico. Mesmo assim, são valores pequenos para os três. As
imagens têm tamanho parecido (54 MiB contra 47 MiB).

### Cuidados

- O Laravel Rust é **beta** (lançado em 30/11/2026; a versão 0.1.4 é de 01/12/2026). Os números valem para essa versão e
  devem mudar. O custo da camada de entrada é a pista mais clara para otimizar o framework.
- Uma máquina, uma configuração: servidor com 2 CPUs, 64 conexões na vazão máxima e Postgres
  17 local. Os números comparam os três entre si e não são capacidade absoluta.
- O código segue o jeito recomendado de cada framework, não o mais rápido possível (ADRs 0003
  e 0004). Um Laravel Rust com `Json<T>` do Axum, por exemplo, mediria outra coisa.
- Uma primeira tentativa da rodada completa parou após 5 minutos, porque o gerador de carga
  ficou sem memória com o limite de 1 GB (corrigido para 4 GB, commit `9901a12`). Ela foi
  descartada inteira. Esta rodada não teve nenhuma rodada de taxa fixa descartada, e nenhuma
  requisição falhou.

## Vazão máxima

![Vazão máxima relativa ao Gin + pgx](relatorio/vazao-relativa.svg)

Mediana das rodadas, com a faixa entre a pior e a melhor entre parênteses. "Limite"
aponta o recurso no teto durante a medição (CPU média ≥ 160% de 200%).

| Carga | Laravel Rust (req/s) | Gin + pgx (req/s) | Gin + GORM (req/s) | Limite |
|:--|--:|--:|--:|:--|
| JSON simples | 36.978 (36.807–37.215) | 66.462 (66.068–66.514) | 65.585 (65.463–66.033) | CPU do servidor |
| CPU pesada | 2.228 (2.227–2.234) | 1.291 (1.286–1.305) | 1.294 (1.289–1.301) | CPU do servidor |
| CRUD: buscar por id | 16.676 (16.569–17.156) | 32.413 (31.715–32.769) | 23.418 (23.278–23.624) | CPU do servidor |
| CRUD: listar por categoria | 11.450 (11.400–11.619) | 13.387 (13.206–13.538) | 11.921 (11.881–11.933) | varia por servidor (ver Recursos) |
| CRUD: criar | 5.787 (5.297–6.001) | 5.289 (5.112–5.873) | 5.380 (5.301–5.430) | nenhuma CPU no teto (espera de disco/rede) |
| CRUD: atualizar | 5.248 (5.130–5.534) | 5.340 (5.175–5.563) | 4.606 (4.545–4.855) | nenhuma CPU no teto (espera de disco/rede) |
| Validação + auth | 13.070 (12.028–13.196) | 30.812 (30.507–31.367) | 28.949 (28.042–31.447) | CPU do servidor |

## Latência a taxa fixa

![Latência p99 a taxa fixa](relatorio/latencia-p99.svg)

Mediana das rodadas válidas. Ao lado do p99, a faixa entre a melhor e a pior rodada; ⚠ marca as
medianas instáveis (pior rodada acima de 3× a melhor), que dependem de qual rodada
pegou uma pausa do ambiente e não devem ser comparadas entre servidores.

| Carga | Taxa fixa (req/s) | Servidor | p50 (ms) | p99 (ms) | p99,9 (ms) | Rodadas válidas | Descartadas (início, UTC) |
|:--|--:|:--|--:|--:|--:|--:|:--|
| JSON simples | 18.489 | Laravel Rust | 0,49 | 1,38 (1,38–1,46) | 22,14 | 3 | — |
| JSON simples | 18.489 | Gin + pgx | 0,31 | 1,98 (1,91–1,99) | 11,12 | 3 | — |
| JSON simples | 18.489 | Gin + GORM | 0,31 | 1,96 (1,95–2,02) | 14,22 | 3 | — |
| CPU pesada | 645 | Laravel Rust | 0,95 | 2,33 (2,33–2,34) | 2,60 | 3 | — |
| CPU pesada | 645 | Gin + pgx | 1,42 | 6,84 (6,42–8,78) | 13,04 | 3 | — |
| CPU pesada | 645 | Gin + GORM | 1,41 | 6,52 (6,15–8,47) | 14,33 | 3 | — |
| CRUD: buscar por id | 8.338 | Laravel Rust | 0,56 | 1,51 (1,51–1,55) | 5,89 | 3 | — |
| CRUD: buscar por id | 8.338 | Gin + pgx | 0,42 | 1,51 (1,47–1,52) | 4,91 | 3 | — |
| CRUD: buscar por id | 8.338 | Gin + GORM | 0,62 | 4,08 (3,98–4,12) | 8,19 | 3 | — |
| CRUD: listar por categoria | 5.725 | Laravel Rust | 0,61 | 1,78 (1,64–2,02) | 6,25 | 3 | — |
| CRUD: listar por categoria | 5.725 | Gin + pgx | 0,52 | 2,50 (2,43–2,70) | 6,06 | 3 | — |
| CRUD: listar por categoria | 5.725 | Gin + GORM | 0,74 | 5,86 (5,46–6,38) | 12,39 | 3 | — |
| CRUD: criar | 2.645 | Laravel Rust | 5,49 | 924,30 (9,95–1.188,10) ⚠ | 977,18 | 3 | — |
| CRUD: criar | 2.645 | Gin + pgx | 4,53 | 11,52 (9,10–210,22) ⚠ | 32,10 | 3 | — |
| CRUD: criar | 2.645 | Gin + GORM | 5,46 | 161,75 (9,87–450,98) ⚠ | 363,05 | 3 | — |
| CRUD: atualizar | 2.303 | Laravel Rust | 5,53 | 9,32 (9,00–325,72) ⚠ | 26,17 | 3 | — |
| CRUD: atualizar | 2.303 | Gin + pgx | 4,59 | 41,53 (16,07–80,26) ⚠ | 102,06 | 3 | — |
| CRUD: atualizar | 2.303 | Gin + GORM | 5,58 | 105,59 (47,86–482,27) ⚠ | 245,17 | 3 | — |
| Validação + auth | 6.535 | Laravel Rust | 0,52 | 1,29 (1,28–1,30) | 4,15 | 3 | — |
| Validação + auth | 6.535 | Gin + pgx | 0,31 | 1,27 (1,17–1,29) | 4,25 | 3 | — |
| Validação + auth | 6.535 | Gin + GORM | 0,30 | 1,31 (1,17–2,87) | 4,39 | 3 | — |

## Recursos durante a vazão máxima

![Memória do servidor no pico](relatorio/memoria-pico.svg)

CPU média na rodada mediana (100% = 1 CPU; servidor e Postgres têm 2 CPUs cada).

| Carga | Servidor | CPU servidor | CPU Postgres | CPU gerador | Memória ociosa (MiB) | Memória pico (MiB) |
|:--|:--|--:|--:|--:|--:|--:|
| JSON simples | Laravel Rust | 196% | 2% | 89% | 16,0 | 25,1 |
| JSON simples | Gin + pgx | 184% | 3% | 140% | 3,0 | 10,4 |
| JSON simples | Gin + GORM | 185% | 2% | 137% | 3,5 | 10,3 |
| CPU pesada | Laravel Rust | 200% | 3% | 9% | 16,3 | 38,1 |
| CPU pesada | Gin + pgx | 178% | 3% | 6% | 3,5 | 15,3 |
| CPU pesada | Gin + GORM | 184% | 2% | 6% | 4,3 | 16,1 |
| CRUD: buscar por id | Laravel Rust | 195% | 81% | 53% | 16,8 | 34,1 |
| CRUD: buscar por id | Gin + pgx | 172% | 137% | 85% | 3,5 | 19,6 |
| CRUD: buscar por id | Gin + GORM | 175% | 109% | 65% | 4,3 | 17,4 |
| CRUD: listar por categoria | Laravel Rust | 194% | 114% | 40% | 16,3 | 31,2 |
| CRUD: listar por categoria | Gin + pgx | 126% | 169% | 40% | 3,6 | 20,9 |
| CRUD: listar por categoria | Gin + GORM | 158% | 158% | 37% | 4,1 | 18,9 |
| CRUD: criar | Laravel Rust | 100% | 63% | 24% | 16,5 | 34,6 |
| CRUD: criar | Gin + pgx | 49% | 56% | 22% | 3,3 | 20,2 |
| CRUD: criar | Gin + GORM | 80% | 77% | 20% | 3,7 | 20,0 |
| CRUD: atualizar | Laravel Rust | 124% | 87% | 22% | 16,6 | 33,3 |
| CRUD: atualizar | Gin + pgx | 49% | 64% | 23% | 3,7 | 18,8 |
| CRUD: atualizar | Gin + GORM | 92% | 95% | 19% | 4,8 | 20,2 |
| Validação + auth | Laravel Rust | 195% | 2% | 42% | 16,1 | 22,0 |
| Validação + auth | Gin + pgx | 184% | 2% | 81% | 3,5 | 10,2 |
| Validação + auth | Gin + GORM | 183% | 2% | 81% | 4,0 | 11,2 |

**Tamanho das imagens:** `lrbench/laravel-rust:dev` 53,5 MiB, `lrbench/gin:dev` 46,5 MiB, `lrbench/oha:1.16.0` 35,6 MiB.
