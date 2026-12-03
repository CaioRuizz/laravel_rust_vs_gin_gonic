# ADR 0005 — Detalhes do método de carga

- Status: aceita
- Data: 02/12/2026
- Complementa a ADR 0002 e substitui o item 5 do método dela (ordem dos servidores).

## Contexto

Ao implementar o orquestrador (`bench/executar.py`) apareceram detalhes que a ADR 0002 não
cobria e que mudam o resultado:

- o `oha` manda a mesma URL e o mesmo corpo a cada requisição, a não ser que receba arquivos;
- o ORM do Laravel Rust **pula o UPDATE quando nenhum campo mudou** (ADR 0004). Um `PUT` com o
  corpo sempre igual favoreceria o Laravel Rust depois da primeira escrita em cada linha;
- as escritas mudam a tabela, e a medição seguinte encontraria um banco diferente;
- só um servidor fica de pé por vez, então alternar servidores entre rodadas exigiria
  reiniciar e reaquecer a cada rodada.

## Alternativas

- Para variar as requisições: `wrk` com scripts Lua (sem taxa fixa), `k6` (gerador mais pesado)
  ou o próprio `oha` com `--urls-from-file` e `-Z` (um corpo por linha de arquivo).
- Para a ordem: alternar por rodada (reinicia e reaquece o servidor a cada rodada) ou girar a
  ordem de carga para carga.

## Critérios

- Toda requisição de escrita precisa de fato escrever, nos três servidores.
- Cada medição parte do mesmo estado: banco com a semente e servidor recém-iniciado.
- Manter o gerador leve e com taxa fixa e correção de *coordinated omission*.

## Decisão

1. **Cargas do CRUD separadas** em quatro: `crud-ler`, `crud-listar`, `crud-criar` e
   `crud-atualizar`. Com isso, cada número mede uma operação só.
2. **Entradas aleatórias e reprodutíveis**, geradas com semente fixa e iguais para todos os
   servidores: 20.000 URLs (ids e categorias) e 20.000 corpos por carga, passados ao `oha` com
   `--urls-from-file` e `-Z`. Os corpos do `PUT` sorteiam valores num espaço grande; conferimos
   no Postgres (`pg_stat_user_tables.n_tup_upd`) que cada `PUT` gerou um UPDATE.
3. **Estado inicial a cada bloco:** antes de cada servidor, em cada carga e em cada passo, o
   servidor é recriado (memória limpa). Nas cargas que usam o banco, o Postgres é recriado do
   zero, com a semente.
4. **Ordem dos servidores gira de carga para carga** (cada um começa uma carga). Dentro de um
   bloco, as rodadas de um servidor são seguidas.
5. **Gerador:** `oha` em container próprio, com 4 CPUs e 4 threads; 64 conexões no passo de
   vazão máxima; 256 conexões com `-q` e `--latency-correction` no passo de taxa fixa.
6. **Perfis:**
   - `rapido`: aquecimento de 5 s, 1 rodada de 10 s, taxa fixa por 10 s;
   - `completo`: aquecimento de 30 s, 3 rodadas de 60 s, taxa fixa por 60 s, após 15 s de
     aquecimento na mesma taxa.
7. **Recursos:** `docker stats` amostra a CPU e a memória do servidor, **do gerador e do
   Postgres** durante cada medição. CPU do gerador perto do teto (400%) indica que o gargalo é
   ele; CPU do Postgres perto do teto (200%) indica que a carga mede o banco, não o framework.
   Os dois casos ficam marcados no relatório.
8. **Rodadas de taxa fixa validadas:** a taxa fixa também tem N rodadas (3 no `completo`). Uma
   rodada que não atinge 98% da taxa pedida, ou que tem falhas, é **descartada e repetida**, até
   2 vezes. O relatório usa a mediana de cada percentil entre as rodadas válidas e lista as
   descartadas, com horário. Motivo: na rodada rápida, três medições travaram por cerca de 1 s
   e não atingiram a taxa; repetidas logo depois, as mesmas medições atingiram a taxa com p99
   entre 3 e 30 ms (`docs/validacao-do-metodo.md`).

## Consequências

- Cada carga mede uma operação isolada, não uma mistura realista. Uma mistura pode entrar
  depois, em outra ADR.
- Recriar o Postgres custa alguns segundos por bloco; o perfil `completo` leva cerca de 2 h 40 min.
