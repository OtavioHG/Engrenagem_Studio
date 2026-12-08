# Installation and validation

## Requirements

Use Linux x86-64, GNU libc and a local filesystem with Linux `renameat2(RENAME_NOREPLACE)`. Python 3.14 and its standard library provide the runtime, including `sqlite3`. FTS5 is optional in the app and required for the FTS5 benchmark arm. Node.js 22 or newer runs the JavaScript test harness. A local Chromium distribution and Bubblewrap are needed for offline browser E2E. Bubblewrap is also needed to execute the fixed TIE benchmark.

The Python CLI, Studio and JavaScript tests have zero third-party package dependencies. There is no pip or npm installation step. Run commands from the root of a clean checkout or an extracted source release. See the [validation report](../VALIDATION_REPORT.md) for tested versions and the [Studio guide](STUDIO.md) for the offline Chromium command.

## Quickstart

```sh
umask 077
area=$(mktemp -d "${TMPDIR:-/tmp}/engrenagem.XXXXXX")
python3 -B -m scripts.demo_unificada_07 "$area" preparar
python3 -B -m engrenagem.studio --workspace "$area" --porta 0
```

Open the terminal URL locally. It contains the short-lived session key. Keep it private. Press Ctrl+C to stop the server. An isolated workspace also works with the CLI directly.

```sh
python3 -B -m engrenagem --workspace "$area" diagnostico
python3 -B -m engrenagem --workspace "$area" projetos listar
python3 -B -m engrenagem --help
```

The Studio opens in read-only mode. Enable diagram editing and task cancellation with `--editar` on a private workspace. Reconciliation has a separate flag. See the [Studio guide](STUDIO.en.md) and the [operations guide](FASE-07-OPERACAO.md).

## Regression tests

```sh
python3 -B -W error::ResourceWarning -m unittest discover -s tests -v
node --test tests/studio_diagram.test.mjs
```

Use a temporary root whose path has no hidden or sensitive components for suites and benchmarks that index files. On hosts enforcing ownership checks, the workspace and directories containing configuration and SQLite must belong to the operator. The tests create their own temporary databases.

## Benchmarks

```sh
export TMPDIR=$(mktemp -d /tmp/engrenagem-bench.XXXXXX)
python3 -B -m benchmarks.phase02 --arquivos 240 --repeticoes 3
python3 -B -m benchmarks.phase03
python3 -B -m benchmarks.phase07
python3 -B -m scripts.validar_wal
```

Run sequentially. Phase 02 compares FTS5 and the textual fallback on the same synthetic corpus. Phase 03 compares CLI invocations for four tasks with widths 1 and 4. Phase 07 measures 40- and 800-file fixtures, CLI startup, core Studio operations and a fixed TIE recipe. Times only describe the measured machine and workload.
