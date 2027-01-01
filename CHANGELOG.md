# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- `mcp-gateway check --json` prints a machine-readable report (`{ok, tools: [{name, status, findings}]}`) for CI, keeping the existing exit codes.

## [0.1.0] - 2027-01-01

### Added

- Per-agent tool scopes with roles, allow/deny globs and default deny; filtered `tools/list`.
- Tool-manifest pinning in `tools.lock.json` (SHA-256) with quarantine of changed tools.
- Tool-poisoning scan of tool descriptions and parameter docs.
- Strict argument checks: JSON Schema validation, unknown-argument rejection and argument rules.
- Single-use human approvals bound to the exact agent, tool and arguments.
- Per-agent rate limits (token bucket) and hashed API keys.
- JSONL audit trail that stores argument names, never values.
- HTTP front door (`POST /mcp`, `GET /healthz`) and stdio upstream client.
- CLI: `mcp-gateway demo`, `pin`, `check`, `serve`, `new-key`, `hash-key`.
- Architecture, product, design and security (STRIDE) docs.
- 76 tests.

### Repository presentation (2027-01-01)

- README with banner, badges, demo GIF, feature grid, comparison and roadmap; Simplified Chinese README.
- CONTRIBUTING, Code of Conduct, issue forms, pull request template, examples guide, Dockerfile and docker-compose.

[0.1.0]: https://github.com/Saty19/mcp-permission-gateway/releases/tag/v0.1.0
