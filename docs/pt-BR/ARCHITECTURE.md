# Arquitetura do Engrenagem Studio

[README](../../README.pt-BR.md) · [Arquitetura detalhada](../../ARCHITECTURE.md) · [ADRs](../adr/)

```mermaid
flowchart LR
    CLI[CLI Python] --> Core[Motores locais]
    UI[Studio no navegador] --> HTTP[HTTP loopback]
    HTTP --> Core
    Core --> Store[(SQLite)]
    Core --> Worker[Worker textual aprovado]
    Core --> Index[Índice de arquivos]
    Core --> Journal[Recibos de recuperação]
    Core --> Lab[Receitas fixas TIE]
    Journal --> Store
```

- **Genesis Core** carrega TOML e administra SQLite, projetos, metadados dos módulos e eventos. Eventos e mutações compartilham a transação.
- **Memória e contexto** versionam conhecimento, registram proveniência e indexam arquivos dentro de cotas. A busca usa FTS5 quando disponível e oferece modo textual.
- **Agentes** registram capacidades, encaminham tarefas após aprovação e supervisionam um worker determinístico. Os contratos de integração vivem fora do caminho de execução da fila.
- **Recuperação** reconcilia recibos com projeto, execução e tentativa. Desfechos ambíguos podem exigir triagem.
- **TIE** importa catálogos, avalia evidências, recomenda opções e executa receitas sintéticas fixas em laboratório.
- **Engenharia e qualidade** acompanham requisitos, revisão, contexto, patches virtuais e evidências vinculadas à árvore.
- **Studio** usa assets locais e oferece 12 áreas, com operações de escrita limitadas e autorização explícita.

Veja o [fluxo demonstrativo](../../README.pt-BR.md) e a [matriz funcional](../../FEATURE_MATRIX.md).
