# Engrenagem Studio

![Engrenagem Studio banner](assets/banner.svg)

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)

[Português](README.pt-BR.md) · [Quickstart](#start-with-a-disposable-workspace) · [Architecture](docs/en/ARCHITECTURE.md) · [Validation](VALIDATION_REPORT.md)

Engrenagem Studio is a local-first workspace for tracing a software change from requirement to reviewed snapshot. Its CLI and browser UI share one SQLite database. The Studio exposes 12 areas for inspecting plans, diagrams, patches, project knowledge, agent activity and evidence.

- **Reproduce a change.** Review a versioned plan, apply an approved patch to a virtual tree and verify an exported snapshot.
- **Keep an audit trail.** SQLite transactions record mutations and events together. Recovery reconciles durable receipts with execution state.
- **Run locally.** Python's standard library and SQLite serve the application. The local agent worker performs approved, deterministic text processing.

![Architecture editor with synthetic data in local Chromium](assets/screenshots/arquitetura-1440.png)

## Start with a disposable workspace

From the source root, use Python 3.14 with `sqlite3`. See the [installation guide](docs/INSTALL.md) for host requirements and validation commands.

```sh
area=$(mktemp -d "${TMPDIR:-/tmp}/genesis07.XXXXXX")
python3 -B -m scripts.demo_unificada_07 "$area" preparar
python3 -B -m engrenagem.studio --workspace "$area" --porta 0
```

Use the printed URL locally. Do not share the temporary session key, or expose the server through a proxy or tunnel. The browser defaults to read-only, and does not open the main workspace database. Linux x86-64/ext4, Python 3.14 and Chromium were exercised. Other operating systems and browsers are not supported by the current evidence. Node and Bubblewrap are used for the offline browser harness; Bubblewrap is also needed for the fixed TIE benchmark recipe.

## Walk through the stock balance project

1. Inspect the plan before accepting it. `engenharia exportar-plano PROJECT json` is available through the CLI (`python3 -B -m engrenagem --workspace "$area"`). Copy the project ID and plan hash from `preparar`.
2. `python3 -B -m scripts.demo_unificada_07 "$area" propor PROJECT PLAN_HASH` accepts the exact plan, links local memory and context, queues a local task without approval, and prints a patch and diff for review.
3. After inspecting the diff, `python3 -B -m scripts.demo_unificada_07 "$area" verificar PROJECT PATCH PATCH_HASH` approves it, applies it to the virtual tree, exports a private copy, and runs two tests from the fixed demo recipe. It records the test report separately from the built-in syntax observation. No files in the registered project are overwritten.
4. A human must inspect the diff and test output. If satisfied, `python3 -B -m scripts.demo_unificada_07 "$area" evoluir PROJECT TREE_HASH 'my review note'` records the attestation, validation, evolution and plan export. A test fixture can exercise that gate but cannot substitute for a human decision.

## Architecture and validation

```mermaid
flowchart LR
  CLI[Python CLI] --> Core[Local engineering domains]
  Studio[Browser Studio] --> HTTP[Loopback HTTP]
  HTTP --> Core
  Core --> SQLite[(SQLite and event stream)]
  Core --> Worker[Approved local worker]
  Core --> Journal[Recovery receipts]
  Core --> Lab[Fixed TIE sandbox recipes]
```

The consolidated Linux baseline passed **184 Python tests**, **12 editor cases** and **12 Chromium areas**. Benchmarks for context indexing, the local queue and Studio operations use synthetic fixtures. See the [validation report](VALIDATION_REPORT.md) for the publication rerun and benchmark conditions. The [desktop central view](assets/screenshots/central-1440.png) and [390 px view](assets/screenshots/central-390.png) use synthetic data.

Codex, Claude Code and Hermes remain disabled for live inference. The verified connector coverage is offline or synthetic. MCP runtime integration and full mobile editing remain pending. The current REA path accepts declarative diagrams. Direct REA Studio integration is planned. See the [REA Studio integration plan](docs/REA-STUDIO.md) and [feature matrix](FEATURE_MATRIX.md).

## Repository guides

The [project logo](assets/logo.svg) and the banner above come from the original public documentation.

[Feature matrix](FEATURE_MATRIX.md) · [Validation](VALIDATION_REPORT.md) · [Case study (PT-BR)](PORTFOLIO_CASE_STUDY.md) · [Roadmap](ROADMAP.md) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

Project-owned code is licensed under [Apache-2.0](LICENSE). See [third-party tools and notices](THIRD_PARTY.md). Hosted CI is tracked on GitHub Actions for the portfolio branch.
