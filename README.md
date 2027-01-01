# mcp-permission-gateway

**A zero-trust permission gateway for MCP tools.** Put it between your AI agents and your MCP servers so each agent only sees and calls the tools it should, with the arguments it should, and a human approves anything destructive.

MCP makes it easy to plug an agent into CRM, billing, tickets and databases. The risk is that one authenticated connection often means *every* tool, *any* argument, and whatever tool description the server sends today. This gateway adds the missing permission boundary:

- **Per-agent tool scopes** (roles with allow/deny globs, default deny). `tools/list` is filtered, so agents never even see tools outside their role.
- **Tool-manifest pinning** (`tools.lock.json`): SHA-256 fingerprint of every tool's name, description, schema and annotations. If an upstream server quietly changes a tool (a "rug pull"), the tool is quarantined until a human re-reviews it.
- **Tool-poisoning scan** of descriptions and parameter docs (hidden `<IMPORTANT>` blocks, "don't tell the user", `~/.ssh`, exfil URLs, invisible Unicode).
- **Strict argument checks**: JSON Schema validation (unknown arguments rejected) plus business rules such as `amount <= 5000`.
- **Human approval for destructive tools**: single-use approvals bound to the exact agent, tool and arguments.
- **Per-agent rate limits** (token bucket), **hashed API keys**, and a **JSONL audit trail** that stores argument names, never values.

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

### Real demo output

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

## Scope and limits

This is a reference implementation for learning and for small internal deployments. It speaks a JSON-response subset of MCP Streamable HTTP (`initialize`, `ping`, `tools/list`, `tools/call`), keeps approvals and rate limits in memory, and uses static API keys. For production, put it behind TLS, move approvals and limits to shared storage, and swap API keys for OAuth 2.1 / your identity provider. See [docs/SECURITY.md](docs/SECURITY.md).

## CI

The GitHub Actions workflow is at [ci/github-actions-ci.yml](ci/github-actions-ci.yml). Copy it to `.github/workflows/ci.yml` to enable it (it runs the tests on Python 3.10 and 3.12, the demo, and `mcp-gateway check`).

## License

MIT © 2027 Satyadarsan Senapati
