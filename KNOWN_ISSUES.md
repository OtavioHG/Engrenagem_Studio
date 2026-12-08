# Problemas conhecidos

- BLOCKED — `AGENTS.md`: a aprovação exigida pelo runtime expirou. Não houve escrita nem tentativa de contornar a proteção; guia em `docs/OPERACAO.md`.
- DEGRADED — Figma (auditoria: HTTP 401/405), Semgrep e Hugging Face (OAuth sem autorização em modo não interativo) não aparecem no catálogo desta sessão. Não bloqueiam o Core. Semgrep local também não apareceu no PATH; a busca estática focal não equivale ao Semgrep.
- PLANNED — ACL interna, autorização de execução, supervisão de subprocessos, quotas, plugins executáveis, logs forenses e backup periódico. Não execute ferramentas de terceiros no Core.
- PLANNED — Testes Windows e na versão mínima Python 3.11. A detecção de Docker/Bubblewrap e da GPU não valida isolamento nem computação acelerada.
- PLANNED — Portabilidade da publicação sem sobrescrita além do ext4 testado. Se um journal exigir recuperação impedida pela abertura em somente leitura, preserve banco e auxiliares juntos e trate a recuperação como operação supervisionada. Recuperação após perda de energia não foi ensaiada.
- PLANNED — Paginação dos catálogos de projetos e módulos, retenção de eventos, migração de esquema e limites de escala. O leitor de eventos já limita o tamanho do lote.
- TESTED — Em bancos temporários Linux/ext4, abertura somente leitura em WAL deixa auxiliares no diretório mesmo sem mudar o hash do arquivo principal. O Studio não habilita WAL automaticamente.
- TESTED — Benchmark sintético de CPU/RAM/disco/tempo feito para a Fase 02; escalabilidade, outros ambientes e VRAM continuam PLANNED. Duração do unittest não é benchmark.
- DEGRADED — Fase 03.2: interrupção na primeira criação de `data/` com umask `0777` pode exigir intervenção para corrigir o modo; o spool em workspace já inicializado retoma automaticamente. Uma falha na triagem depois do replay pode ocultar contadores da CLI sem desfazer commits. Veja `reports/GENESIS-ETAPA-03.2.md`.
