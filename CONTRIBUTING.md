# Contributing

Thanks for your interest in mcp-permission-gateway. Bug reports, policy examples, tests and documentation improvements are all welcome.

## Set up

```bash
git clone https://github.com/Saty19/mcp-permission-gateway.git
cd mcp-permission-gateway
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest -v
```

## Find something to work on

- Issues labelled [good first issue](https://github.com/Saty19/mcp-permission-gateway/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22) are small and self-contained.
- Open an issue before starting a larger change, so the design can be discussed first.

## Make a change

1. Fork the repo and create a branch: `git checkout -b my-change`.
2. Keep the layers separate: `domain` holds typed models and must not depend on transport or upstream code. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
3. Keep the default deny: a tool that no role allows stays hidden and blocked.
4. Never log argument values or raw API keys. The audit trail stores argument names only.
5. Add or update tests for every behaviour change, and run `pytest -v`, `mcp-gateway demo` and `mcp-gateway check`.
6. Update the docs and `CHANGELOG.md` when behaviour changes.
7. Open a pull request and fill in the template.

## Security issues

Please do not post exploit details in a public issue. See [docs/SECURITY.md](docs/SECURITY.md#reporting).

By contributing, you agree that your contributions are licensed under the [MIT License](LICENSE).
