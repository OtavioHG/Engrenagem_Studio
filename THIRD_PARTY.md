# Third-party components

The source archive contains Engrenagem Studio code, first-party documentation, the project's existing brand assets, and screenshots of the local Studio rendered with synthetic data. Apache-2.0 applies to the project-owned code. Names, logos and trademarks are addressed separately by section 6 of the [license](LICENSE).

The source tree has no vendored packages, fonts, runtime binaries, or npm and pip dependencies. The Studio uses native browser APIs, system fonts and local assets. The following tools are provided by the host or CI runner and retain their upstream licenses.

| Component | Use and license |
|---|---|
| CPython and its standard library | Runtime supplied by the host. [Python license](https://docs.python.org/3.14/license.html) |
| SQLite and FTS5 | SQLite supplied through Python's `sqlite3` module. [SQLite public-domain dedication](https://sqlite.org/copyright.html) |
| Node.js | Runs the JavaScript tests and Chromium harness. [Node.js license and bundled notices](https://github.com/nodejs/node/blob/main/LICENSE) |
| Chromium | Optional Studio browser and E2E tool, installed independently. [Chromium license](https://chromium.googlesource.com/chromium/src/+/main/LICENSE) |
| Bubblewrap | Optional sandbox executable used by the local TIE lab and offline test harnesses. [Bubblewrap license](https://github.com/containers/bubblewrap/blob/main/COPYING) |
| GitHub Actions | The workflow references pinned MIT-licensed actions. [checkout license](https://github.com/actions/checkout#license) · [setup-python license](https://github.com/actions/setup-python/blob/main/LICENSE) |
| Codex CLI | Optional offline preflight tool. The script checks a local binary's SHA-256. [Codex license](https://github.com/openai/codex/blob/main/LICENSE) |

The audit found no third-party material that requires a separate NOTICE in this source archive. Review redistribution terms again if a future installer bundles any of these tools.
