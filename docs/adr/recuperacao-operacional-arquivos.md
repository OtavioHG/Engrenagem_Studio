# ADR — Registrar saídas de workers antes da finalização SQLite

Estado: aceito no candidato Fase 03.2; validação local concluída, parecer independente em aberto.

## Contexto

Retentar a transação cobre contenção breve; nenhum número finito de retentativas preserva em disco a prova já observada quando o SQLite continua indisponível. O armazenamento operacional existente continua canônico para fila e permissões.

## Alternativas

- Só SQLite e mais retentativas: simples, mas perde confirmação ao esgotar tentativas ou cair o supervisor.
- Segundo SQLite: oferece SQL e integridade, mas adiciona outro ciclo de lock/migração e não elimina problemas de mídia, nem permite commit atômico com a fila sem acoplamento adicional.
- Log append-only: permite histórico, mas exige framing/reparo de cauda, controle de concorrência e compactação; um registro danificado pode afetar os seguintes.
- Um arquivo atômico por execução: replay unitário, nomes idempotentes, parsing limitado e retenção apenas até o commit. Uma tabela aditiva pequena mantém recibos para resolver falha após commit. Escolhido para o worker local e quatro vagas.

## Consequências

Nova dependência de semântica Linux/filesystem local, custo de sincronização e necessidade de proteger e copiar o spool junto do banco. Falha simultânea nos dois meios é possível; recibo não implica execução exatamente uma vez. O layout mantém o resultado mínimo dentro do mesmo envelope para evitar publicação de dois arquivos parcialmente comprometidos. Detalhes do contrato e operação em `../RECUPERACAO-OPERACIONAL.md`; ensaios na Fase 03.2.
