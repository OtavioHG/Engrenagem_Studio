# Contributing

Use a Linux development workspace and follow [installation and validation](docs/INSTALL.md). Open an issue or pull request with the problem, behavior change, compatibility impact and tests. Add a regression test when the change addresses a specific failure.

- Work from a clean checkout and store experiments in a disposable workspace.
- Run the Python and JavaScript suites before review. Run the Chromium harness for Studio changes that affect behavior or layout.
- Schema changes need migration, concurrency and recovery checks. Include the rollback procedure if they affect deployed state.
- Document external integrations at their verified level. Include fixtures that run without credentials.
- Keep raw evidence and private state out of commits. Report security findings through the [security policy](SECURITY.md).

The project-owned code uses [Apache-2.0](LICENSE). Review the [third-party inventory](THIRD_PARTY.md) before adding packaged dependencies or assets.
