# Validação do método (fase 2)

Rodada rápida (`make bench PERFIL=rapido`, 02/12/2026): 7 cargas × 3 servidores, 1 rodada de
10 s em cada passo. Serve para validar o método, **não** para comparar os frameworks: os números
desta rodada não são publicados.

## O que se confirmou

- **Nenhuma falha de requisição** nas 21 combinações: todas as respostas tiveram o status
  esperado (`200` ou `201`).
- **O gerador não é gargalo:** o `oha` usou no máximo cerca de 180% dos 400% de CPU que tem.
- **Ruído entre medições:** o `gin-pgx` e o `gin-gorm` rodam código idêntico nas cargas `json`,
  `cpu` e `pedidos` e ficaram a até cerca de 4% um do outro. Diferenças menores que isso, em
  rodadas de 10 s, não significam nada.
- **Os servidores saturam a CPU** nas cargas sem banco (cerca de 165% a 170% dos 200%).
- **Toda requisição de escrita escreve:** no `crud-atualizar`, o Postgres registrou um UPDATE por
  `PUT` (`n_tup_upd`), inclusive no Laravel Rust, que pularia o UPDATE se nada mudasse.

## O que mudou no método

1. **Travadas passageiras do ambiente.** Em três medições de taxa fixa (Laravel Rust no
   `crud-ler`; Laravel Rust e GORM no `crud-atualizar`), o servidor não atingiu a taxa e o p99
   passou de 0,9 s. As três caíram em duas janelas de tempo (22h13 e 22h21–22h22). Repetidas
   logo depois, duas vezes cada, todas atingiram a taxa, com p99 entre 3 e 30 ms. Mais 256
   conexões no lugar de 64 não reproduziram o problema. Conclusão: pausa do ambiente (macOS
   ou Docker Desktop), não dos servidores. Daí a validação das rodadas de taxa fixa (ADR 0005,
   item 8).
2. **O banco é o gargalo no `crud-listar`.** O Postgres ficou em cerca de 170% dos 200% de CPU
   com os três servidores, e os servidores Go usaram menos da metade da CPU deles. O mesmo
   servidor variou até cerca de 35% entre rodadas de 10 s. Investigação:
   - os três geram o mesmo plano (`EXPLAIN`), leem os mesmos 7 blocos e devolvem as mesmas 20
     linhas por chamada (`pg_stat_statements`);
   - os três abrem as 32 conexões do pool;
   - com o `pg_stat_statements` ligado, os três empataram (cerca de 8.300 a 9.900 req/s).

   Conclusão: nessa carga, o número mede sobretudo o banco. O relatório mostra a CPU do
   Postgres e a dispersão entre rodadas ao lado de cada número, e o Postgres passou a ser
   amostrado (ADR 0005, item 7). O `pg_stat_statements` derruba a vazão e fica fora das
   medições; serve só para diagnóstico.

## Rodada rápida na VM de referência (03/12/2026)

Mesma rodada rápida, agora na VM `Benchmarks` (ADR 0006: 8 vCPU, núcleos fixados para servidor,
banco e gerador, pausa de 60 s entre cargas). Os números dela também não são publicados.

- **Nenhuma falha e nenhuma rodada descartada** nas 21 combinações; todas as taxas fixas
  foram atingidas.
- **Ruído muito menor que no Mac:** o `gin-pgx` e o `gin-gorm`, com código idêntico, ficaram a
  até **0,6%** um do outro em `json`, `cpu` e `pedidos` (no Mac, até 4%).
- **O gerador não é gargalo:** no máximo cerca de 120% dos 300% de CPU dele.
- **Temperatura do Umbrel:** 68,8 °C no início (logo depois do build das imagens) e 64,3 °C no
  fim, faixa normal.
- **As escritas medem o disco:** em `crud-criar` e `crud-atualizar`, os três ficaram perto de
  5.000 req/s, com servidor e banco longe do teto de CPU. O limite é o `fsync` do WAL do
  Postgres no disco virtual da VM. O relatório deixa isso explícito: nessas cargas, a
  diferença entre os frameworks quase não aparece.
- **Ponto a observar na rodada completa:** uma única medição de taxa fixa do `gin-pgx` no
  `crud-atualizar` teve p99 de 146 ms (as outras ficaram entre 13 e 19 ms). Com 3 rodadas, a
  mediana mostra se é recorrente.
