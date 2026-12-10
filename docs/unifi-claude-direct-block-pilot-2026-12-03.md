# UniFi 阻断 Claude 直连的实施方案

2026 年 12 月 3 日。适用于公司 UCG Fiber 的默认网络，实机运行 UniFi Network 11.0.99。

**先让一台测试设备在回退时把流量和 DNS 一起交给 UniFi，用原有三条规则测一遍。** 日常继续经 N100 访问 Claude。只有现有规则出现可复现的漏拦，才有必要测试第四条 `Claude` 应用规则。

[回退设置](#fallback) · [验收方法](#verify) · [应用规则填法](#app) · [清单整理](#lists)

<a id="fallback"></a>

## 一台设备怎么设置

在默认网络 `192.168.3.0/24` 选一台可现场操作的终端。保留平常的网络配置，另准备一套可切回的测试配置。UCG 和 N100 都可保持在线，这样能单独测试 UCG 出口。

| 测试设备 | IPv4 默认网关 | DNS |
| --- | --- | --- |
| 日常配置 | N100，`192.168.3.2` | 现有 DHCP／IPv6 通告值。现场分别是 `223.5.5.5`、`fd00:3::2` |
| 回退配置 | UCG，`192.168.3.1` | 本轮测试只用 UCG 的 `192.168.3.1`。同一个 IPv4 DNS 地址可以查询 A 和 AAAA |

切换只作用于测试设备。先确认它的普通网站可直连，浏览器和系统的实际 DNS 查询也抵达 UCG。浏览器安全 DNS 如果另选了解析器，单改系统 DNS 仍可能走不同路径。网关 dnsmasq 处理了匹配查询，才有机会把客户端实际使用的地址加入域名规则的防火墙集合。[本站 DNS 学习实测](unifi-blocking-completeness-2026-11-18.md) · [dnsmasq 匹配说明](https://thekelleys.org.uk/dnsmasq/docs/dnsmasq-man.html)

**IPv6 要单独看下一跳。** 默认网络使用 SLAAC，UCG 的路由器通告优先级为低。当前 UCG 在该 VLAN 的链路本地地址为 `fe80::aa9c:6cff:fe88:b265`，可与测试端实际使用的 IPv6 下一跳核对。若需要长期提供相同回退方式，可把这套设置放在备用 SSID／VLAN，由该 VLAN 的 UCG 网关提供 DHCP、DNS 和 IPv6 路由通告，故障时由设备切入。主网当前下发 N100，N100 停机后能否自动切换仍须另验。

<a id="verify"></a>

## 先用原有三条规则验收

打开 **设置 → 策略引擎 → 区域 → 区域矩阵**，点源「内部」与目的「外部」的交叉格。现场顺序是 IPv4（10000）、IPv6（10001）、域名（10002），均位于该方向的默认放行之前。本次读取时，域名规则的「命中次数」为 **156**，「上次命中」显示短横线。两条 IP 规则的计数也显示短横线。域名表同时含 Claude、OpenAI 和共享服务，156 不能单独归因到 Claude。

1. **正常代理对照。** 测试设备使用日常配置，确认 Claude 经指定代理可用，记录时间。
2. **回退直连对照。** 切到回退配置，选择一个已知不在阻断表内、平时可直连的网站作为对照。用新的未登录连接分别测试 `claude.ai` 和 `api.anthropic.com`，记录时间、源设备、实际目的 IP 及协议。IPv4 与有可用目的地址的 IPv6 分开测，客户端实际使用 HTTP/3 时再核对 UDP/443。没有可用 AAAA 的样本只能验 IPv4。
3. **对照网关证据。** 在「洞察 → 数据流 → 历史记录」按测试时间、源设备及策略过滤。以同次请求对应的阻断记录为准。若界面没有明细，可用能对应源和目的的网关丢包记录复核。总计数增长只能旁证。来自 Claude 服务端的 401／403 表明请求已经到达服务。若普通网站也超时，应先定位路由。
4. **依结果决定。** 正常代理可用、回退时普通站点可达、Claude 目标有匹配的丢包证据，即可对该样本验收。若确认流量经 UCG、目标仍可达，先核对该目的 IP 是否在静态表、UCG 是否处理了相应 DNS，再用下节试点比较。若重点是「首个直连包也不能离开 WAN」，须核对 WAN 侧实际包迹，应用识别可能要等握手开始才能判定。

<a id="app"></a>

## 有漏拦时，第四条规则怎么填

1. 打开 **设置 → 策略引擎 → 区域**，在「区域矩阵」点**源「内部」这一行与目的「外部」这一列的交叉格**。在下方规则表点 **创建策略**，表单会带入内部 → 外部。
2. 名称填 `AI-阻断直连-Claude应用-试点`。在「源区域」下面点 **设备**。在出现的 **搜索** 框输入测试设备名称，只勾选这台终端。如果只知道内网 IP，可先在「客户端」中用 IP 核对设备名称。
3. 「操作」选 **阻止**。在「目的地区域」下面点 **应用 → 特定 → 选择**，输入 `Claude`，只勾选名称恰为 **Claude** 的项目，点选择弹窗里的 **保存**。回到草稿后，应用处应显示 **Claude** 和 **编辑 (1)**。[UniFi 应用过滤](https://help.ui.com/hc/en-us/articles/28314415752727-Application-Filtering-in-UniFi)
4. 勾选 **数据流日志记录**。核对下表各项和唯一的来源设备，再点表单底部的 **添加策略**。这一步才将规则提交到网关。
5. 在同一个内部 → 外部规则表检查位置。如果需要调整，点 **重新排序**，把新规则移到 **AI-阻断直连-域名** 正下方，点 **完成**。从上向下应依次看到原 IPv4、原 IPv6、原域名和新 Claude 应用规则，`Allow All Traffic` 位于它们下方。若「重新排序」为灰色，先在区域矩阵选中这个方向。

| 字段 | 建议值 |
| --- | --- |
| 名称 | `AI-阻断直连-Claude应用-试点` |
| 源 | 内部 → 设备 → 上述测试终端 |
| 目的 | 外部 → 应用 → 特定 → `Claude` |
| 动作 | 阻止 |
| 匹配 | IP 版本「两者」，协议「全部」，连接状态「全部」，时间表「始终」 |
| 日志与位置 | 开启「数据流日志记录」。在内部 → 外部区域矩阵中，将它放在现有三条 AI 阻断之后、默认 `Allow All Traffic` 之前 |

重复刚才可复现的漏拦样本。如果这次命中新的应用规则，再回到日常配置检查代理，并复测普通直连业务。只有需要拦截清单外、被识别为 Claude 的流量时，才扩大应用规则的来源。若业务边界是只拦既定清单，则保留三条生产策略，对确认遗漏的专用域名逐项维护。试点回退时暂停新规则，测试设备切回日常配置。

<a id="lists"></a>

## 清单最后再整理

- **IP 先保留。** 427 个 IPv4 条目中有 423 个是 OpenAI Voice 单地址。保留它们对原有 OpenAI 策略的作用。Claude 的两个官方 IPv4 入口和一个 IPv6 入口已被现有网段包含。若实测有普通业务误拦，优先审查共享 `34.8.0.0/16` 的实际命中，再决定是否收窄。[现场 IP 分解](unifi-claude-direct-block-review-2026-12-03.md#ips) · [Anthropic 官方 IP](https://platform.claude.com/docs/en/api/ip-addresses)
- **域名可选去重。** 现场 109 项有 8 项已被同表父域覆盖。下方 101 项按本站已验证的父域及子域语义等价。去重只减少维护量。如果准备收窄 `github.com`、`stripe.com` 等共享父域，应重新评估保留哪些具体子域。共享 IP 引起的误拦也需要业务对照。
- **订阅需保留现场增量。** 仓库导出是 75 项，另有 34 项现场补充，包括 `claude.ai` 和 `anthropic.com`。若以后改订阅，先合并全量，在独立对象验证网关首次获取、定时刷新、来源不可用时的行为，保留原静态对象作回退。域名列表刷新与 DNS 地址学习是两件独立的事。[原始 109 项及现场增量](unifi-claude-direct-block-review-2026-12-03.md#extra)

<details>
<summary>展开已核对的 101 项候选清单，可复制到新的测试对象</summary>

每行一项，ASCII 排序，用 LF 换行并保留末尾换行。SHA-256 为 `c520216f1adea8524a5cbcb7ee018386df32e73d85cbfaba9dd3a95180ce8d4e`。适用于这里的 UniFi 域名匹配方式，其他只做精确匹配的产品应使用原始清单。

```text
ant.dev
anthropic-com.ghost.io
anthropic.auth0.com
anthropic.com
anthropic.com.cdn.cloudflare.net
anthropic.team
antspace.dev
api.revenuecat.com
browser-intake-ap1-datadoghq.com
browser-intake-ap2-datadoghq.com
browser-intake-datadoghq.com
browser-intake-datadoghq.eu
browser-intake-ddog-gov.com
browser-intake-us3-datadoghq.com
browser-intake-us5-datadoghq.com
cdn.jsdelivr.net
cdn.openaimerge.com
cdn.tailwindcss.com
cdn.workos.com
cdnjs.cloudflare.com
challenges.cloudflare.com
chat.com
chatbotclaude.com
chatgpt.com
chatgpt.livekit.cloud
chatgpt.site
clau.de
claude-check.shuita.xyz
claude.ai
claude.app
claude.com
claude.dev
claude.new
claude.site
claudeacademy.com
claudemcpclient.com
claudemcpcontent.com
claudemcpusercontent.com
claudepages.dev
claudestudio.com
claudeusercontent.com
code.jquery.com
crixet.com
ct.sendgrid.net
datadoghq.com
fcmtoken.googleapis.com
featuregates.org
fonts.googleapis.com
fonts.gstatic.com
formulae.brew.sh
forwarder.workos.com
frontend-apps-multi-region.workos.com
fullstack-anthropic-website-b-cdn.net
github.com
growthbook.io
hcaptcha.com
host.livekit.cloud
humb.apple.com
images.workoscdn.com
intercom-messenger.com
intercom.io
intercomassets.com
intercomcdn.com
ip.sb
ipify.org
oaistatic.com
oaistatsig.com
oaiusercontent.com
openai.com
openai.com.cdn.cloudflare.net
openai.qualtrics.com
openaiapi-site.azureedge.net
openaiassets.blob.core.windows.net
openaicom-api-bdcpf8c6d2e9atf6.z01.azurefd.net
openaicom.imgix.net
openaicomproductionae4b.blob.core.windows.net
poteto.com
prodregistryv2.org
production-openaicom-storage.azureedge.net
raw.githubusercontent.com
registry.npmjs.org
release-assets.githubusercontent.com
segment.io
sentry.io
servd-anthropic-website.b-cdn.net
setup.workos.com
sift.com
siftscience.com
sora.com
statsig.com
statsigapi.net
storage.googleapis.com
stripe.com
stripe.network
stripecdn.com
turn.livekit.cloud
unpkg.com
usefathom.com
withpersona.com
workos.imgix.net
yoti.com
```

</details>

本文件为实施方案。已核对控制器配置、命中计数和清单等价性。回退测试、应用签名对网页与 API 的覆盖及实际部署效果仍待验证。
