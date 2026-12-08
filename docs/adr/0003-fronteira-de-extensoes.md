# ADR 0003 — Registro de extensões somente declarativo

Estado: ACCEPTED (escopo Genesis).

A primeira versão registra identificadores, versões e capacidades em metadados localmente. Uma capacidade é uma declaração, não uma concessão de permissão. Nenhum código externo é importado, baixado, executado ou descoberto automaticamente.

Alternativas: imports dinâmicos têm implementação simples, mas compartilham todos os privilégios do processo; subprocessos supervisionados permitem delimitar recursos, mas ainda exigem isolamento de arquivos, rede, ambiente e credenciais para serem uma fronteira auditável. Não há ameaça de plugin executando nesta versão porque não há execução de plugin.

O contrato futuro de execução terá autorização explícita, permissões mínimas, limites de tempo/recursos, entradas aprovadas e isolamento validado. Não chamar esse catálogo de sandbox ou ACL. Antes de habilitar execução, testar a fronteira em processos reais e obter aprovação para o novo escopo.
