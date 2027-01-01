<div align="center">
  <img src="assets/banner.svg" alt="mcp-permission-gateway：位于 AI 智能体与 MCP 工具之间的零信任权限网关" width="100%">

  <p><a href="README.md">English</a> · <strong>简体中文</strong></p>

  <p>
    <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="许可证：MIT"></a>
    <img src="https://img.shields.io/badge/python-3.10%2B-blue.svg" alt="Python 3.10+">
    <img src="https://img.shields.io/badge/tests-76%20passed-brightgreen.svg" alt="76 个测试通过">
    <a href="https://github.com/Saty19/mcp-permission-gateway/releases"><img src="https://img.shields.io/github/v/release/Saty19/mcp-permission-gateway?display_name=tag" alt="最新版本"></a>
    <a href="https://github.com/Saty19/mcp-permission-gateway/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22"><img src="https://img.shields.io/badge/contributions-welcome-orange.svg" alt="欢迎贡献"></a>
  </p>

  <p>
    <a href="#快速开始"><strong>快速开始</strong></a> ·
    <a href="docs/ARCHITECTURE.md">架构</a> ·
    <a href="docs/SECURITY.md">安全</a> ·
    <a href="#路线图">路线图</a> ·
    <a href="CONTRIBUTING.md">参与贡献</a>
  </p>
</div>

**面向 MCP 工具的零信任权限网关。** 把它放在 AI 智能体与 MCP 服务器之间，让每个智能体只能看到并调用它应该使用的工具、只能传入它应该传入的参数，并且任何破坏性操作都需要人工审批。

MCP 让智能体可以轻松接入 CRM、计费、工单和数据库。风险在于：一个通过认证的连接往往意味着*所有*工具、*任意*参数，以及服务器当下发送的任何工具描述。

<p align="center">
  <img src="assets/demo.gif" alt="mcp-gateway demo 的终端回放：拒绝缺少密钥的请求、过滤后的工具列表、权限范围与 schema 拒绝、一次性审批、参数上限、速率限制，以及被隔离的遭篡改工具" width="900">
</p>
<p align="center"><sub><code>mcp-gateway demo</code> 的真实输出，以终端动画形式回放。客户、发票和金额均为示例数据。</sub></p>

## 功能特性

| | |
|---|---|
| 🔐 **按智能体划分的工具权限范围** | 角色使用允许/拒绝通配规则，默认拒绝。`tools/list` 会被过滤，因此智能体根本看不到其角色之外的工具 |
| 📌 **工具清单锁定** | `tools.lock.json` 保存每个工具的名称、描述、schema 和注解的 SHA-256 指纹。工具一旦被更改（“rug pull”），就会被隔离，直到人工重新审核 |
| 🧪 **工具投毒扫描** | 标记描述和参数说明中隐藏的 `<IMPORTANT>` 块、“不要告诉用户”、`~/.ssh`、数据外传 URL 和不可见 Unicode 字符 |
| ✅ **严格的参数检查** | JSON Schema 校验（拒绝未知参数），外加 `amount <= 5000` 之类的业务规则 |
| ✋ **人工审批** | 破坏性工具需要一次性审批，且审批与具体的智能体、工具和参数绑定 |
| ⏱️ **速率限制** | 按智能体的令牌桶 |
| 🔑 **哈希存储的 API 密钥** | 配置中只保存 SHA-256 哈希 |
| 📝 **审计日志** | JSONL 记录只保存参数名，从不保存参数值 |

纯 Python 3.10+，只有一个依赖（PyYAML）。适用于任何使用 stdio 的 MCP 服务器。

## 架构

```mermaid
flowchart LR
    A1[客服智能体] -->|Bearer 密钥| GW
    A2[财务智能体] -->|Bearer 密钥| GW
    subgraph GW[mcp-permission-gateway]
        direction TB
        AU[1. 身份认证<br/>哈希 API 密钥] --> RL[2. 速率限制]
        RL --> SC[3. 工具权限范围<br/>角色，默认拒绝]
        SC --> PN[4. 清单锁定 + 投毒扫描<br/>tools.lock.json]
        PN --> AR[5. Schema + 参数规则]
        AR --> AP{6. 是否为破坏性操作？}
        AP -- 是 --> HU[人工审批<br/>一次性]
    end
    AP -- 否 --> UP
    HU -- 批准 --> UP
    UP[上游 MCP 服务器<br/>CRM、计费……通过 stdio]
    GW -.-> LOG[(JSONL 审计<br/>只记参数名，不记参数值)]
```

更多细节：[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · [docs/PRODUCT.md](docs/PRODUCT.md) · [docs/DESIGN.md](docs/DESIGN.md) · [docs/SECURITY.md](docs/SECURITY.md)（威胁模型）

```text
mcp-permission-gateway/
├── src/mcp_gateway/
│   ├── domain/       类型化模型：Identity、ToolDescriptor、Decision、Risk、PinStatus
│   ├── identity/     哈希 API 密钥、Bearer 解析
│   ├── policy/       角色权限范围、风险等级、参数规则、JSON Schema 子集
│   ├── pinning/      tools.lock.json 指纹 + 工具投毒扫描器
│   ├── approvals/    与具体参数绑定的一次性人工审批
│   ├── ratelimit/    按智能体的令牌桶
│   ├── audit/        JSONL 审计日志
│   ├── upstream/     stdio MCP 客户端 + 进程内上游
│   ├── gateway/      有序的决策流水线（JSON-RPC）
│   ├── transport/    HTTP 入口：POST /mcp、GET /healthz
│   └── cli.py        demo | pin | check | serve | new-key | hash-key
├── examples/         gateway.yaml、tools.lock.json、示例 CRM + 计费 MCP 服务器、真实输出
├── docs/             ARCHITECTURE、PRODUCT、DESIGN、SECURITY
├── assets/           横幅与演示 GIF
├── tools/            根据采集的输出渲染演示 GIF 的脚本
├── tests/            76 个测试：单元、网关、命令行，以及真实 stdio + HTTP 端到端测试
└── ci/               GitHub Actions 工作流
```

## 快速开始

```bash
git clone https://github.com/Saty19/mcp-permission-gateway.git
cd mcp-permission-gateway
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

mcp-gateway demo     # 网关后面是真实的 stdio MCP 服务器，通过 HTTP 调用
mcp-gateway check    # 将当前工具清单与 tools.lock.json 比较（发现漂移时退出码为 1）
pytest -v            # 76 个测试
```

使用 Docker Compose（可选）：

```bash
docker compose run --rm demo                              # 运行：mcp-gateway demo
docker compose up gateway                                 # 在 http://127.0.0.1:8765 提供 POST /mcp
docker compose run --rm demo pytest -v                    # 运行测试套件
```

### 演示输出

<details>
<summary><strong>查看 <code>mcp-gateway demo</code> 的采集输出</strong></summary>

采集自 `mcp-gateway demo`（[examples/output/demo.txt](examples/output/demo.txt)）。客户、发票和金额均为示例数据。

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

测试：`pytest -v` → **76 passed**（[examples/output/pytest.txt](examples/output/pytest.txt)）。

</details>

## 为你自己的 MCP 服务器进行配置

```yaml
upstreams:
  - name: crm                      # 工具以 crm.<tool> 的形式呈现给智能体
    command: ["{python}", "servers/crm_server.py"]   # 任意 stdio MCP 服务器命令
lockfile: tools.lock.json
identities:
  - agent_id: support-agent
    key_hash: sha256:...           # 来自：mcp-gateway new-key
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

使用流程：

1. 为每个智能体运行 `mcp-gateway new-key`；配置中只保存哈希值。
2. 审核上游工具，然后运行 `mcp-gateway pin` 并提交 `tools.lock.json`。
3. 运行 `mcp-gateway serve --port 8765`，让智能体的 MCP 客户端携带 `Authorization: Bearer <key>` 连接 `http://127.0.0.1:8765/mcp`。
4. 在 CI 中或定时运行 `mcp-gateway check`，让工具漂移能够被及时发现。

智能体通过在 `params._meta.approvalId` 中发送审批 ID 来重试被暂缓的调用。

## 对比

下面如实说明各项控制措施分别位于哪里。“直接连接”指智能体的 MCP 客户端使用一个凭据直接连接 MCP 服务器，中间没有网关。

| 控制措施 | 直接连接 | mcp-permission-gateway |
|---|---|---|
| 智能体能看到哪些工具 | 服务器暴露的所有工具 | 只看到该智能体角色允许的工具（`tools/list` 会被过滤） |
| 审核后工具描述被更改 | 按服务器发送的内容使用 | 通过清单锁定检测到；工具在重新审核前被隔离 |
| 工具描述中的隐藏指令 | 传递给模型 | 被投毒扫描标记 |
| 最大退款金额之类的参数限制 | 交给服务器或模型处理 | 网关中的 schema 校验加参数规则 |
| 破坏性操作 | 调用即执行 | 暂缓，等待与具体参数绑定的一次性人工审批 |
| 单个智能体的调用量 | 网关层面没有限制 | 按智能体的令牌桶 |
| 调用记录 | 取决于各个服务器 | 统一的 JSONL 审计日志，只记参数名，不记参数值 |

## 适用范围与局限

这是一个用于学习和小型内部部署的参考实现。它支持 MCP Streamable HTTP 中以 JSON 响应的一个子集（`initialize`、`ping`、`tools/list`、`tools/call`），审批和速率限制保存在内存中，并使用静态 API 密钥。用于生产环境时，请在前面加上 TLS，将审批和限制迁移到共享存储，并用 OAuth 2.1 / 你的身份提供商替换 API 密钥。参见 [docs/SECURITY.md](docs/SECURITY.md)。

## 路线图

来自 [docs/PRODUCT.md](docs/PRODUCT.md#roadmap)：

- [x] 哈希 API 密钥、按智能体的权限范围、清单锁定、投毒扫描、参数规则、一次性审批、速率限制和审计
- [ ] OAuth 2.1 / OIDC 身份；在按智能体角色之上增加按用户的委托
- [ ] 用共享存储（Postgres/Redis）保存审批和速率限制；向 Slack/Teams 发送审批 webhook
- [ ] Streamable HTTP 上游和 SSE 响应
- [ ] 对工具结果进行输出过滤（个人信息脱敏和响应大小上限）

欢迎提出想法和提交 Pull Request。可以先看看标记为 [good first issue](https://github.com/Saty19/mcp-permission-gateway/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22) 的 issue。

## CI

GitHub Actions 工作流位于 [ci/github-actions-ci.yml](ci/github-actions-ci.yml)。要启用它，请复制到 `.github/workflows/ci.yml`（它会在 Python 3.10 和 3.12 上运行测试、演示和 `mcp-gateway check`）。

## 参与贡献

请阅读 [CONTRIBUTING.md](CONTRIBUTING.md)、[行为准则](CODE_OF_CONDUCT.md)和[更新日志](CHANGELOG.md)。

## Star 历史

<a href="https://star-history.com/#Saty19/mcp-permission-gateway&Date">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=Saty19/mcp-permission-gateway&type=Date&theme=dark">
    <img alt="Saty19/mcp-permission-gateway 的 Star 历史图" src="https://api.star-history.com/svg?repos=Saty19/mcp-permission-gateway&type=Date" width="600">
  </picture>
</a>

## 联系我

如果你正在通过 MCP 把 AI 智能体接入业务系统，并希望认真规划权限边界，欢迎在 LinkedIn 上与我联系：[Satyadarsan Senapati](https://www.linkedin.com/in/satyadarsan-senapati-a103701b3)。让我们一起构建可靠的 AI 软件。

## 许可证

[MIT](LICENSE) © 2027 Satyadarsan Senapati
