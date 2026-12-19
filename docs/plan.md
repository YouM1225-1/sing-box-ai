# sing-box-ai 维护与发布

修订 1.50，2026-12-19。用 [VERSION](../VERSION)、[发行归档](../artifacts/) 和 [GitHub Release](https://github.com/YouM1225-1/sing-box-ai/releases) 核对各自的版本。旧版执行记录随历史提交和[证据目录](evidence/)保留。

<a id="scope"></a>
## 1. 输出与范围

两个产品目的集和一个 Anthropic 来源集独立构建。每份 JSON 仅有一条非反选 default 规则，源格式和二进制版本均为 2。域名、目的 IP 在同一条规则中按 sing-box 的匹配语义组合。单独测试纯域名、纯 IP 以及二者同时存在的请求。发布端不修改用户 DNS、出口或网关。

<a id="inputs"></a>
## 2. 固定输入与语义

[上游登记](../sources/upstreams.yaml) 记录 URL、时间、摘要和快照。两份完整 SagerNet 产品 SRS 固定在同一提交，对照同一提交下的两份 v2fly DLC。先用原生工具反编译，再比较域名边界、正则原文、方向和等价网段。DLC 注解只用于追溯。涉及未知结构、未确认共享范围或待审项目时，整对保留上次通过审阅的基线并记下原因。

| 表达式 | 根域 | 任意层子域 | 相似名称 |
|---|---|---|---|
| `domain: example.com` | 是 | 否 | 否 |
| `domain_suffix: .example.com` | 否 | 是 | 否 |
| `domain_suffix: example.com` | 是 | 是 | 否 |

官方通配符仅映射到带前导点的后缀，基线已覆盖根域时保留。规范化为小写 IDNA，拒绝无效标签和非规范网段。正则按[策略](../sources/policy.yaml)逐条固定正反例。公共后缀、私有后缀例外和高影响共享父域需有明确范围依据。关键词只来自明确选择，可能跨产品命中。格式下限与本批实测版本分别记录。

<a id="supplements"></a>
## 3. 补充来源

完整清单以 [OpenAI](../sources/openai.yaml)、[Anthropic](../sources/anthropic.yaml)、[来源地址](../sources/anthropic-ip.yaml) 和 [官方事实](../sources/official/) 为准。完整选取结果及逐条来源见对应批次 manifest 的 `provenance`，精简后的匹配表达式见同批 JSON。合并等价表达式时保留来源证据。共享依赖和用户明确指定的宽范围必须能与官方最小要求区分。

- 对照 OpenAI 网络、登录、WebSocket、Codex 发布和安装要求。连接器取页面策略的明确主机，反馈取固定版源码，搜索旧入口按已选择的首跳处理。Voice 原始 JSON、事实与选取列表逐项相等，地址族、前缀或格式变化需复审。
- 核对 Claude Code、Desktop、API 与支持服务。服务端出站地址按来源方向登记。用户独立选择的目的网段可能覆盖同一地址，需单独验证两个方向。
- 对照 [Duet 入口和托管浏览器](claude-duet-2026-12-19.md)。仅明确的客户端主机参与目的规则选择。Claude-Agent 的动态 SAIL 由独立工具刷新，历史样本仅作复核和离线测试，三个静态集均拒绝引用它作为规则依据。
- 更新来源时保留原始定位、采集时间和摘要。在线发现与离线构建分离。修改工具链时同步锁文件、Go 模块、许可说明和两种读取路径的回归。

## 4. 待审与可选项

[发现记录](../sources/discovery/)不自动进入正式规则。按功能选择必需项，可选依赖以策略明确启用项为准。运行证据受版本、范围和复核日期约束。历史例外仅适用于绑定的版本、日期和摘要，不能挪用。无充分来源时保留原边界，记录影响和待核实条件。

<a id="consumer"></a>
## 5. 消费者验证

```bash
python tests/consumer_durability.py --candidate "$batch" --baseline artifacts/v0.1.20 --output "$(mktemp -d)/consumer"
```

基准取本批开始前的正式版本。需要原序测试时加 `--config "$CONFIG"`，指定可信网关配置。完整外部规则集通过 HTTPS 获取，也可用 `--fixture-cache` 复用上次输出的 fixtures 及相邻摘要。保留 DNS 与路由顺序，用本机回环替身接收出站，仅替换依赖真实桥接的 ICMP 槽位。不得将生成的部署配置副本提交到公开仓库。

同时检查独立规则、移除规则、前置直连或拒绝、响应地址、旧新混合加载与冷启动。检查具体命中位置，遇到 Sentry 等交叉匹配，按独立规则、外部 AI 列表和实际命中下标区分。仅观察到默认代理不足以证明产品规则生效。拒绝 IPv6、DNS 记录类型和实际出口由消费者控制。

<a id="build"></a>
## 6. 构建、验证与发布契约

### 6.1 构建

按[复现步骤](../README.md#复现)保存更新前的 sync 报告。更新后使用 `scripts/sync.py --previous <旧报告> --output <新报告>`，复审增删、范围和未采用项。更新 VERSION，生成候选到新目录。脚本不会自动写入 dist。

### 6.2 证据

归档候选至 `artifacts/v<版本>-rc.<序号>/`，保存 BASE_TAG 和 SHA256SUMS，包含三个 SRS、源 JSON、manifest、cases、matches 和 unifi。审阅正式模式导出的摘要。发布授权与语义审阅绑定目标版本及三份 SRS，审阅还需绑定证据文件。将正式 UniFi 清单摘要写入 [release-review.json](../sources/release-review.json)。提交输入和审阅后，使用该提交构建。

### 6.3 必须通过的测试

两个全新目录分别运行 `scripts/generate.py --mode release --output <目录>` 和 `scripts/validate.py <目录> --for-release`。对照原始基线、反编译、重编译字节、方向与边界、正则正反例、原生结果及输入提交绑定。两次正式批次逐件相同，候选与正式批次的源 JSON、SRS 和三份 UniFi 文本一致。以同输入候选跑完整回归，不能漏掉依赖环境变量的测试。

### 6.4 发布与恢复

1. 将完整正式批次放到版本目录，更新 dist 的三个 SRS 和 unifi，执行 `python scripts/export_unifi.py --check-current`。核对归档提交和远端 tag。
2. 以获批提交生成三个 SRS、manifest、仓库 ZIP 和 SHA256SUMS。上传草稿，回下载校验后先以非 Latest 公开。固定 URL 匿名逐件比对，原生空缓存探测通过才切换 Latest。再对 Latest 重复下载与探测。
3. 写请求结果不明时先查远端状态。保留已发布字节和 tag。需修正制品时发新版本。恢复消费者时按实际授权使用原设置和已核实的上一版本。
4. 静态批准只授予本批制品发布资格。部署、登录、Challenge、Voice、插件、Artifacts、实际出口、地址族及重启持久化分别记录。完整消费者验收按 `consumer_integration_gate` 检查，缺少运行证据时保留 pending。

<a id="execution"></a>
## 7. 本批执行记录

见 [v0.1.21 审计](claude-duet-2026-12-19.md)、[上次发布](evidence/release-v0.1.20/README.md)和[当前证据](evidence/release-v0.1.21/)。
