![Engrenagem Studio](docs/assets/portfolio-banner.png)

# Engrenagem Studio

Ambiente de engenharia assistida por IA com contexto persistente e orquestração de agentes.

[Read in English](README.md) · [Engineering guide](docs/PORTFOLIO_GUIDE.md)

## Problema e abordagem

Projetos de software perdem decisões, contexto e registros de execução entre sessões. O Studio reúne contexto do projeto, sessões de agentes e recuperação local em um workspace.

## Recursos implementados

Coordenação local de projetos e agentes, contexto persistente e recuperação. A implementação está no branch de release do portfólio.

## Arquitetura

Python · SQLite · JavaScript

```mermaid
flowchart LR
    A["Interface web e CLI"]
    B["Núcleo de orquestração Python"]
    C["Memória SQLite"]
    D["Execução local de agentes"]
    A --> B
    B --> C
    B --> D
```

## Estado e limitações

Protótipo local. O baseline histórico documentado e a auditoria usaram ambientes diferentes. A ajuda da CLI executou na auditoria, enquanto a suíte completa encontrou restrições do ambiente. Inferência externa permanece pendente.

## Uso local

Clone o [branch de implementação](https://github.com/OtavioHG/Engrenagem_Studio/tree/release/engrenagem-studio-portfolio) em ambiente Python isolado e execute `python -m engrenagem --help`. O branch contém a suíte de regressão e instruções.

## Evidências

[Project status](PROJECT_STATUS.md) · [Architecture](https://github.com/OtavioHG/Engrenagem_Studio/blob/release/engrenagem-studio-portfolio/ARCHITECTURE.md) · [Versioned interface screenshot](https://github.com/OtavioHG/Engrenagem_Studio/blob/release/engrenagem-studio-portfolio/assets/screenshots/arquitetura-1440.png) · [Roadmap](ROADMAP.md)

## Roadmap

Reproduzir a suíte completa em ambiente local compatível e validar os fluxos de provedores separadamente.

## Licença

Distribution rights remain subject to owner review. / Direitos de distribuição sujeitos à revisão de titularidade.
