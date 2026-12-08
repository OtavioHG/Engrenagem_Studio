# Roadmap

| Fase | Estado | Escopo e condição de saída |
|---|---|---|
| 00 Discovery | VALIDATED | Inventário da raiz, ferramentas, hardware, auditorias e bloqueios registrados. |
| 01 Genesis Core | TESTED | Configuração, SQLite, projetos, módulos, barramento, logs e diagnóstico; aceite limitado ao ambiente e aos critérios verificados em `VALIDATION.md`. |
| 02 Memory & Context | TESTED | CLI, migração, memória versionada, índice incremental, busca textual/FTS5, Markdown e recuperação exercitados; revisão estática sem bloqueadores, correções retestadas. |
| 03 Agent Engine | IN_PROGRESS | Primeira fatia local testada: registro, fila supervisionada e processamento textual fixo; execução de provedores, isolamento para terceiros e identidade verificável pendentes. |
| 03.1 Agent Engine Hardening | IN_PROGRESS | Encerramento local e telemetria testados após parecer independente; integração real com provedores segue pendente. |
| 03.2 Recuperação durável | TESTED (local) | Diário, reconciliação idempotente, rollback e retomada em fixtures. |
| 03.3 Conectores externos | BLOCKED | Validação externa pendente e independente do TIE. Codex, Claude Code e Hermes desabilitados na fila; nenhum LIVE_VALIDATED. |
| 04 Tool Intelligence | TESTED (local) | Catálogo, descoberta por exportação, avaliação, recomendação, monitor de cache e benchmark sintético supervisionado; 155 testes por runtime. Transportes externos, execução de terceiros e monitoramento de rede não habilitados. |
| 05 Engineering & Quality | TESTED (local) | CLI de requisitos, planejamento, construção em árvore virtual, validação por evidências e evolução. 172 testes por runtime; revisão focal sem bloqueadores. Não equivale a prontidão de produção. |
| 06 Design Studio | TESTED (local) | Workspace visual, editor e 12 áreas exercitados em Chromium isolado via CDP; 180 testes por runtime e revisão independente focal. Playwright não instalado. Shell e extensões executáveis desabilitados. |
| 07 Integração total | TESTED (local) | Núcleos locais integrados; demonstração 7/7 com atestação humana da árvore, 182 testes aprovados por runtime, 12 testes do editor e 12 áreas no Chromium. Revisão independente sem bloqueadores; migração apenas em cópias e banco principal íntegro e inalterado. Veja `reports/GENESIS-ETAPA-07.md`. |
| 08 Release | CANDIDATE (local) | Instalação desde as fontes, matriz de suporte, auditoria e validação local. Apache-2.0 adotada para código próprio. Publicação e CI hospedada pendentes. |

Permissões internas com identidade, isolamento de processos e controle de recursos fazem parte da evolução do Core antes de habilitar agentes ou plugins executáveis. PostgreSQL, Windows e conectores opcionais dependem de necessidade, ADR e teste próprio.

## Candidato de portfólio

A Fase 08 tem candidato local com fonte consolidada, documentação, CI declarada e auditoria. As prioridades seguintes são verificar a publicação da branch de portfólio, validação hospedada, instalação em outro ambiente suportado, ensaio de atualização/rollback e acessibilidade. Consulte [checklist](RELEASE_CHECKLIST.md).

A integração com REA Studio está planejada. O registro declarativo de origem `rea` usa o contrato v1 existente. Veja [integração REA Studio](docs/REA-STUDIO.md).
