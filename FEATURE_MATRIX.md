# Matriz funcional

| Componente | Estado do candidato | Implementação e verificação |
|---|---|---|
| Core Python e módulos | Implementado localmente | TOML validado, estado e diagnóstico na CLI, metadados de módulos. Carregamento de plugins executáveis planejado. |
| Projetos, eventos e SQLite | Implementado localmente | Cadastro e arquivamento, cursor paginado, evento na mesma transação, esquema identificado e inicialização idempotente. WAL e concorrência são exercitados com fixtures. |
| Memória e base de conhecimento | Implementada localmente | Versões, estados, proveniência, busca e importação/exportação Markdown. |
| Engenharia de contexto | Implementada localmente | Indexação limitada, incremental e por projeto, mapa paginado, busca FTS5/textual, exclusões e cotas. |
| Fila e agentes | Implementados localmente | Registro e roteamento, dependências, aprovação, trabalhador fixo, timeout, cancelamento e telemetria. |
| Adaptadores HTTP | Experimental offline | Planejamento, orçamento, validação de resposta e transporte sintético restrito ao loopback. |
| Codex | Experimental offline | Pré-voo da CLI pinada, ponte Unix e contrato de recibo. Inferência e fila externas desabilitadas. |
| Claude Code, Hermes e Ollama | Experimentos de contrato | Detecção, manifesto ou validação de formato onde implementados. Sessões reais permanecem pendentes. |
| Conectores MCP | Planejados para execução | Inventário e configuração histórica, ingestão de exports TIE. Conexão MCP integrada permanece sem validação no produto. |
| Recuperação operacional | Implementada localmente | Diários, replay idempotente de recibos, identificação de host/boot, falha e cancelamento reconciliados. Casos indeterminados exigem triagem. |
| Engenharia e qualidade | Implementadas localmente | Requisitos, planos, patches de árvore virtual, exportação, observação estática e vínculo com evidências e atestação humana. |
| Tool Intelligence Engine (TIE) | Implementado localmente | Importação de catálogo, avaliação, recomendações, monitor de cache e laboratório Bubblewrap com receitas fixas. |
| Studio | Implementado localmente | 12 áreas, navegação e inspeção, edição de arquitetura e cancelamento autorizados, conciliação habilitada por flag própria. Edição móvel completa e auditoria ampla de acessibilidade pendentes. |
| CLI | Implementada localmente | Subcomandos de Core, conhecimento, agentes, engenharia e tecnologia. |
| Benchmarks e testes | Implementados | Suítes Python e Node, Chromium por CDP, benchmarks sintéticos das fases 02, 03 e 07. Resultados em [validação](VALIDATION_REPORT.md). |
| Distribuição | Candidato local | Instalação a partir das fontes e pacote portátil. Apache-2.0 para código próprio. Histórico independente. CI hospedada é verificada separadamente. |
| REA Studio | Contrato declarativo disponível; integração planejada | Importação de diagrama v1 com origem `rea`, sem leitura ou execução externa. [Plano e fixture](docs/REA-STUDIO.md). |
