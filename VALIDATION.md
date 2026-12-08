# Critérios de validação

Execute os comandos na raiz, em Linux com Python ≥3.11 e SQLite disponível no runtime. Estado TESTED significa que testes foram executados aqui; não implica aprovação de produção.

| Gate da fase 01 | Evidência esperada |
|---|---|
| Diagnóstico e configuração | `diagnostico` sem criar banco; erro de configuração antes de escrever; caminho personalizado aceito. |
| Ownership e SQLite | `init` idempotente e concorrente, sem pedir escrita em banco existente; recusa SQLite vazio preexistente, esquema incompleto, alterado ou mais novo, e auxiliares órfãos; `PRAGMA integrity_check` retorna `ok`. |
| Projetos | Cadastro e arquivamento entre processos; canonicalização e duplicata rejeitada. |
| Registro de módulos | Metadados sobrevivem à execução; capacidades malformadas são recusadas. |
| Eventos | Cursor monotônico em uso normal, limites verificados e rollback no cadastro, arquivamento e registro de módulo se o evento falhar. |
| Logs | JSON no stdout; erros e mensagens operacionais no stderr; sem carga de mutação no log. |
| Recuperação inicial | Testar rollback e exercitar backup SQLite em dado descartável; não confundir com backup automático. |
| Preservação | Comparar os hashes dos logs iniciais e conferir MASTER_PROMPT contra a mensagem fornecida. |

Comandos: `python3 -B -W error::ResourceWarning -m unittest discover -s tests -v`; `python3 -B scripts/validar_genesis.py`. Evidência inicial: `evidence/genesis-validation.txt`. Evidência do candidato após as correções: `evidence/genesis-revisao-sqlite.txt` (23 testes e restauração nos dois ambientes locais). A validação se limita ao Linux disponível; Ruff, mypy, Semgrep, Windows e benchmarks não foram executados.

Fase 03.2: instanciar workspaces descartáveis e repetir a suíte acima com `python3` e `/usr/bin/python3`; comparar os 91 nomes anteriores, 22 novos e o hash do banco principal. Gate dinâmico TESTED (113 em cada ambiente; `evidence/genesis-fase03.2-revalidacao.txt`). Revalidação focal independente: PASS nos três últimos achados (estática). Integrações externas e queda elétrica NOT RUN.

Fase 03.3: 133 testes únicos em cada ambiente (127 da rodada anterior e 6 adicionais); hashes do núcleo e banco conferidos (`evidence/genesis-fase03.3-codex-autenticacao-testes.txt`). Login oficial do Codex reconhecido offline, TLS público verificado e entrega à ponte local sem envio ao provedor. Pré-voo autenticado de `exec`, inferência, cancelamento e recuperação remotos NOT RUN. Nenhum conector `LIVE_VALIDATED`.

Fase 04: `evidence/genesis-fase04-final.txt` registra 155/155 testes nos dois runtimes, sem skips; os mesmos 133 casos da Fase 03.3 e 22 novos. Manifesto do candidato e SHA-256 do banco principal conferidos; parecer independente descrito em `reports/GENESIS-ETAPA-04.md`. Os logs de 146 e 150 casos são históricas rodadas intermediárias; `evidence/genesis-fase04-fechamento.txt` não vale como evidência final porque o código mudou durante a execução. Casos TIE operam em workspaces descartáveis; Bubblewrap e o subprocesso da receita fixa são reais, dados e exportações são sintéticos, e mudança de boot é simulada. Coleta de rede, inferência e execução de ferramentas de terceiros NOT RUN.

Fase 05: `evidence/genesis-fase05-final.txt` registra 172/172 testes em Python 3.14.9 e 3.14.10, sem skips: 155 preservados e 17 novos. Manifesto e SHA-256 do banco principal conferidos. O parecer independente focal está registrado em `reports/GENESIS-ETAPA-05.md`. Reproduza com `scripts/validar_engenharia_05.py` em cópia privada; `--preflight` verifica os nove casos dependentes de módulos auxiliares, não a regressão toda. Falhas de SQLite e fsync foram injetadas em fixtures descartáveis; inferência, migração do banco principal e prontidão de produção não foram validadas.
