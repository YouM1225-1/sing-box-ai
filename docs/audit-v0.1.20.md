# v0.1.20 OpenAI 域名复审

2026-12-14，相对 [v0.1.19](audit-2026-12-14.md) 只增加 7 个精确目的主机。Claude 两份 SRS、Voice、UniFi IPv4 与 IPv6 文本保持原样。[差异与测试](evidence/release-v0.1.20/review.json)记载每个新增主机在四种新旧组合下先命中的规则集。

| 目的主机 | 采用依据及边界 |
|---|---|
| `api-oai-apne2.openaimerge.com`、`api-oai-apne3.openaimerge.com`、`api-oai-apse2.openaimerge.com`、`api-oai-euw1.openaimerge.com`、`api-oai-usw2.openaimerge.com` | [OpenAI 分包商清单](https://openai.com/policies/sub-processor-list/)说明连接器使用 Merge。[Merge Link](https://cdn.openaimerge.com/) 的响应头明确允许连接这五个区域主机。[归档](../sources/official/source-records/merge-connectors.json)分别记录正文和策略摘要。按可选依赖启用，租户使用情况可能不同。继续保留原有 CDN。 |
| `o33249.ingest.us.sentry.io` | [Codex v0.177.4 反馈配置](https://github.com/openai/codex/blob/50c90d2e9294930c2a5ee77eb106498f1e2a096e/codex-rs/feedback/src/lib.rs#L64-L65)和[上传调用](https://github.com/openai/codex/blob/50c90d2e9294930c2a5ee77eb106498f1e2a096e/codex-rs/feedback/src/lib.rs#L628-L641)引用此主机。从待审转入可选依赖，OpenAI 规则可独立匹配。 |
| `searchgpt.com` | [入口实测](../sources/evidence/searchgpt-entry-2026-12-14.json)返回 302，跳转到 [ChatGPT 搜索](https://chatgpt.com/search)。按维护者选择保留首跳，不含子域。 |

## 保留的边界

[Codex 自有域分类](https://github.com/openai/codex/blob/50c90d2e9294930c2a5ee77eb106498f1e2a096e/codex-rs/http-client/src/openai_endpoints.rs#L20-L31)确认 `openai.org` 的归属，修正上轮判断。[身份服务](https://github.com/openai/codex/blob/50c90d2e9294930c2a5ee77eb106498f1e2a096e/codex-rs/agent-identity/src/lib.rs#L43-L44)使用部分子域进行预发布测试。生产页面的连接许可不足以推断整域需求。[网络指引](https://help.openai.com/en/articles/9247338-network-recommendations-for-chatgpt-errors-on-web-and-apps)仅列出 `o207216.ingest.sentry.io`，其美国区变体继续待审。两项均不加入 OpenAI 专用集。其他规则仍可能匹配，详见[复核记录](../sources/discovery/openai-review-2026-12-14.json)。

## 验收

候选通过 6,734 项原生检查、111 项回归和 956 次隔离请求。以 39 份外部规则做原序验证，600 次请求覆盖新旧组合。旧版中部分目的先命中通用 AI 列表，反馈主机先命中 Claude 的 Sentry 关键词。新版 7 项均先命中 OpenAI。内置范围、第三方静态列表与网关 DNS 策略有不同边界，明列条目数不能代表净新增业务范围。

发布前通过回环 HTTP 加载候选，核对 927 个目的匹配与 8 个来源方向反例。没有发起账号登录、连接器授权或反馈提交。复现方法见[维护流程](plan.md#consumer)。
