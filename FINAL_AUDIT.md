# Auditoria final — Engrenagem Studio

## Estado e consolidação

A base local de `origin/main` e a HEAD original apontavam para `31837e8`, com dois commits e 11 arquivos. Na árvore original havia três arquivos rastreados alterados, oito removidos, 175 arquivos locais não rastreados e três arquivos ignorados relevantes, fora dos artefatos desta operação. A base remota local continha documentação e assets. A implementação executável das fases Genesis estava na árvore local. A comparação usou a referência oficial já baixada.

A branch `release/engrenagem-studio-portfolio` foi criada em worktree isolada a partir dessa referência. O backup privado completo inclui a árvore original, os arquivos ignorados e o Git. O pacote portátil foi preparado a partir do candidato versionado, com o banco operacional, o backup privado, perfis, caches e logs fora do conjunto de entrega.

Recuperados da base oficial: `CONTRIBUTING.md`, `SECURITY.md`, `PROJECT_STATUS.md`, `README.pt-BR.md`, `assets/banner.svg`, `assets/logo.svg`, `docs/en/ARCHITECTURE.md` e `docs/pt-BR/ARCHITECTURE.md`. Os SVGs preservam os bytes originais. README, changelog e roadmap integram o histórico público e o estado local verificável.

## Auditoria e correções

A revisão cruzou PROJECT_STATE, MASTER_PROMPT, NEXT_ACTIONS, ROADMAP e relatórios Genesis 01 a 07 com CLI, Core, armazenamento, eventos, memória/contexto, fila e adaptadores, conectores, diário operacional, engenharia/qualidade, TIE e Studio. A [matriz funcional](FEATURE_MATRIX.md) registra o estado observado e aponta onde as capacidades seguem experimentais ou planejadas.

- Ajuste de permissões no diretório temporário de inicialização SQLite sob umask extrema, com regressão específica.
- Validação da porta Studio antes de abrir o banco e remoção do caminho absoluto do ambiente do autor. A proteção da raiz fonte foi mantida.
- Browser E2E e avaliação HTTP passaram a funcionar em checkout sem banco operacional. A regressão histórica usa manifestos sanitizados de nomes de testes.
- Pré-voo Codex recebe um binário local explícito, preserva a verificação de hash e mantém o caminho de inferência externa desativado.
- Configuração versionada limitada ao TOML seguro. Logs brutos e dados operacionais ficaram em área privada. Capturas novas, guias, cases e workflow acompanham o candidato.

## Nota técnica e prontidão do candidato original

| Critério | Peso | Pontos | Fundamentação |
|---|---:|---:|---|
| Funcionalidade e integrações | 25 | 23 | Fluxos locais completos no escopo Genesis. Inferência externa e MCP em execução seguem pendentes. |
| Correção, persistência e recuperação | 20 | 19 | Concorrência, restauração e reconciliação testadas em fixtures. Recuperação operacional completa em produção ainda sem ensaio. |
| Segurança e privacidade | 20 | 17 | Bloqueios e testes locais, auditados. Scanner especializado indisponível e metadado pessoal histórico requer avaliação. |
| Testabilidade e desempenho | 20 | 17 | Suites, browser e benchmarks passam. Validação de CI hospedada e matriz de plataforma ampliada pendentes. |
| Documentação e distribuição | 15 | 14 | Guia bilíngue, arquitetura, caso de estudo, evidências e pacote. Licença pendente. |
| **Total** | **100** | **90** | **Candidato local com limites registrados.** |

**Portfólio:** pronto para avaliação local com demonstração, capturas e evidências. **Publicação:** candidato preparado, condicionado a escolha de licença, revisão do metadado histórico e autorização explícita. O workflow hospedado e o badge precisam da primeira execução após publicação. Veja [validação](VALIDATION_REPORT.md), [segurança](SECURITY_AUDIT.md) e [plano](GITHUB_RELEASE_PLAN.md).

## Preparação para publicação

O mantenedor escolheu Apache-2.0 para o código próprio e autorizou somente a publicação da branch de release, condicionada à revisão de dados pessoais. A preparação acrescentou a licença, inventário de terceiros, READMEs revisados e um exemplo do contrato REA v1. A nota de referência de 90/100 descreve o candidato consolidado antes da preparação.

A revisão prévia encontrou um e-mail pessoal no histórico oficial. O mantenedor autorizou um snapshot independente para que a branch de portfólio não herde esse metadado. Veja [auditoria de segurança](SECURITY_AUDIT.md) e [procedimento de publicação](GITHUB_RELEASE_PLAN.md).
