# Security Policy

This repository is preparing its first public source release. Report security issues privately through a GitHub private vulnerability report if the repository has enabled that feature. If it is unavailable, use a private channel already established with the maintainer. Keep credentials, logs and vulnerability details out of public issues.

Include the affected commit and platform, the behavior observed and its impact. Use synthetic data in attachments.

## Security model

- Studio serves IPv4 loopback, checks the request host and API origin, and requires an ephemeral session key.
- SQLite state is local. Use a private directory under your account and keep backups separate.
- The agent queue executes a fixed local text worker and requires approval. External inference and executable extensions remain disabled in the queue.
- TIE sandbox runs are limited to fixed, approved local recipes on Linux with Bubblewrap.
- An external integration requires separate verification of identity, tools, transport, budgets and recovery.

See [security audit](SECURITY_AUDIT.md) and the [evidence publication policy](docs/security/publication.md).
