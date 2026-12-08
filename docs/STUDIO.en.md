# Engrenagem Studio — local visual workspace

The Studio is a browser interface for the existing Python core. It does not install browser dependencies, call AI providers, read arbitrary files, run a shell, modify Git, or initialize/migrate the selected database on launch.

From the repository root on Linux:

```sh
area=$(mktemp -d "${TMPDIR:-/tmp}/genesis06.XXXXXX")
python3 -B -m scripts.demo_studio_06 "$area"
python3 -B -m engrenagem.studio --workspace "$area" --editar
```

Open the full URL printed by the server in a local browser. Treat its temporary fragment key as private. Use `--porta 0` for an available port and Ctrl+C to stop the server. With neither authorization flag, the server is read-only. `--editar` authorizes diagram saves and cancellation; `--autorizar-reconciliacao` separately authorizes database-wide recovery. The main workspace is refused before SQLite is opened. Do not expose the server through a proxy or tunnel. Demo records are synthetic.

The project switcher, tabs, collapsible sidebar, resizable rail, activity pane and command palette support an engineering workflow rather than chat. Ctrl+K/Cmd+K opens the palette. Settings offer Beginner (Amador) and Professional modes, with a separately enabled Learner (Aprendiz) layer. UI preferences are browser-local and do not grant permissions.

The wired views show project lifecycle status, requirements and review, architecture/flow graphs, virtual snapshot files, registered agents and their queue, memory, context index, technology catalog and saved experiments, quality evidence, modules and permission state. External AI providers remain blocked/disabled. Recovery can replay receipts and resolve eligible agent reservations; it does not launch jobs. Diagram saves require the exact current plan version and digest and make a new plan version that requires review again. JSON interoperates with the engineering graph schema; drafts survive internal navigation in memory, but should be exported before closing or reloading the page.

Theme roles and extension semantics are described in `STUDIO.md`; the implementation is in `engrenagem/studio_assets` and its local allowlisted Python adapter in `engrenagem/studio.py` and `studio_data.py`. Extension manifests are future declarative contracts; no unknown plugin, theme code or MCP is discovered or executed. The editor does not implement REA. This is not a multiuser service, production readiness claim or independent accessibility certification.

For test commands, captures, coverage and known gaps, see `reports/GENESIS-ETAPA-06.md`.
