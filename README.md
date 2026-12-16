![Engrenagem Studio](docs/assets/portfolio-banner.png)

# Engrenagem Studio

AI-assisted engineering workspace with persistent context and agent orchestration.

[Leia em português](README.pt-BR.md) · [Engineering guide](docs/PORTFOLIO_GUIDE.md)

## Problem and approach

Software projects lose decisions, context and execution history across sessions. Studio puts project context, agent sessions and local recovery in one workspace.

## Implemented capabilities

Local project and agent coordination, persistent context and recovery. The implementation lives in the portfolio release branch.

## Architecture

Python · SQLite · JavaScript

```mermaid
flowchart LR
    A["Web UI and CLI"]
    B["Python orchestration core"]
    C["SQLite memory"]
    D["Local agent execution"]
    A --> B
    B --> C
    B --> D
```

## Status and limitations

Local prototype. The documented historical baseline and the later audit run used different environments. CLI help ran in the audit, while the full suite encountered execution constraints. External inference remains pending.

## Local usage

Clone the [implementation branch](https://github.com/OtavioHG/Engrenagem_Studio/tree/release/engrenagem-studio-portfolio) in an isolated Python environment and run `python -m engrenagem --help`. The branch contains the regression suite and setup notes.

## Evidence

[Project status](PROJECT_STATUS.md) · [Architecture](https://github.com/OtavioHG/Engrenagem_Studio/blob/release/engrenagem-studio-portfolio/ARCHITECTURE.md) · [Versioned interface screenshot](https://github.com/OtavioHG/Engrenagem_Studio/blob/release/engrenagem-studio-portfolio/assets/screenshots/arquitetura-1440.png) · [Roadmap](ROADMAP.md)

## Roadmap

Reproduce the comprehensive suite in a compatible local environment and validate provider paths separately.

## License

Distribution rights remain subject to owner review. / Direitos de distribuição sujeitos à revisão de titularidade.
