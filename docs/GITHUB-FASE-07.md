# Preparação documental — Fase 07

Destino proposto: repositório `OtavioHG/Engrenagem_Studio` no GitHub. Na consulta pública de 8 de dezembro de 2026, a documentação ainda descrevia TIE, Engenharia e Design como planejados e reportava 133 testes. O remoto organiza os idiomas em `README.md` (EN) e `README.pt-BR.md`; a árvore de trabalho local é diferente. Não foi feito clone, login, commit, push, PR ou release.

## Seleção para revisão humana antes de publicar

| Atualizar no destino | Fonte local e cuidado |
|---|---|
| `README.md` / `README.pt-BR.md` | `README.en.md` / `README.md`. Preservar ordem de idiomas e navegação do remoto. Os comandos descrevem uso a partir da árvore privada atual; não anunciar instalação pelo remoto público de documentação. |
| Arquitetura e roadmap | Diagrama de `ARCHITECTURE.md`, `ROADMAP.md`, estado de `PROJECT_STATE.md`; adaptar às convenções de nomes do remoto. Não expor caminhos de máquinas, inventário de usuários ou o banco principal. |
| Evidências visuais | Três PNGs em `evidence/studio-07/`, todos sobre a fixture sintética. Verificar novamente conteúdo e metadados e ajustar referências após copiar. |
| Guia e resultados | Publicar somente resumo revisado dos escopos, contagens, compatibilidade observada, limitações e roteiro de operação em `docs/FASE-07-OPERACAO.md`; não copiar logs brutos, logs que contenham argumentos ou hash do banco privado. |

Atualizar links relativos, revisar o conjunto final com lista positiva de arquivos e conferir que a revisão humana e o status de fase não foram inflados. Não incluir `engrenagem/`, `scripts/`, `tests/`, `data/`, arquivos de configuração privados, bancos, recibos ou perfis. Nada aqui autoriza publicar.
