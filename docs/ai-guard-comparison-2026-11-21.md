# AI-Guard 与 sing-box-ai 规则对照报告

- 分析日期 2026-11-21
- 外部项目 `tanjiu6942-design/AI-Guard`
- 本仓库版本 `0.1.17`
- 对照基准为 AI-Guard 主分支提交 [`8ca6309`](https://github.com/tanjiu6942-design/AI-Guard/commit/8ca6309969d49e25d8d604e2728df32f35d3b58f) 与本仓库 `artifacts/v0.1.17`

## 结论

本仓库适合吸收 AI-Guard 的覆盖思路，规则集合采用分层补充更符合当前的证据和发布契约。

| 范围 | 对照结果 | 处理建议 |
| --- | --- | --- |
| ChatGPT 主链路 | AI-Guard 的 5 条均已由 `openai` 语义覆盖 | 维持现状 |
| Claude 主链路 | 10 条中 9 条已由 `anthropic` 的后缀或关键词覆盖 | 保持现有关键词语义，`intercomassets.com` 作为候选审阅 |
| Gemini 与 AI Studio | 7 条均未进入本仓库产品集合 | 若产品范围扩展到 Gemini，新增独立 `google-ai` 规则集 |
| Stripe 支付 | 3 条均已由 `anthropic` 后缀覆盖 | 维持现状 |
| Cloudflare Challenge | `challenges.cloudflare.com` 已覆盖 | 维持精确主机范围 |
| 登录与 Google 支付 | AI-Guard 的 12 条均未覆盖 | 以独立共享依赖集合按需引入 |
| IP 检测站 | AI-Guard 47 个不同站点中，本仓库完整覆盖 `ip.sb` 一个后缀，另有 `ipify.org` 与 `api.ipify.org` 两个 exact 主机 | 以独立 `ip-check` 集合按需引入 |
| DoH、QUIC、STUN、进程规则 | 属于消费者运行时策略 | 在目标客户端配置中单独评估，不并入产品 SRS |

AI-Guard 的 ChatGPT、Claude、Gemini、登录、支付和 IP 检测规则来自 [rules/domains](https://github.com/tanjiu6942-design/AI-Guard/tree/8ca6309969d49e25d8d604e2728df32f35d3b58f/rules/domains)。本仓库的产品集合还包含官方网络依赖、Codex 安装依赖、ChatGPT Voice 地址及 Claude 的消费者补充，因此 AI-Guard 的列表与本仓库之间是交集关系。

## AI-Guard 项目分析

### 目标和运行模型

AI-Guard 是一个 Windows Electron 应用，使用 mihomo、TUN、可选物理网卡 DNS 接管和 WFP 保护来统一 AI 服务的出口。README 将目标描述为让 OpenAI、Anthropic 和 Google 看到一致的出口 IP，并提供 DNS、IPv6、WebRTC、长连接等网络体检。[README](https://github.com/tanjiu6942-design/AI-Guard#readme)

项目把规则分成几类。

- ChatGPT 主链路包含 `chatgpt.com`、`openai.com`、`oaistatic.com`、`oaiusercontent.com`、`chat.com`。[chatgpt-core.yaml](https://raw.githubusercontent.com/tanjiu6942-design/AI-Guard/8ca6309969d49e25d8d604e2728df32f35d3b58f/rules/domains/chatgpt-core.yaml)
- Claude 主链路包含 `claude.ai`、`claude.com`、`anthropic.com`、`claudeusercontent.com`、`clau.de`、hCaptcha、Datadog Intake、Intercom。[claude-core.yaml](https://raw.githubusercontent.com/tanjiu6942-design/AI-Guard/8ca6309969d49e25d8d604e2728df32f35d3b58f/rules/domains/claude-core.yaml)
- Gemini 与 AI Studio 包含 `gemini.google.com`、`gemini.google`、`bard.google.com`、`aistudio.google.com`、`makersuite.google.com`、`alkalimakersuite-pa.clients6.google.com`、`generativelanguage.googleapis.com`。[gemini-core.yaml](https://raw.githubusercontent.com/tanjiu6942-design/AI-Guard/8ca6309969d49e25d8d604e2728df32f35d3b58f/rules/domains/gemini-core.yaml)
- 登录集合覆盖 Apple ID、Google OAuth、Microsoft Live 和 Azure AD。
- 支付集合覆盖 Google One、Google Pay、Chrome 商店和 Stripe。
- IP 检测集合包含 47 个不同站点，并有一条重复的 `whatismyipaddress.com`。[ip-check.yaml](https://raw.githubusercontent.com/tanjiu6942-design/AI-Guard/8ca6309969d49e25d8d604e2728df32f35d3b58f/rules/domains/ip-check.yaml)

### 网络层策略

`core/config/rules.ts` 在域名规则之外加入了几类运行时策略。

- strict 和 precise 模式把 `cloudflare.com`、`cloudflare-dns.com` 作为 Cloudflare 兜底。
- 公共 DoH 域名包含 Google、Cloudflare、Quad9、NextDNS、OpenDNS、AdGuard 等，并把 `1.1.1.1`、`1.0.0.1`、`8.8.8.8`、`8.8.4.4`、`9.9.9.9` 加入专用出口。
- STUN/TURN 与 Google STUN 端口通过 UDP 规则拒绝。
- UDP/443 的 QUIC 连接整体拒绝，Cloudflare Challenge 的 UDP/443 先行放行。
- TUN 模式按进程名处理 `codex.exe`、Claude 和 ChatGPT 桌面客户端。

这些规则解决的是出口一致性、DNS 绕过、WebRTC 泄漏和 SOCKS5 UDP 兼容性。它们依赖 mihomo 的 TUN、进程识别和路由顺序，直接转换为 sing-box 产品域名 SRS 会丢失原始语义。[rules.ts](https://raw.githubusercontent.com/tanjiu6942-design/AI-Guard/8ca6309969d49e25d8d604e2728df32f35d3b58f/core/config/rules.ts)

### 覆盖优点

- 主域名、登录、支付和检测链路被拆开，便于按场景开关。
- `fallback.json` 为规则文件缺失提供了内置回退值。[fallback.json](https://raw.githubusercontent.com/tanjiu6942-design/AI-Guard/8ca6309969d49e25d8d604e2728df32f/rules/fallback.json)
- 项目把 Cloudflare、DoH、QUIC 和 STUN 作为会话稳定性问题处理，覆盖了单纯域名表难以表达的旁路。
- README 记录了实际遇到的 `a.nel.cloudflare.com` 出口跳变、桌面端 QUIC 和住宅 IP 信誉问题，规则设计和故障排查有运行背景。[README 的覆盖说明](https://github.com/tanjiu6942-design/AI-Guard#%E8%BF%99%E4%B8%AA%E5%B7%A5%E5%85%B7%E8%A7%A3%E5%86%B3%E4%BB%80%E4%B9%88)

### 引入时需要保留的边界

AI-Guard 的共享依赖大多以用户体验和出口一致性为目标，条目没有对应本仓库所要求的逐项官方来源、审核状态和目标产品字段。`cloudflare.com`、Google 登录、Microsoft 登录和 IP 检测站还会承接大量非 AI 流量。其 `DOMAIN-KEYWORD`、进程名、端口、TUN、WFP 规则也不能由产品 SRS 等价表达。

## 本仓库当前状态

本仓库以固定 SagerNet 基线 SRS 加经过审核的补充层生成产品规则，核心实现位于 [`scripts/common.py`](../scripts/common.py) 与 [`scripts/validate.py`](../scripts/validate.py)。当前发布物为 [`artifacts/v0.1.17`](../artifacts/v0.1.17)。

| 产物 | 当前字段计数 |
| --- | --- |
| `openai.json` | 25 个 exact domain、17 个 domain suffix、1 个 regex、423 个 destination CIDR |
| `anthropic.json` | 17 个 exact domain、19 个 domain suffix、6 个 domain keyword、5 个 destination CIDR |
| `anthropic-ip.json` | 2 个 source CIDR |

当前策略把 `challenges.cloudflare.com` 保持为精确主机，并明确记录了 Cloudflare 全域扩展会扩大影响面的原因。[当前策略](../docs/plan.md#build) 规则来源和可选项登记在 [`sources/policy.yaml`](../sources/policy.yaml)。Claude 的官方支持页面目前登记了 `static.intercomassets.com`，本仓库测试也专门验证了 `intercomassets.com` 根域及无关子域不会因为该 exact host 被扩大覆盖。[Claude 来源](../sources/official/claude-support.json) [相关测试](../tests/test_pipeline.py)

## 逐组差异

### ChatGPT

AI-Guard 的 5 个 suffix 均已命中 `artifacts/v0.1.17/openai.json`。

| AI-Guard 条目 | 本仓库覆盖方式 |
| --- | --- |
| `chatgpt.com` | `domain_suffix` |
| `openai.com` | `domain_suffix` |
| `oaistatic.com` | `domain_suffix` |
| `oaiusercontent.com` | `domain_suffix` |
| `chat.com` | `domain_suffix` |

本仓库的 OpenAI 集合额外包含 WorkOS、Sentry、Datadog、Stripe、Apple、GitHub、npm、LiveKit、Sora、Voice IP 等依赖。AI-Guard 的五条主链路无需重复登记。

### Claude

AI-Guard 的 10 条中有 9 条被当前 `anthropic` 规则覆盖。

| AI-Guard 条目 | 当前状态 | 说明 |
| --- | --- | --- |
| `claude.ai` | 已覆盖 | `domain_keyword: claude` |
| `claude.com` | 已覆盖 | `domain_keyword: claude` |
| `anthropic.com` | 已覆盖 | `domain_keyword: anthropic` |
| `claudeusercontent.com` | 已覆盖 | `domain_keyword: claude` |
| `clau.de` | 已覆盖 | `domain_suffix` |
| `hcaptcha.com` | 已覆盖 | `domain_suffix` |
| `browser-intake-us5-datadoghq.com` | 已覆盖 | `domain_keyword: browser-intake`，并在来源策略中登记 exact optional host |
| `intercom.io` | 已覆盖 | `domain_suffix` |
| `intercomcdn.com` | 已覆盖 | `domain_suffix` |
| `intercomassets.com` | 精确范围较窄 | 当前登记 `static.intercomassets.com`，未扩成整个后缀 |

`intercomassets.com` 可作为 `claude-support` 的候选补充。AI-Guard 一份规则文件本身不足以证明需要把静态资源主机扩大为整个共享后缀。若要纳入，应先取得该后缀下实际请求主机和功能依赖，再按当前 `sources/` 审核流程登记。

### Gemini

AI-Guard 的 7 条 Gemini 规则全部是本仓库当前的空白范围。

| 条目 | 类型 |
| --- | --- |
| `gemini.google.com` | exact domain |
| `gemini.google` | domain suffix |
| `bard.google.com` | exact domain |
| `aistudio.google.com` | exact domain |
| `makersuite.google.com` | exact domain |
| `alkalimakersuite-pa.clients6.google.com` | exact domain |
| `generativelanguage.googleapis.com` | exact domain |

这些条目适合进入独立的 `google-ai` 产品集合，并补充 Google 登录、订阅和 API 的官方网络证据。它们和 OpenAI、Anthropic 的职责边界清晰，单独发布更利于审核和消费者路由。

### 登录、支付和 IP 检测

AI-Guard 的登录和 Google 支付规则一共 12 条，本仓库当前没有对应的独立集合。登录域名属于共享身份基础设施，Google 支付域名还会承接普通 Google One 与 Chrome 流量。以 AI 产品专用目的引入时，建议建立共享依赖集合，并在路由顺序中明确产品和账号场景。

AI-Guard 的 Stripe 三条已经被当前 `anthropic` 的 `stripe.com`、`stripe.network`、`stripecdn.com` 后缀覆盖。当前 OpenAI 规则还保留 `js.stripe.com` exact host，二者的证据范围不同。

IP 检测集合有 47 个不同站点，当前本仓库完整覆盖 `ip.sb` 一个后缀，另有 `ipify.org` 与 `api.ipify.org` 两个 exact 主机。剩余 46 个后缀范围可形成独立 `ip-check` 集合，用于验证出口 IP 与纯净度。它们适合按用户需要启用，作为产品集合的默认条目会把大量普通访问导向 AI 出口。

## 是否补充域名和规则

### 立即可执行的范围

1. 维持当前 OpenAI 和 Anthropic 产品集合，AI-Guard 的 ChatGPT、Claude、Stripe、Challenge 重复项不产生新条目。
2. 将 `intercomassets.com` 记录为 Claude 支持范围候选，保留当前 `static.intercomassets.com` 精确规则直到取得运行证据。
3. 若本仓库计划支持 Gemini，新增 `google-ai` 规则集，首批纳入 AI-Guard 的 7 条 Gemini 主链路，并为每条记录来源、功能、审核状态和消费者验收。
4. 若目标是统一账号和订阅出口，新增共享 `ai-auth` 或 `ai-billing` 集合，按 exact host 逐条引入 Apple、Google、Microsoft 和 Google Pay 依赖。
5. 若目标是复现 AI-Guard 的出口体检，新增独立 `ip-check` 集合，首批保留 47 个去重后的站点，建立按需启用的消费者配置。

### 当前适合延后登记的范围

- `cloudflare.com` 与 `cloudflare-dns.com` 全域后缀
- 公共 DoH 域名和 5 个 DoH IP
- 全局 UDP/443 QUIC 拒绝
- STUN/TURN 端口拒绝
- `PROCESS-NAME` 规则
- LAN、GEOIP private、国内 GEOIP/GEOsite 分流

这些范围需要结合本仓库的 sing-box 消费者配置、路由顺序、DNS 劫持方式和 IPv6/QUIC 实机结果单独验证。AI-Guard 的实现证据可以作为测试设计参考，当前规则来源可以作为候选发现来源。

## 建议的实现顺序

### 第一阶段

建立差异清单和候选登记，不改变现有发布物。

- `google-ai` 候选 7 条
- `ai-auth` 候选 12 条
- `ip-check` 去重后 47 条，当前完整后缀缺口 46 条
- `intercomassets.com` 候选 1 条

### 第二阶段

为每个集合补充来源和验收。

- Gemini 使用 Google 官方网络文档或运行记录
- 登录与支付使用对应官方服务文档，记录共享基础设施影响
- IP 检测使用实际访问主机清单，记录每个站点的用途
- Intercom 使用 Claude 官方支持页面加载链路和实际请求主机

### 第三阶段

只将通过审核的候选并入 canonical，重新生成 SRS、manifest、UniFi 导出和覆盖测试。产品集合、共享依赖集合和消费者运行时规则保持独立的 provenance，便于后续撤销或调整。

## 复核清单

- [ ] 确认产品范围是否要扩展到 Gemini
- [ ] 确认登录和支付是否需要与 AI 主站保持同一出口
- [ ] 确认 IP 检测站是否属于默认使用场景
- [ ] 为 `intercomassets.com` 取得后缀级请求证据
- [ ] 复核 DoH、QUIC、STUN 是否由实际 sing-box 消费者配置承担
- [ ] 对每个新集合执行 exact、suffix、keyword、IPv4、IPv6 和路由顺序测试

## 参考文件

- [AI-Guard README](https://github.com/tanjiu6942-design/AI-Guard#readme)
- [AI-Guard rules/domains](https://github.com/tanjiu6942-design/AI-Guard/tree/8ca6309969d49e25d8d604e2728df32f35d3b58f/rules/domains)
- [AI-Guard runtime rules](https://github.com/tanjiu6942-design/AI-Guard/blob/8ca6309969d49e25d8d604e2728df32f35d3b58f/core/config/rules.ts)
- [本仓库 OpenAI 来源](../sources/openai.yaml)
- [本仓库 Anthropic 来源](../sources/anthropic.yaml)
- [本仓库策略](../sources/policy.yaml)
- [本仓库 v0.1.17 artifacts](../artifacts/v0.1.17)
- [本仓库发布审核](../sources/evidence/release-v0.1.17-review.json)
