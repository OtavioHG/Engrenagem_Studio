# Estudo de caso — Engrenagem Studio

## Problema

Quando planejamento, código, execução automatizada e revisão ficam em ferramentas distintas, a evidência que liga requisito a resultado se perde. Em uma máquina de desenvolvimento local, dependências de serviços externos também dificultam reproduzir um teste e retomar uma falha sem repetir trabalho já concluído.

## Proposta

O Engrenagem Studio reúne requisitos, contexto, evidências de teste, memória de projeto e revisão humana em SQLite. A CLI muda estado por comandos explícitos. O Studio apresenta o mesmo histórico e oferece mutações visuais limitadas. A demonstração de saldo de estoque permite seguir uma mudança desde o requisito até o snapshot verificado.

```mermaid
flowchart LR
    A[Requisito] --> B[Plano revisado]
    B --> C[Contexto e proposta]
    C --> D[Patch revisado]
    D --> E[Árvore virtual]
    E --> F[Testes no snapshot]
    F --> G[Atestação humana]
    G --> H[Memória e evolução]
```

## Decisões de engenharia

| Decisão | Motivação e limite |
|---|---|
| Monólito modular em Python e SQLite | Custo operacional baixo. Persistência e trilha de eventos podem compartilhar uma transação. O cenário é local e de operador único. |
| Fila com checkpoints | O worker fixo só recebe a tarefa após decisão registrada. A separação entre intenção, execução e recibo permite testar cancelamento, concorrência e recuperação. |
| Diário e reconciliação | Um encerramento abrupto pode ocorrer entre a saída do worker e o commit. O recibo vincula tentativa, estado e escopo. Sem evidência suficiente, o resultado exige triagem. |
| Árvore virtual e pinagem por hash | A revisão aprova exatamente o plano e o patch avaliados. A aplicação publica um snapshot separado, preservando a fonte cadastrada. |
| Adaptadores separados | Provedores, Codex e MCP têm verificações preliminares ou de contrato. A inferência externa permanece fora da fila. |
| Assets locais e HTTP loopback | A interface roda sem dependências de frontend embarcadas além dos arquivos do repositório. O navegador requer origem e chave de sessão para a API. |

A implementação usa Python, SQLite, FTS5, JavaScript, HTML e CSS. O teste de navegador utiliza Chromium e CDP. Bubblewrap restringe receitas sintéticas do laboratório TIE.

## Desenvolvimento assistido por IA

O histórico Genesis registra uso de IA para planejamento, revisão, implementação e preparação de testes. A consolidação usou Codex para auditar o código, corrigir problemas e executar validações reproduzíveis. A aplicação entregue opera com um worker determinístico. O exemplo mantém a atestação humana como uma etapa explícita da validação. Os resultados medidos, os limites do ambiente e as operações bloqueadas estão no [relatório de validação](VALIDATION_REPORT.md).

## Interface e resultados

![Workspace em Chromium com o projeto fictício Catálogo de peças](assets/screenshots/central-1440.png)

[Editor de diagramas](assets/screenshots/arquitetura-1440.png) · [Central a 390 px](assets/screenshots/central-390.png)

O E2E navegou pelas 12 áreas com Chromium, verificou gravação versionada, cancelamento, atalhos de teclado e a central em viewport de 390 px. Foram observados zero erros JavaScript e zero origens externas. As medições das fases 02, 03 e 07, incluindo carga, tempos, escopo e comandos, estão no [relatório de validação](VALIDATION_REPORT.md).

## Segurança, limites e evolução

A publicação de evidências usa fixtures, inspeção de conteúdo e exclusão de dados operacionais. O projeto tem validação local em Linux e Chromium, com limites para acessibilidade, edição móvel, suporte multiplataforma e desempenho em outros ambientes. O plano de evolução prioriza instalação e restauração em outro host, revisão de acessibilidade e controle verificável de custo, egress e ferramentas antes de habilitar inferência externa. Veja [auditoria de segurança](SECURITY_AUDIT.md) e [roadmap](ROADMAP.md).
