<div align="center">
  <img src="assets/banner.svg" alt="mcp-permission-gateway: a zero-trust permission gateway between AI agents and MCP tools" width="100%">

  <p><strong>English</strong> · <a href="README_zh-CN.md">简体中文</a></p>

  <p>
    <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License: MIT"></a>
    <img src="https://img.shields.io/badge/python-3.10%2B-blue.svg" alt="Python 3.10+">
    <img src="https://img.shields.io/badge/tests-76%20passed-brightgreen.svg" alt="76 tests passed">
    <a href="https://github.com/Saty19/mcp-permission-gateway/releases"><img src="https://img.shields.io/github/v/release/Saty19/mcp-permission-gateway?display_name=tag" alt="Latest release"></a>
    <a href="https://github.com/Saty19/mcp-permission-gateway/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22"><img src="https://img.shields.io/badge/contributions-welcome-orange.svg" alt="Contributions welcome"></a>
  </p>

  <p>
    <a href="#quickstart"><strong>Quickstart</strong></a> ·
    <a href="docs/ARCHITECTURE.md">Architecture</a> ·
    <a href="docs/SECURITY.md">Security</a> ·
    <a href="#roadmap">Roadmap</a> ·
    <a href="CONTRIBUTING.md">Contributing</a>
  </p>
</div>

**A zero-trust permission gateway for MCP tools.** Put it between your AI agents and your MCP servers so each agent only sees and calls the tools it should, with the arguments it should, and a human approves anything destructive.

MCP makes it easy to plug an agent into CRM, billing, tickets and databases. The risk is that one authenticated connection often means *every* tool, *any* argument, and whatever tool description the server sends today.

<p align="center">
  <img src="assets/demo.gif" alt="Terminal replay of mcp-gateway demo: missing key rejected, filtered tool list, scope and schema denials, single-use approval, argument limit, rate limit, and a rug-pulled tool quarantined" width="900">
</p>
<p align="center"><sub>Real output of <code>mcp-gateway demo</code>, replayed as a terminal animation. Customers, invoices and amounts are sample data.</sub></p>

## Features

| | |
|---|---|
| 🔐 **Per-agent tool scopes** | Roles with allow/deny globs, default deny. `tools/list` is filtered, so agents never even see tools outside their role |
| 📌 **Tool-manifest pinning** | `tools.lock.json` stores a SHA-256 fingerprint of every tool's name, description, schema and annotations. A changed tool (a "rug pull") is quarantined until a human re-reviews it |
| 🧪 **Tool-poisoning scan** | Flags hidden `<IMPORTANT>` blocks, "don't tell the user", `~/.ssh`, exfiltration URLs and invisible Unicode in descriptions and parameter docs |
| ✅ **Strict argument checks** | JSON Schema validation (unknown arguments rejected) plus business rules such as `amount <= 5000` |
| ✋ **Human approval** | Destructive tools need single-use approvals bound to the exact agent, tool and arguments |
| ⏱️ **Rate limits** | Per-agent token bucket |
| 🔑 **Hashed API keys** | Only SHA-256 hashes are stored in the config |
| 📝 **Audit trail** | JSONL records that store argument names, never values |

Pure Python 3.10+, one dependency (PyYAML). Works with any MCP server that speaks stdio.

## Architecture

```mermaid
flowchart LR
    A1[Support agent] -->|Bearer key| GW
    A2[Finance agent] -->|Bearer key| GW
    subgraph GW[mcp-permission-gateway]
        direction TB
        AU[1. Authenticate<br/>hashed API keys] --> RL[2. Rate limit]
        RL --> SC[3. Tool scope<br/>roles, default deny]
        SC --> PN[4. Pin + poisoning scan<br/>tools.lock.json]
        PN --> AR[5. Schema + argument rules]
        AR --> AP{6. Destructive?}
        AP -- yes --> HU[Human approval<br/>single use]
    end
    AP -- no --> UP
    HU -- approved --> UP
    UP[Upstream MCP servers<br/>CRM, billing ... over stdio]
    GW -.-> LOG[(JSONL audit<br/>names, not values)]
```

More detail: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · [docs/PRODUCT.md](docs/PRODUCT.md) · [docs/DESIGN.md](docs/DESIGN.md) · [docs/SECURITY.md](docs/SECURITY.md) (threat model)

```text
mcp-permission-gateway/
├── src/mcp_gateway/
│   ├── domain/       typed models: Identity, ToolDescriptor, Decision, Risk, PinStatus
│   ├── identity/     hashed API keys, bearer parsing
│   ├── policy/       role scopes, risk classes, argument rules, JSON Schema subset
│   ├── pinning/      tools.lock.json fingerprints + tool-poisoning scanner
│   ├── approvals/    single-use human approvals bound to exact arguments
│   ├── ratelimit/    per-agent token bucket
│   ├── audit/        JSONL audit trail
│   ├── upstream/     stdio MCP client + in-process upstream
│   ├── gateway/      the ordered decision pipeline (JSON-RPC)
│   ├── transport/    HTTP front door: POST /mcp, GET /healthz
│   └── cli.py        demo | pin | check | serve | new-key | hash-key
├── examples/         gateway.yaml, tools.lock.json, sample CRM + billing MCP servers, real output
├── docs/             ARCHITECTURE, PRODUCT, DESIGN, SECURITY
├── assets/           banner and demo GIF
├── tools/            script that renders the demo GIF from captured output
├── tests/            76 tests: unit, gateway, CLI and real stdio + HTTP end to end
└── ci/               GitHub Actions workflow
```

## Quickstart

```bash
git clone https://github.com/Saty19/mcp-permission-gateway.git
cd mcp-permission-gateway
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

mcp-gateway demo     # real stdio MCP servers behind the gateway, called over HTTP
mcp-gateway check    # compare live tool manifests with tools.lock.json (exit 1 on drift)
pytest -v            # 76 tests
```

With Docker Compose (optional):

```bash
docker compose run --rm demo                              # runs: mcp-gateway demo
docker compose up gateway                                 # serves POST /mcp on http://127.0.0.1:8765
docker compose run --rm demo pytest -v                    # runs the test suite
```

### Demo output

<details>
<summary><strong>Show the captured output of <code>mcp-gateway demo</code></strong></summary>

Captured from `mcp-gateway demo` ([examples/output/demo.txt](examples/output/demo.txt)). Customers, invoices and amounts are sample data.

```text
mcp-permission-gateway demo (sample data, local stdio MCP servers)
==================================================================
[1] discover + pin upstream tools             5 tools pinned (billing: 2, crm: 3)
[2] gateway listening                         POST /mcp on 127.0.0.1 (ephemeral port)
[3] request with no API key                   401 Unauthorized
[4] support-agent tools/list                  sees 2 of 5 tools: billing.get_invoice, crm.get_customer
[5] support-agent crm.get_customer            ALLOW  {"customer_id": "C-1001", "name": "Asha Rao", "plan": "Business"}
[6] support-agent billing.refund_payment      DENY   [scope] tool not permitted for this agent (default deny)
[7] support-agent crm.get_customer +extra arg DENY   [schema] arguments: unexpected property 'debug'
[8] finance-agent refund INR 1200             HOLD   [approval] destructive tool needs human approval -> apr-0001
    human approves apr-0001                   approved (single use, bound to these arguments)
    finance-agent retry with apr-0001         ALLOW  {"refund_id": "R-5001", "invoice_id": "INV-2041", "amount": 1200, "currency": "INR", "status": "processed"}
    finance-agent reuses apr-0001             HOLD   [approval] destructive tool needs human approval -> apr-0002
[9] finance-agent refund INR 75000            DENY   [arguments] amount=75000 exceeds max 5000
[10] ops-agent burst of 4 (limit 3/min)       3 ALLOW, 1 DENY   [rate-limit] rate limit of 3 calls/minute exceeded
[11] billing server update changes get_invoice (rug pull)
    pin check                                 billing.get_invoice CHANGED
    poisoning scan                            conceal-from-user, hidden-instruction-tag, sensitive-file
    support-agent tools/list                  sees 1 of 5 tools: crm.get_customer
    support-agent billing.get_invoice         DENY   [pinning] tool manifest changed since it was pinned; review and re-pin
------------------------------------------------------------------
tool calls: 5 allowed, 5 denied, 2 held for approval
audit records: 15 (argument names only, no values)
```

Tests: `pytest -v` → **76 passed** ([examples/output/pytest.txt](examples/output/pytest.txt)).

</details>

## Configure it for your own MCP servers

```yaml
upstreams:
  - name: crm                      # tools appear to agents as crm.<tool>
    command: ["{python}", "servers/crm_server.py"]   # any stdio MCP server command
lockfile: tools.lock.json
identities:
  - agent_id: support-agent
    key_hash: sha256:...           # from: mcp-gateway new-key
    roles: [support]
    rate_per_minute: 30
policy:
  approval_required_for: [destructive]   # read | write | destructive
  reject_unknown_arguments: true
  roles:
    support:
      allow: ["crm.get_*"]
      deny:  ["*.delete_*"]
  argument_rules:
    billing.refund_payment:
      amount: {max: 5000}
```

Workflow:

1. `mcp-gateway new-key` for each agent; store only the hash in the config.
2. Review the upstream tools, then `mcp-gateway pin` and commit `tools.lock.json`.
3. `mcp-gateway serve --port 8765` and point your agent's MCP client at `http://127.0.0.1:8765/mcp` with `Authorization: Bearer <key>`.
4. Run `mcp-gateway check` in CI or on a schedule so tool drift fails loudly.

Agents retry a held call by sending the approval ID in `params._meta.approvalId`.

## Comparison

A factual look at where each control lives. "Direct connection" means the agent's MCP client connects to the MCP server with one credential and no gateway in between.

| Control | Direct connection | mcp-permission-gateway |
|---|---|---|
| Which tools an agent can see | Every tool the server exposes | Only tools allowed for the agent's roles (`tools/list` is filtered) |
| Tool description changes after review | Used as sent by the server | Detected by manifest pinning; the tool is quarantined until re-reviewed |
| Hidden instructions in tool descriptions | Passed to the model | Flagged by the poisoning scan |
| Argument limits such as a maximum refund | Left to the server or the model | Schema validation plus argument rules in the gateway |
| Destructive actions | Run when called | Held for a single-use human approval bound to the exact arguments |
| Per-agent call volume | No gateway-level limit | Per-agent token bucket |
| Record of calls | Depends on each server | One JSONL audit trail with argument names, not values |

## Scope and limits

This is a reference implementation for learning and for small internal deployments. It speaks a JSON-response subset of MCP Streamable HTTP (`initialize`, `ping`, `tools/list`, `tools/call`), keeps approvals and rate limits in memory, and uses static API keys. For production, put it behind TLS, move approvals and limits to shared storage, and swap API keys for OAuth 2.1 / your identity provider. See [docs/SECURITY.md](docs/SECURITY.md).

## Roadmap

From [docs/PRODUCT.md](docs/PRODUCT.md#roadmap):

- [x] Hashed API keys, per-agent scopes, manifest pinning, poisoning scan, argument rules, single-use approvals, rate limits and audit
- [ ] OAuth 2.1 / OIDC identities; per-user delegation on top of per-agent roles
- [ ] Shared storage (Postgres/Redis) for approvals and rate limits; approval webhooks to Slack/Teams
- [ ] Streamable HTTP upstreams and SSE responses
- [ ] Output filtering (PII redaction and response size caps) on tool results

Ideas and pull requests are welcome. Look for issues labelled [good first issue](https://github.com/Saty19/mcp-permission-gateway/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22).

## CI

The GitHub Actions workflow is at [ci/github-actions-ci.yml](ci/github-actions-ci.yml). Copy it to `.github/workflows/ci.yml` to enable it (it runs the tests on Python 3.10 and 3.12, the demo, and `mcp-gateway check`).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md), the [Code of Conduct](CODE_OF_CONDUCT.md) and the [Changelog](CHANGELOG.md).

## Star History

<a href="https://star-history.com/#Saty19/mcp-permission-gateway&Date">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=Saty19/mcp-permission-gateway&type=Date&theme=dark">
    <img alt="Star history chart for Saty19/mcp-permission-gateway" src="https://api.star-history.com/svg?repos=Saty19/mcp-permission-gateway&type=Date" width="600">
  </picture>
</a>

## Connect

If you are connecting AI agents to business systems over MCP and want to plan the permission boundary properly, connect with me on LinkedIn: [Satyadarsan Senapati](https://www.linkedin.com/in/satyadarsan-senapati-a103701b3). Let's build reliable AI software together.

## License

[MIT](LICENSE) © 2027 Satyadarsan Senapati
