# ADR 0002 — SQLite único e eventos transacionais

Estado: ACCEPTED (escopo Genesis).

Banco no diretório `data/`, não versionado; abertura com marca da aplicação e versão do esquema (`application_id` e `user_version`) e tempo de espera limitado.[3] O produto não assume que o executável `sqlite3` e o módulo do Python usam a mesma biblioteca. A unidade de concorrência é uma transação curta, com bloqueio de escrita explícito quando necessário; não executar callbacks, rede ou subprocessos dentro dela.

Decisão: `init` não abre um banco existente para escrita; usa `mode=ro` e verifica marcadores e as definições esperadas na tabela de esquema.[4][5] A comparação estrita do DDL é deliberada: somente o esquema gerado pelo produto é homologado; um dump editado manualmente pode ser rejeitado. Um banco novo é inicializado em diretório temporário privado no mesmo volume, fechado e publicado com `renameat2(RENAME_NOREPLACE)` no Linux; se outro processo publicar antes, o destino é verificado em leitura.[6] Não há fallback que sobrescreva o destino. Sistemas sem suporte a essa primitiva precisam de um adaptador futuro.

Alterações do domínio e os eventos correspondentes entram na mesma transação. Consumidores leem um lote ascendente e administram seu próprio cursor; não há promessa de entrega exatamente uma vez nem assinante residente. O fluxo é também trilha operacional de mutações, não log forense resistente a uma pessoa com acesso à conta do SO. Logs operacionais no stderr não incluem a carga das operações.

Alternativas: callbacks síncronos não resistem à saída do processo; Redis/PostgreSQL adicionariam serviços sem necessidade validada; gravar em arquivo separado de eventos cria uma segunda escrita que pode ficar incoerente. Riscos aceitos: serialização de escritas, crescimento do histórico e ausência de replicação. Rever retenção, estratégia de backup e migrações futuras antes de um release; ativação de WAL só mediante comparação no armazenamento alvo.

## Sources

[3] https://www.sqlite.org/pragma.html — SQLite: PRAGMA statements
[4] https://www.sqlite.org/uri.html — SQLite: URI Filenames
[5] https://www.sqlite.org/schematab.html — SQLite: The Schema Table
[6] https://man7.org/linux/man-pages/man2/renameat2.2.html — Linux man-pages: rename(2)
