# Estado do projeto — Genesis

- Fase 00 / Discovery: VALIDATED. Veja `evidence/genesis-discovery.md`.
- Fase 01 / Core 0.1.0: TESTED no Linux. A revisão independente do primeiro candidato encontrou dois bloqueadores no SQLite; ambos foram corrigidos e retestados na suíte de 23 casos. Veja `VALIDATION.md` e `evidence/genesis-revisao-sqlite.txt`.
- Fase 02 / Memory & Context: TESTED em Linux/ext4. Revisão independente estática sem bloqueadores; correções retestadas localmente (52 testes em cada runtime). Banco principal sem migração aplicada. Veja `reports/GENESIS-ETAPA-02.md`.
- Fase 03 / Agent Intelligence: IN_PROGRESS. Registro, fila supervisionada e adaptador determinístico local TESTED; revisão estática recebida, ajustes retestados em dois runtimes (69 testes cada). Conectores externos sem execução. Veja `reports/GENESIS-ETAPA-03.md`.
- Fase 03.1 / Hardening: IN_PROGRESS. Cancelamento e rastreamento locais TESTED (91 testes por runtime, incluindo a correção do P1 de finalização apontado na segunda revisão estática). Contratos HTTP com orçamento testados com servidor sintético, sem inferência de terceiros. Veja `reports/GENESIS-ETAPA-03.1.md`.
- Fase 03.2 / Durable Execution Recovery: TESTED localmente em Linux/ext4 (113 testes por runtime). Correções dos dois pareceres retestadas; três últimos achados encerrados em revalidação focal independente. Banco principal sem migração aplicada; SHA-256 preservado. Veja `reports/GENESIS-ETAPA-03.2.md`.
- Fase 03.3 / Live Connector Validation: IN_PROGRESS. 133 testes únicos por runtime, banco principal e recuperação da 03.2 preservados. Codex CLI 0.172.0 reconhece o login oficial ChatGPT em sandbox offline (TESTED_LOCAL); ensaio autorizado sob condições, mas não iniciado. A revisão independente confirmou que franquia sem cobrança, restrição de rede e recibo integrado não foram comprovados. Inferência BLOCKED e fila DISABLED para Codex, Claude Code e Hermes. Veja `reports/GENESIS-ETAPA-03.3.md`.
- Fase 04 / Tool Intelligence Engine: TESTED no escopo local (155 testes únicos por runtime; 133 preservados, 22 novos). Revisão independente focal sem bloqueadores nos últimos reparos. Catálogo, avaliação, recomendações, monitor, laboratório sintético e recuperação independem de inferência externa. Sem migração do banco principal ou coleta externa. Veja `reports/GENESIS-ETAPA-04.md`.
- Fase 05 / Software Engineering & Quality: TESTED no escopo local. Regressão de 172 testes únicos por runtime (155 preservados e 17 novos); revalidação estática sem bloqueadores nos três reparos e duas lacunas revisados. Banco principal sem migração e com SHA-256 preservado. Veja `reports/GENESIS-ETAPA-05.md`.
- Fase 06 / Design Studio: TESTED no escopo local Linux/Chromium. Regressão de 180 testes por runtime (172 preservados e 8 novos), 12 testes de componentes, E2E das 12 áreas e revisão focal independente do bloqueador residual. Manifesto e SHA-256 do banco principal preservados. Não equivale a prontidão de produção. Veja `reports/GENESIS-ETAPA-06.md`.
- Fase 07 / Unified System Integration: TESTED no escopo local Linux/Chromium. Regressão de 182 casos por runtime (180 preservados, dois novos), 12 testes do editor e 12 áreas no Chromium. Demonstração original concluída em workspace descartável após atestação humana da árvore; revisão independente consolidada sem bloqueadores. Restauração ensaiada em cópias; banco principal íntegro em leitura, SHA-256 preservado, sem migração. Veja `reports/GENESIS-ETAPA-07.md` e `evidence/genesis-fase07-aceite-local.json`. Inferência externa permanece BLOCKED e fila DISABLED para Codex, Claude Code e Hermes.
- Fase 08: PLANNED, não iniciada.

| Capacidade | Estado | Evidência/limite |
|---|---|---|
| Configuração TOML e diagnóstico | TESTED | Testes em workspace descartável, inclusive recusa de caminho fora de `data/`. |
| SQLite, transações e estado | TESTED | Inicialização idempotente e concorrente sem sobrescrita, verificação de ownership/versão/DDL, persistência e rollback. O banco padrão foi inicializado no workspace, sem dados de teste. |
| Projetos | TESTED | Cadastrar, listar e arquivar sem alterar os arquivos. |
| Módulos | TESTED | Metadados locais e capacidades declaradas; sem concessão nem execução. |
| Barramento e auditoria operacional | TESTED | Eventos persistentes paginados; transação única com a mutação; logs sem dados do projeto. |
| Backup/restauração | TESTED | Ensaio em banco descartável; automação e política operacional PLANNED. |
| ACL, processos, plugins executáveis, quotas | PLANNED | Nenhum executor habilitado. |
| MCP opcional | DEGRADED | Inventário da sessão e três sondas; login das pendências não feito. |
| AGENTS.md | BLOCKED | Escrita protegida sem aprovação no prazo; `docs/OPERACAO.md` é guia manual, não auto-carregado. |

Registro histórico ao fim da Fase 07. Veja [estado da release](PROJECT_STATUS.md) e [próximas ações](NEXT_ACTIONS.md).
