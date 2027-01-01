# Design decisions

**Gateway, not SDK middleware.** Permissions live in a separate process that the agent cannot modify or skip. Agents only hold a gateway key, never upstream credentials.

**Default deny everywhere.** No role → no tools. Unknown tool and out-of-scope tool return the same message, so agents cannot probe for tool names. A deny glob in any role beats every allow.

**Filter `tools/list`, not just `tools/call`.** If the model never sees a tool, it cannot be talked into calling it, and its context stays smaller.

**Namespaced tool names.** Tools appear as `<server>.<tool>` (`crm.get_customer`), which avoids name collisions across servers and makes policies readable.

**Pin what the model reads.** The fingerprint covers name, description, input schema and annotations, because those are what the model and the gateway rely on. Canonical JSON (sorted keys) keeps fingerprints stable across key order.

**Scanner is a tripwire, pinning is the control.** Regex heuristics catch common poisoning patterns but can be bypassed. Any change at all quarantines the tool until a human re-pins it. Re-pinning does not clear scanner findings.

**Cautious risk defaults.** MCP annotations are hints from the server, so the gateway follows the spec's cautious defaults (not read-only and no destructiveHint=false → destructive) and lets you override risk per tool in policy.

**Approvals are bound and single use.** An approval ID is tied to agent + tool + SHA-256 of the canonical arguments and is consumed on use. Approving a ₹1,200 refund cannot be replayed for ₹4,999 or reused twice.

**Check order is deliberate.** Cheap and abuse-related checks first (rate limit, scope), then integrity (pinning, scan), then arguments, then approval. Argument rules run before approval so humans are never asked to approve a request that would be rejected anyway.

**Audit names, not values.** Records keep argument names and decisions. Customer IDs, amounts and free text stay out of logs by default, which keeps the audit trail safe to share.

**Small, dependency-light core.** Standard library plus PyYAML. The JSON Schema validator is a deliberate subset (type, required, properties, additionalProperties, enum, lengths, pattern, bounds, items) that covers typical tool schemas.

**Errors don't leak internals.** Upstream failures return a generic "Upstream tool failed" to the agent; details go to the audit log (truncated).
