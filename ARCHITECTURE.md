# Arquitetura do Engrenagem Studio

## Fase 07 — conexões observadas

```mermaid
flowchart TD
  CLI[CLI Python] --> Core[Core: Settings, Projects, Modules, Storage, Events]
  Web[Navegador: 12 áreas e editor SVG] --> HTTP[HTTP loopback: sessão, lista de operações, permissões]
  HTTP --> Core
  CLI --> Eng[Engenharia: requisitos, plano, revisão e árvore virtual]
  HTTP --> Eng
  HTTP --> Agents[Agentes: fila supervisionada e worker textual]
  HTTP --> Know[Memória e Contexto: versões, índice e busca]
  HTTP --> TIE[TIE: catálogo, avaliação e laboratório fixo]
  HTTP --> Quality[Qualidade: observação, atestação, validação]
  Eng --> Know
  Eng --> Agents
  Quality --> Eng
  Quality --> TIE
  Eng --> Core
  Know --> Core
  Agents --> Core
  Quality --> Core
  TIE --> Core
  Core --> SQLite[(SQLite e eventos transacionais)]
  Agents --> Journal[Diários privados e distintos]
  Quality --> Journal
  TIE --> Journal
```

Contratos de integração no relatório da [Fase 07](reports/GENESIS-ETAPA-07.md). Os eventos são auditáveis por cursor; não há broker nem entrega distribuída. A CLI e o adaptador HTTP são superfícies diferentes: decisões do ciclo, migração e lançamento de jobs não são rotas da interface. Reconciliação reaplica recibos sem executar novamente jobs. Preferências do navegador não concedem permissões. Provedores, terminal e extensões executáveis estão fora do caminho de validação local.

## Fase 01 — Core Genesis

    CLI (`engrenagem.__main__`)
      ├── Configuração e diagnóstico
      ├── Projects / Modules ── publicação transacional de eventos
      └── EventStream ── leitura por cursor
             └── Storage ── SQLite local

- `config.py`: TOML local com padrão fixo, tamanho limitado e campos reconhecidos; validação antes de inicializar o banco.
- `storage.py`: ownership e DDL esperado, abertura prévia em somente leitura para bancos existentes, inicialização atômica sem substituir arquivos, espera limitada, transações e fechamento das conexões. Um banco por workspace, sem servidor externo.
- `projects.py`: cadastrar, listar e arquivar. O caminho é referência canônica a um diretório existente; o Core não faz indexação ou mutações nos arquivos referenciados.
- `modules.py`: catálogo local de metadados. Declarar capacidade não autoriza execução.
- `events.py`: eventos com sequência, tipo, entidade, hora UTC e dados mínimos. Consulta ascendente por `--apos`; consumidor mantém o último cursor processado. A alteração e seu evento são gravados juntos.
- A CLI chama classes internas; não há contrato HTTP, estabilidade de API pública ou processo em segundo plano.

## Fronteiras futuras

A primeira implementação de Memory e Context está descrita em `docs/architecture/memory-context.md`. Os itens abaixo incluem responsabilidades futuras, além da fatia da Fase 02.

1. Core: política de execução, recursos, lifecycle, plugin host e confiabilidade operacional.
2. Agents: adaptadores, filas, seleção e execução supervisionada.
3. Context: indexação seletiva com política de exclusão e recuperação limitada.
4. Memory: conhecimento operacional com estado, proveniência e exportação Markdown.
5. Engineering: workflows e gates de mudança.
6. Design: interface real e sistema visual.
7. Quality: validação defensiva, análise estática e observabilidade.
8. TIE: radar, catálogo, evidências, laboratório isolado, recomendação e monitoramento sem autoadoção.

Cada motor implementado deverá explicitar seus contratos e armazenamento; nenhuma pasta vazia implica implementação. Consulte `docs/adr/` e `docs/security/genesis.md`.
