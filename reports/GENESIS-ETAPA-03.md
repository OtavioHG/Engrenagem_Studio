# Operação Genesis — Fase 03: Agent Intelligence

Estado: IN_PROGRESS. A primeira fatia local foi executada e testada em Linux/ext4. O parecer independente foi estático; os ajustes abaixo foram retestados localmente. Provedores externos não executam tarefas.

## Pré-requisitos e WAL

Foram lidos os relatórios das fases 01 e 02 e `docs/OPERACAO.md`. Revalidação antes da alteração: cinco cenários WAL e 52 testes de regressão em cada runtime, incluindo 23 do Core. Em WAL, o `init` de banco existente e o diagnóstico em leitura criaram `-wal` e `-shm` sem mudar o SHA-256 do SQLite descartável; o controle DELETE não criou auxiliares. Oito leitores concorrentes passaram; quatro leitores não viram uma gravação pendente e o rollback foi confirmado. Não foram ensaiados queda de energia, volume remoto ou diretórios sem escrita. O banco principal foi apenas lido para hash e não mudou. Os ensaios não abriram o banco do Hermes. Evidência: `../evidence/genesis-wal-revalidacao-20261205-224543.txt`.

## Funcional neste candidato

A migração aditiva e explícita `agentes migrar`, o registro persistente com diagnóstico, o roteador determinístico e a fila com dependências, checkpoints, cancelamento, retomada e histórico de resultados. O único adaptador executável é `local-texto`, com contagem e normalização em subprocesso real sem modelo. O catálogo distingue presença no PATH de execução disponível. Foram observadas versões locais de Hermes Agent, Codex e Claude Code via `--version`, sem login nem invocação de modelos. Modos e níveis são persistidos sem relaxar aprovação. Contexto da Fase 02 pode ser consultado em prévia local. Pareceres são registrados sob autoria declarada, sem atestação de identidade.

Arquivos: `engrenagem/agent_cli.py`, `engrenagem/__main__.py`, `engrenagem/engines/agent_*.py`, `engrenagem/engines/agents.py`, `tests/test_agents.py`, `benchmarks/phase03.py`; contratos e segurança em `../docs/architecture/agentes.md` e `../docs/security/fase03.md`.

## Evidências e limites

- `python3 -B -W error::ResourceWarning -m unittest discover -s tests -v` e `/usr/bin/python3` equivalente: 62 aprovados em cada ambiente, incluindo 10 novos para a fase. Reproduzidos e corrigidos: concessões expiradas que ocupavam vagas de outro projeto e início de worker após cancelamento prévio. Evidência: `../evidence/genesis-fase03-testes.txt`.
- `python3 -B -W error::ResourceWarning -m benchmarks.phase03`: 3 repetições por configuração, 4 tarefas sintéticas. Tempo mediano 825,714 ms com quatro invocações sequenciais da CLI; 256,344 ms em um único lote paralelo. CPU observada 761,193 e 333,913 ms; RSS pico mediano 34.224 e 35.148 KiB, respectivamente. SQLite ao final: 98.304 bytes em ambos. O contraste inclui o custo de abertura da CLI e não mede aceleração isolada do worker nem inferência. Dados: `../evidence/genesis-fase03-benchmark.jsonl`.
- Em aberto: execução de Hermes/Codex/Claude/OpenAI/modelo local, isolamento para código externo, identidade verificável do revisor e orçamento de modelos. Não houve migração do banco do projeto, operações Git de escrita ou alterações em AGENTS.md.

## Depois da revisão independente

- A última checagem e o lançamento do subprocesso fixo agora são serializados com cancelamento, desabilitação e arquivamento no SQLite. A espera ocorre fora da transação e a publicação revalida agente/projeto. Revogar um agente cancela suas execuções já reclamadas. Cancelar um worker já iniciado ainda não garante interrupção instantânea.
- A concessão usa `CLOCK_BOOTTIME` e ID do boot, em vez de hora civil. A margem de finalização não autoriza novas partidas. Isso não garante execução física exatamente uma vez após suspensão prolongada ou perda de processo.
- `inspecionar` permite conferir o texto persistido antes da aprovação. Foram corrigidos o limite prematuro de roteamento, a paginação de catálogo e pareceres e o registro de falhas de preparação do worker.
- Revalidação a partir de workspaces descartáveis: 69 testes passaram em cada runtime, sem alteração do hash do banco principal. Veja `../evidence/genesis-fase03-pos-revisao.txt`.
- Benchmark do candidato corrigido, mesma metodologia: 846,515 ms mediana com quatro invocações sequenciais da CLI, 238,165 ms com um lote paralelo. CPU observada 784,651 e 322,920 ms; RSS mediano 34.392 e 35.268 KiB; SQLite 98.304 bytes. Veja `../evidence/genesis-fase03-benchmark-pos-revisao.jsonl`.
