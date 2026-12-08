# Engrenagem Studio

![Banner Engrenagem Studio](assets/banner.svg)

[English](README.md) · [Instalação](docs/INSTALL.md) · [Arquitetura](docs/pt-BR/ARCHITECTURE.md) · [Estado](PROJECT_STATUS.md)

O Engrenagem Studio é um workspace de engenharia de software local. A CLI Python administra projetos, memória, contexto, fila de agentes, qualidade e catálogo de tecnologia. A interface Studio apresenta os mesmos registros em 12 áreas. O desenvolvimento do projeto foi assistido por IA. O worker disponível na fila faz processamento textual determinístico, sob aprovação.

![Editor de arquitetura com dados fictícios no Chromium](assets/screenshots/arquitetura-1440.png)

## Comece com um workspace descartável

Use Linux, Python 3.14 e SQLite. Na raiz do código, execute:

```sh
umask 077
area=$(mktemp -d "${TMPDIR:-/tmp}/engrenagem.XXXXXX")
python3 -B -m scripts.demo_unificada_07 "$area" preparar
python3 -B -m engrenagem.studio --workspace "$area" --porta 0
```

Abra no navegador a URL exibida no terminal e mantenha a chave de sessão privada. Use Ctrl+C para encerrar. O modo padrão é leitura. Consulte o [guia do Studio](docs/STUDIO.md) para editar diagramas, cancelar tarefas ou reconciliar execuções em ambiente privado.

## Demonstração do saldo de estoque

1. `preparar` cria o exemplo e imprime o ID do projeto e o hash do plano. Inspecione o plano com `python3 -B -m engrenagem --workspace "$area" engenharia exportar-plano PROJETO json`.
2. `python3 -B -m scripts.demo_unificada_07 "$area" propor PROJETO HASH_PLANO` aceita o plano, vincula memória e contexto, enfileira uma tarefa local pendente e propõe um patch.
3. Após revisar o diff, rode `python3 -B -m scripts.demo_unificada_07 "$area" verificar PROJETO PATCH HASH_PATCH`. A árvore virtual é atualizada e os dois testes da receita são executados em uma cópia privada.
4. Confira o código e os testes. Use `python3 -B -m scripts.demo_unificada_07 "$area" evoluir PROJETO HASH_ARVORE 'motivo da revisão'` para registrar a atestação humana, validação e evolução.

As etapas da demonstração trabalham em snapshots e preservam os arquivos registrados. Veja [operações da fase 07](docs/FASE-07-OPERACAO.md) para migrações, recuperação e rollback.

## Escopo e evidências

A fila oferece contagem e normalização de texto por processo fixo. Os contratos de Codex, Claude Code, Hermes e HTTP têm validação offline ou sintética. Inferência externa, extensões executáveis, MCP ao vivo e edição móvel completa seguem pendentes. Consulte [matriz funcional](FEATURE_MATRIX.md), [validação](VALIDATION_REPORT.md) e [estudo de caso](PORTFOLIO_CASE_STUDY.md).

Veja também [Roadmap](ROADMAP.md), [Changelog](CHANGELOG.md), [Contribuição](CONTRIBUTING.md) e [Segurança](SECURITY.md). O código próprio usa a [licença Apache-2.0](LICENSE). Veja [componentes de terceiros](THIRD_PARTY.md) e o [plano de integração com REA Studio](docs/REA-STUDIO.md).
