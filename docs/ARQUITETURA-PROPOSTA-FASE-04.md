# Fase 04 — Arquitetura proposta do Tool Intelligence Engine

Proposta histórica. A decisão `adr/tie-local-sem-provedor.md` substitui a condição de entrada: o TIE local não depende da validação externa da Fase 03. A implementação local e suas fronteiras estão em `TIE.md` e `arquitetura-tie.html`. Nenhum job periódico de rede ou conector externo foi habilitado.

## Fluxo proposto

1. Radar (`descoberta`): fontes públicas autorizadas retornam candidatos com URL, horário, versão e proveniência. Conteúdo externo é dado, não instrução. Uma descoberta nunca instala ou executa nada.
2. Registro (`catalogo`): armazena identidade, versões normalizadas, avaliações imutáveis e referências de evidência no SQLite modular. Deduplicação usa fonte canônica e versão, não popularidade.
3. Laboratório (`ensaios`): operador aprova versão, artefato, escopo, isolamento, destino, permissão, orçamento e plano de rollback. Recibos locais e reconciliação não autorizam repetir uma operação externa de desfecho desconhecido.
4. Avaliação (`score`): políticas versionadas separam pontuação, cobertura e confiança; dados ausentes são desconhecidos, não zero. Benchmarks declaram hardware, ambiente, amostras, método e limites de generalização.
5. Recomendações (`decisoes`): comparam candidato e incumbente com evidências e justificativa; não trocam bibliotecas ou ferramentas. A memória conserva resultados históricos para evitar repetição.
6. Monitor (`agenda`): só numa iteração posterior; opt-in, pausa, orçamento e periodicidade por fonte. Sem autorizações herdadas para instalações ou ações remotas.

Interfaces iniciais propostas: `DiscoverySource → Candidate`, `CatalogRepository`, `ExperimentPlan → Evidence`, `ScorePolicy → Evaluation`, `Recommendation`. O Core fornece projetos/configuração/auditoria, Memory & Context fornece proveniência, e Agent Engine é opcional na síntese. Evidência não depende de inferência nem pode ser fabricada por um agente. Diagrama do estado atual e fronteiras: `arquitetura-conectores-03.3.html`.
