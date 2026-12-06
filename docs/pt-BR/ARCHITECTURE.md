# Arquitetura do Engrenagem Studio

[Voltar](../../README.pt-BR.md)

## Genesis Core
Fundação responsável pela persistência, configuração e organização operacional.

## Memory Engine
Memória de projetos, indexação e recuperação de conhecimento.

## Context Engine
Preparação e recuperação seletiva das informações relevantes para cada tarefa.

## Agent Intelligence
Registro de agentes, organização de tarefas, permissões, filas e execução controlada. A integração real com provedores externos permanece pendente.

## Durable Recovery
Diário persistente e reconciliação de execuções após falhas operacionais. Não oferece garantia geral de execução exatamente uma vez.

## Tool Intelligence Engine — Planejado
Descoberta, avaliação, experimentação e recomendação de tecnologias.

## Engineering and Quality — Planejado
Implementação, testes, revisão e validação de software.

## Design Studio — Planejado
Criação visual, prototipagem e sistemas de design.

## Fluxo conceitual

```mermaid
flowchart LR
 A[Ideia] --> B[Planejamento]
 B --> C[Pesquisa]
 C --> D[Implementação]
 D --> E[Testes]
 E --> F[Revisão humana]
 F --> G[Entrega]
 G --> H[Memória do projeto]
 H --> B
```
