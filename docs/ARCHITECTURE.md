# Architecture

## Context

```mermaid
flowchart LR
    subgraph Agents
        A1[Support agent]
        A2[Finance agent]
        A3[Ops agent]
    end
    subgraph Gateway[mcp-permission-gateway]
        T[HTTP transport<br/>POST /mcp]
        G[Gateway core<br/>decision pipeline]
        T --> G
    end
    subgraph Upstreams[MCP servers]
        U1[CRM server<br/>stdio]
        U2[Billing server<br/>stdio]
    end
    H[Human approver] -->|approve / reject| G
    A1 & A2 & A3 -->|JSON-RPC + Bearer key| T
    G -->|tools/call| U1 & U2
    G --> L[(audit.jsonl)]
    G --> K[(tools.lock.json)]
```

## Layers

| Layer | Module | Responsibility |
|---|---|---|
| Domain | `domain/models.py` | Identity, ToolDescriptor, Decision, Verdict, Risk, PinStatus. No I/O. |
| Identity | `identity/keys.py` | SHA-256 key hashes, constant-time comparison, bearer parsing. |
| Policy | `policy/engine.py`, `policy/schema.py` | Role scopes (allow/deny globs, default deny), risk classes from MCP annotations with overrides, argument rules, JSON Schema subset. |
| Pinning | `pinning/lockfile.py`, `pinning/scanner.py` | Fingerprint and lock tool manifests; detect NEW / CHANGED / REMOVED tools; scan descriptions for poisoning patterns. |
| Approvals | `approvals/store.py` | Single-use approvals bound to agent + tool + SHA-256 of arguments. |
| Rate limit | `ratelimit/bucket.py` | Token bucket per agent with an injectable clock. |
| Audit | `audit/log.py` | JSONL records: agent, method, tool, verdict, check, reason, argument names. |
| Upstream | `upstream/stdio.py`, `upstream/inprocess.py` | MCP client over stdio (initialize, paginated tools/list, tools/call, timeouts). |
| Gateway | `gateway/core.py` | JSON-RPC dispatch and the ordered checks. |
| Transport | `transport/http.py` | HTTP server, body-size limit, 401/400/413/202 mapping. |
| CLI | `cli.py`, `demo.py`, `config.py` | Wiring from `gateway.yaml`; demo, pin, check, serve, key helpers. |

Dependencies point inward: transport → gateway → policy/pinning/approvals/... → domain. The gateway core never touches HTTP, and the policy engine never touches I/O, so each layer is unit-tested on its own.

## Decision pipeline (tools/call)

```mermaid
sequenceDiagram
    participant A as Agent
    participant T as HTTP transport
    participant G as Gateway core
    participant H as Human
    participant U as Upstream MCP server
    A->>T: POST /mcp tools/call (Bearer key)
    T->>G: handle(bearer, request)
    G->>G: authenticate (else HTTP 401)
    G->>G: rate limit → scope → pin status → poisoning scan
    G->>G: JSON Schema (strict) → argument rules
    alt destructive tool, no valid approval
        G-->>A: -32004 Human approval required (approvalId)
        H->>G: approve(approvalId)
        A->>T: retry with _meta.approvalId
    end
    G->>U: tools/call (original tool name)
    U-->>G: result
    G-->>A: result
    G->>G: audit record (every decision)
```

The first failing check decides, and blocked calls never reach the upstream server (tests assert the upstream call list stays empty).

| Check | Verdict on failure | JSON-RPC code |
|---|---|---|
| auth | HTTP 401 | -32001 |
| rate-limit | deny | -32029 |
| scope | deny | -32003 |
| pinning / tool-scan | deny | -32003 |
| schema / arguments | deny | -32003 |
| approval | hold | -32004 |
| upstream failure | error (generic message) | -32010 |

## Tool pinning lifecycle

```mermaid
stateDiagram-v2
    [*] --> NEW: tool appears upstream
    NEW --> PINNED: human reviews, mcp-gateway pin
    PINNED --> CHANGED: description / schema / annotations change
    CHANGED --> PINNED: human re-reviews, re-pin
    PINNED --> REMOVED: tool disappears
    note right of CHANGED: quarantined, hidden from tools/list, calls denied
```
