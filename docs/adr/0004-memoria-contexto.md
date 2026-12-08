# ADR 0004 — Extensão aditiva de memória e contexto

Estado: ACCEPTED para a Fase 02 em Linux; revisão independente estática sem bloqueadores e correções retestadas.

Preservar as tabelas, a marca e `user_version` do Core. Aplicar uma versão independente, explícita e aditiva no mesmo arquivo, sob a transação do Core: DDL, metadados da extensão e evento são inseparáveis. O rollback é por transação; não oferecer downgrade destrutivo. Em uso com dados reais, fazer um backup consistente antes da migração e verificar sua restauração separadamente.

Indexação incremental: SHA-256 do conteúdo define se uma entrada é reaproveitada. A coleta e análise acontecem fora da transação de escrita. A comparação da geração impede que uma coleta concorrente independente sobrescreva um resultado mais recente. Metadados, trechos, índice de busca e evento mudam na mesma transação.

Texto primeiro: FTS5 opcional com fallback pela busca textual normalizada. Índices vetoriais, APIs externas e serviço residente foram rejeitados para esta fase por falta de benefício medido e maior superfície operacional. Comparar FTS5 e busca textual com a mesma árvore sintética; não extrapolar para todos os repositórios.

A busca normaliza a consulta e a cópia no índice, sem alterar o conteúdo mostrado. A ordem é estável por projeto: memória por recência, contexto por caminho e linha. Não usar BM25 global, que permitiria ao conteúdo de outro projeto alterar os resultados limitados. O cursor inclui projeto, pasta e geração; reindexação invalida a paginação anterior. Bancos FTS5 produzidos pelo candidato preliminar são recusados para não consultar índices com normalização antiga; não há conversão silenciosa e o banco oficial não recebeu a migração.

Limites aceitos: não há snapshots históricos de arquivos, relações de dependência resolvidas em tempo de execução, busca semântica real, autenticação por agente nem tokenizador de modelo. O mecanismo é local, de usuário único e com fronteira de workspace confiável. A exclusão heurística não é DLP. Eventos não incluem texto nem caminhos indexados.
