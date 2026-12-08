# Engrenagem Studio architecture

[Project README](../../README.md) · [Detailed design (PT-BR)](../../ARCHITECTURE.md)

```mermaid
flowchart LR
    CLI[Python CLI] --> Core[Local domains]
    UI[Browser Studio] --> HTTP[Loopback HTTP]
    HTTP --> Core
    Core --> Store[(SQLite)]
    Core --> Agent[Approved text worker]
    Core --> Index[Bounded file index]
    Core --> Journal[Recovery receipts]
    Core --> Lab[Fixed TIE recipes]
    Journal --> Store
```

- **Genesis Core** owns TOML settings, SQLite schema and transactions, projects, the event stream and component metadata. Mutations and their events commit together.
- **Memory and Context** version knowledge, preserve provenance and index selected project files with bounds. FTS5 and a textual fallback run against local data.
- **Agent Intelligence** registers capabilities, routes approved tasks and supervises a deterministic local worker. Provider plans, the Codex offline preflight and synthetic HTTP contracts are separate from live execution.
- **Durable Recovery** stores receipts and reconciles them against project, attempt and execution state. Ambiguous outcomes may require manual triage.
- **Tool Intelligence Engine** consumes exported catalogs, assesses evidence, recommends candidates and runs only fixed synthetic benchmark recipes in its lab.
- **Engineering and Quality** track requirements, plan review, context, virtual patches, snapshot export, verification and human attestation.
- **Studio** uses local HTML, CSS and JavaScript. Twelve views read the same state and a small operation allowlist controls writes.

The source-to-review example is documented in the [CLI and Studio walkthrough](../../README.md). See [current capabilities](../../FEATURE_MATRIX.md).
