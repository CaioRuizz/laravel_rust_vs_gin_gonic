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
