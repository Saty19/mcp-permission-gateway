# Examples

| File | What it shows |
|---|---|
| [`gateway.yaml`](gateway.yaml) | Sample gateway config: two stdio upstreams (CRM and billing), three agents with hashed demo keys, roles, rate limits and an argument rule (`amount <= 5000`). |
| [`tools.lock.json`](tools.lock.json) | Pinned SHA-256 fingerprints of the upstream tools. |
| [`servers/crm_server.py`](servers/crm_server.py), [`servers/billing_server.py`](servers/billing_server.py) | Small sample MCP servers over stdio, built on [`servers/mini_mcp.py`](servers/mini_mcp.py). The billing server can simulate a changed tool description (a "rug pull") for the demo. |
| [`output/`](output/) | Real captured output of `mcp-gateway demo`, `mcp-gateway check`, `pytest -v` and a sample audit trail. |

All customers, invoices, amounts and demo keys here are sample data. The demo keys are not secrets.

## Try it

```bash
mcp-gateway demo                      # end-to-end demo with the sample servers
mcp-gateway check                     # compare live tools with tools.lock.json
mcp-gateway new-key                   # create an API key and its hash for a new agent
mcp-gateway serve --port 8765         # serve POST /mcp using examples/gateway.yaml
```

Captured `mcp-gateway check` output ([output/check.txt](output/check.txt)):

```text
pinned   billing.get_invoice
pinned   billing.refund_payment
pinned   crm.delete_customer
pinned   crm.get_customer
pinned   crm.update_customer_email
OK: all tools match the lockfile
```
