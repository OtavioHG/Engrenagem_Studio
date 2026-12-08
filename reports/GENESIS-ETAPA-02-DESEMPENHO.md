# Desempenho — Fase 02

Execução em Linux/ext4, Ryzen 3 2200G e CPython 3.14.9/SQLite 3.53.1. Corpus determinístico: 240 arquivos Python sintéticos em 10 pastas (393.226 bytes). Três repetições por modo, alternando ordem, com workspace novo por amostra. Cada linha abaixo mede um processo CLI frio; não se limpou o cache de páginas do SO. RSS é o pico por processo, CPU é tempo de usuário+sistema, disco é tamanho do arquivo SQLite após a ação (sem auxiliares transitórios). Não é benchmark de memória/Obsidian, VRAM ou de repositórios reais.

Reprodução (bancos descartáveis em `$TMPDIR`): `python3 -B -W error::ResourceWarning benchmarks/phase02.py --arquivos 240 --repeticoes 3`. Dados brutos em `../evidence/genesis-fase02-benchmark.jsonl`.

| Modo | Ação | Tempo mediano (ms) | CPU mediana (ms) | RSS pico mediano (KiB) | SQLite (bytes) |
|---|---|---:|---:|---:|---:|
| FTS5 | inicial | 429,313 | 417,650 | 34.872 | 1.511.424 |
| FTS5 | sem mudanças | 140,850 | 139,361 | 31.628 | 1.511.424 |
| FTS5 | um arquivo alterado | 147,693 | 138,595 | 31.888 | 1.527.808 |
| FTS5 | busca de um termo | 125,266 | 124,015 | 31.516 | 1.527.808 |
| Textual | inicial | 416,575 | 404,283 | 33.824 | 856.064 |
| Textual | sem mudanças | 139,878 | 138,584 | 31.500 | 856.064 |
| Textual | um arquivo alterado | 153,080 | 142,674 | 31.880 | 864.256 |
| Textual | busca de um termo | 185,528 | 182,527 | 31.900 | 864.256 |

Nas três repetições, o cache evitou reanalisar e regravar todos os arquivos inalterados, mas continuou lendo o conteúdo para confirmar o SHA-256. FTS5 encontrou o mesmo trecho sintético mais rápido neste corpus, ao custo de um arquivo de banco maior. Isso não demonstra superioridade noutros tamanhos, tipos de consulta ou hardware.

## Repetição após a revisão estática

Mesma metodologia e corpus. Dados brutos: `../evidence/genesis-fase02-benchmark-pos-revisao.jsonl`.

| Modo | Ação | Tempo mediano (ms) | CPU mediana (ms) | RSS pico mediano (KiB) | SQLite (bytes) |
|---|---|---:|---:|---:|---:|
| FTS5 | inicial | 471,808 | 457,766 | 36.572 | 1.347.584 |
| FTS5 | sem mudanças | 141,809 | 140,430 | 33.164 | 1.347.584 |
| FTS5 | um arquivo alterado | 144,187 | 134,981 | 33.676 | 1.363.968 |
| FTS5 | busca de um termo | 129,735 | 128,478 | 32.904 | 1.363.968 |
| Textual | inicial | 422,052 | 409,447 | 35.352 | 856.064 |
| Textual | sem mudanças | 140,164 | 138,862 | 33.160 | 856.064 |
| Textual | um arquivo alterado | 153,726 | 144,180 | 33.424 | 864.256 |
| Textual | busca de um termo | 179,195 | 177,865 | 33.304 | 864.256 |
