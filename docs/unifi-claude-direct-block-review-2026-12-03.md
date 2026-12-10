# UniFi 更新后的 Claude 直连阻断复核

2026 年 12 月 3 日，北京时间。通过 Chrome 只读核对公司 UCG Fiber。沿用工作区记录的目标，N100 在线时允许 Claude 经指定代理访问，流量直接走 UniFi 出口时拦住清单目标，同时允许其他业务直连。[原配置目标](unifi.md)

**最值得做的是用一台测试设备验证 UniFi 自带的 `Claude` 应用阻断，并确认回退时 DNS 和业务流量实际走哪台网关。** 现有 IP 表已经覆盖 Anthropic 公布的 API 入口。继续扩大网段，或把域名表换成订阅，都解决不了 UniFi 没有学到客户端所用地址的问题。

[现场配置](#live) · [域名与 DNS](#dns) · [IP 范围](#ips) · [试点与验收](#pilot) · [现场补充的 34 个域名](#extra)

<a id="live"></a>

## 升级后现场是什么状态

| 项目 | Chrome 中的实际配置 |
| --- | --- |
| 版本 | UCG Fiber 的 UniFi OS 为 **6.0.19**，更新页显示已是最新。Network 运行 **11.0.99**，官方通道另有 **11.0.104** 可更新。11 月现场记录是 OS 6.0.17、Network 11.0.99。 |
| 防火墙 | `AI-阻断直连-IPv4`、`AI-阻断直连-IPv6`、`AI-阻断直连-域名` 均已启用。三条都是内部任意来源 → 外部、阻止、全部协议、任意端口、始终生效，数据流日志已开启。 |
| 域名 | 规则详情确认选中 `AI-DirectBlock-Domains`，同时匹配 IPv4 和 IPv6。静态表有 **109 项**，描述标记为 11 月 24 日手工同步。策略总表的目的地虽显示短横线，详情中确有列表引用。 |
| IP | `AI-DirectBlock-IPv4` 有 **427 项**，`AI-DirectBlock-IPv6` 有 **1 项**。界面逐项读回后，两份清单的 SHA-256 均与工作区 v0.1.18 归档一致。 |
| 流日志 | 选「1 天」分别查询三条策略，再选「1 周」合并查询，界面均显示「未找到匹配项」。页面同时提示存储影响保留时长。这些查询不足以判断期间是否发生直连、漏拦或成功拦截。 |

Network 11.0.104 的官方说明列出两项修复，涉及 VLAN 与 VPN 数量超限时网络可能被移除，以及特定端口转发失效。当前 11.0.99 已能在防火墙应用库中选到 **Claude**，「标识」已经选中「设备与流量」。试点可以在已安装版本上进行。[Network 11.0.104 发布说明](https://community.ui.com/releases/UniFi-Network-Application-11-0-104/f6136744-4cf3-460d-93a6-c5328a89ab22) · [UniFi OS 6.0.19 发布说明](https://community.ui.com/releases/UniFi-OS-Cloud-Gateways-6-0-19/b4536089-1e19-4b30-bf20-5635fdb6986b)

<a id="dns"></a>

## 域名已在表里，为什么仍可能漏拦

默认网络的 DHCP 下发 **IPv4 网关 `192.168.3.2`（N100）、IPv4 DNS `223.5.5.5`**。IPv6 使用 SLAAC，通告的 DNS 是 **`fd00:3::2`（N100）**。仅看这些设置，不能推定 UniFi 的 DNS 服务处理了客户端的查询，也不能推定 N100 停机时设备会自动改走 UniFi。若客户端仍把离线的 N100 当作下一跳，访问超时也不能算 UniFi 的阻断命中。

此前在同一站点读到的域名规则由网关 dnsmasq 把匹配查询返回的 A／AAAA 地址加入防火墙集合。11 月 18 日从学习集合 **IPv4 0、IPv6 0** 开始，受限预解析后读到 **IPv4 40、IPv6 0**。客户端使用缓存、外部 DNS 或加密 DNS 时，可能取得网关未学到的地址。网关一旦学到共享 CDN 地址，同 IP 的其他服务也可能被挡。12 月 3 日的 Chrome 页面只显示配置和流日志，当天的内核集合数量仍待实测。[本站网关实测](unifi-blocking-completeness-2026-11-18.md) · [历史 A／AAAA 对照](unifi-dns-warmup-2026-11-18.md) · [dnsmasq 的域名与 IP 集合语义](https://thekelleys.org.uk/dnsmasq/docs/dnsmasq-man.html)

**现有根域已覆盖常用入口。** 按上述根域及子域匹配语义，现场的 `anthropic.com` 已包括 `api.anthropic.com`，`claude.com` 已包括 `platform.claude.com`，`claude.ai`、`claudeusercontent.com` 也在表内。重复添加 API 子域不会改变 DNS 学习路径。若实际使用 Google Cloud 托管 Claude API，其端点 `claude.googleapis.com` 在当前 109 项中没有根域匹配，应按实际使用的云端点单独评估。[Anthropic 官方入口示例](https://support.claude.com/en/articles/13198485-enforce-network-level-access-control-with-tenant-restrictions) · [云平台端点与 IP 适用范围](https://platform.claude.com/docs/en/api/ip-addresses)

**共享依赖决定误拦范围。** `github.com`、`registry.npmjs.org`、`stripe.com`、`challenges.cloudflare.com`、`sentry.io` 均在现场表里，影响可能延伸到代码托管、包下载、支付、验证码或其他应用的遥测。建议先把 Claude 服务、OpenAI 业务和共享依赖分别标注。若业务要求这些依赖也必须走代理，应保留相应覆盖。若要缩小影响，可先验证所需主机，再收窄父域。按当前后缀语义，109 项中有 8 项已被同表父域覆盖。只整理这 8 个子域可降到 101 项。若计划收窄父域，具体子域应保留作独立匹配。

<a id="ips"></a>

## 哪些 IP 对阻断 Claude 真正有用

Anthropic 文档的 *inbound* 是流量进入 Anthropic，对应本地防火墙的**目的地址**。官方列出的 API／Console 入口为 IPv4 的 `160.79.104.0/23`、`153.61.224.0/22` 和 IPv6 的 `2607:6bc0::/48`。现场三段均已覆盖。官网、第三方依赖及云厂商托管端点仍需结合域名或实际流量评估。[Anthropic IP 地址及方向](https://platform.claude.com/docs/en/api/ip-addresses)

| 现场条目 | 对本次目标的含义 |
| --- | --- |
| `153.61.224.0/22` | 与官方 IPv4 入口完全一致，可直接作 IP 兜底。 |
| `160.79.104.0/21` | 包含官方入口 `160.79.104.0/23`，整个 `/21` 也被官方列为 Anthropic 出站范围。收窄至 `/23` 会放开现有策略覆盖的其余地址。 |
| `153.61.208.0/20` | 官方用途为 Anthropic 主动对外连接。仓库另有用户指定的**目的**规则，所以它确实在现场表中。可独立标注为扩展覆盖。 |
| `34.8.0.0/16` | 仓库按共享依赖和历史覆盖要求纳入，共 65,536 个 IPv4 地址。若要减少误拦，优先调查该段的非 Claude 流量及具体目的地址。 |
| `2607:6bc0::/32` | 同时覆盖官方 `2607:6bc0::/48` 和项目曾要求覆盖的 `2607:6bc0:11::/48`。直接缩成一个官方 `/48` 会丢掉后者。 |
| 其余 423 个 IPv4 单地址 | 全部来自本批 **OpenAI** 制品的 ChatGPT Voice 清单。可单独管理，继续承接现有 OpenAI 直连保护。 |

上述归属已与本地发布制品对照。[完整 IPv4 表](../artifacts/v0.1.18/unifi/ipv4.txt) · [完整 IPv6 表](../artifacts/v0.1.18/unifi/ipv6.txt) · [Anthropic 目的规则来源](../sources/anthropic.yaml) · [历史 IPv6 覆盖决定](claude-ip-research-2026-10-09.md) · [OpenAI 对 Voice 地址表的说明](https://help.openai.com/en/articles/9247338-network-recommendations-for-chatgpt-errors-on-web-and-apps)

<a id="pilot"></a>

## 建议怎样试，怎样判断有效

1. **先用一台可独立走 UniFi 的测试设备。** 在「设置 → 策略引擎 → 策略表 → 新建策略 → 防火墙」，来源选该设备或专用测试 VLAN，目的选「外部 → 应用 → 特定 → Claude」，动作选「阻止」，双栈、全部协议、开启数据流日志。对照前后只改变这一个条件。记录实际命中的规则名。若已有 IP 或域名规则先命中，该样本只能验证原规则。应用识别适合作补充，网页、API、QUIC 的实际识别率要分别验证。若要求连首个直连包都不出 WAN，还要核对 IP 阻断与 WAN 侧观测。[UniFi 应用过滤](https://help.ui.com/hc/en-us/articles/28314415752727-Application-Filtering-in-UniFi)
2. **把 DNS 试验限定在回退路径。** 在同一测试设备上对照当前 DNS 路径与直接使用 UniFi DNS 的结果，同时确认该设备的实际下一跳。记录 A／AAAA 回答、客户端实际选择的目的 IP 和命中策略。这样能区分域名学习缺口、静态 IP 命中和 N100 停机造成的单纯断网。主网 DHCP／RA 涉及所有用户，单机结果足以先判断是否值得调整。
3. **最后再决定是否改动态清单。** 当前界面允许为域名、IPv4、IPv6 分别新建 HTTPS 动态列表，刷新可选 **24、48、72 小时**，默认 24 小时。更新的是清单条目，客户端使用的 DNS 仍由网络配置决定。仓库的域名导出只有 **75 项**，现场是这 75 项再加下方 **34 项**。直接订阅原文件会丢掉 `claude.ai`、`anthropic.com` 等现场根域。若采用订阅，先合并并校验 109 项，在独立列表验证网关可获取、一次真实定时刷新、来源中断或空表时的行为，再切换引用。选用 N100 停机时网关仍能访问的来源，并留存可恢复的静态清单。本站旧记录中，控制器预览成功与网关访问 GitHub Raw 超时曾同时出现。[75 项发布清单](../artifacts/v0.1.18/unifi/domains.txt) · [导出时省略的 6 个关键词和 1 条正则](../artifacts/v0.1.18/unifi/manifest.json) · [历史订阅测试](unifi.md)

**DNS 内容过滤会改变解析结果。** CyberSecure 的黑名单可在 DNS 阶段拒绝请求。同一 DNS 配置若也服务正常代理设备，合法代理访问可能一并受影响。本站此前在 Network 11.0.99 单独保存纯清单时还遇到必须选择分类的限制。对现有目标，优先在回退设备上试应用识别，避免扩大到整网 DNS。[UniFi 内容过滤原理](https://help.ui.com/hc/en-us/articles/12568927589143-Content-and-Domain-Filtering-in-UniFi) · [本站纯清单测试](unifi.md)

### 试点通过条件

| 测试 | 应观察到的结果 |
| --- | --- |
| N100 在线，正常代理访问 | Claude 网页和 API 仍可用，UniFi 侧核对到代理节点的外层连接。普通业务按预期直连。 |
| 同一设备直接走 UniFi | 测 `claude.ai` 和 `api.anthropic.com` 的新连接。在有对应地址及协议支持时分别测 IPv4、IPv6、TCP/443、QUIC/UDP 443。将时间、目的地址与具体阻断记录或网关丢包计数对应。 |
| 已缓存地址、不同 DNS | 比对网关与客户端的答案，并对实际选用的 IP 验证阻断。API 返回服务端 HTTP 401／403 表示已连到服务。把超时计为网关阻断须有同次丢包证据。 |
| 误拦与回退 | 选日常需直连的普通站点，并对照 GitHub、npm、支付等共享服务的既定策略。N100 故障场景要同时证明普通站点可达、Claude 直连被拦。优先在测试端模拟回退，生产 N100 无需为此重启。 |

本次完成版本、策略、清单和流日志的只读核对。上述试点、真实直连命中和定时刷新均待实测。试点回退时停用新增策略，若已切换清单则恢复原列表引用。

<a id="extra"></a>

## 现场比发布清单多出的 34 个域名

以下是逐项差集，名称按现场值保留。它们与归档 75 项合并后，可完整恢复现场 109 项。部分名称来自历史人工补充，其中包括第三方服务。109 项按 ASCII 排序，每行一项并以 LF 结束，SHA-256 为 `bfc0b63e197ad2834908e6d32ff217461729f94cdb9e61192a6e557613b50195`。[归档的 75 项](../artifacts/v0.1.18/unifi/domains.txt)

```text
anthropic-com.ghost.io
anthropic.auth0.com
anthropic.com
anthropic.com.cdn.cloudflare.net
anthropic.team
browser-intake-ap1-datadoghq.com
browser-intake-ap2-datadoghq.com
browser-intake-datadoghq.eu
browser-intake-ddog-gov.com
browser-intake-us3-datadoghq.com
browser-intake-us5-datadoghq.com
chatbotclaude.com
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
datadoghq.com
fullstack-anthropic-website-b-cdn.net
http-intake.logs.us5.datadoghq.com
http-intake.us5.datadoghq.com
sentry.io
servd-anthropic-website.b-cdn.net
sift.com
siftscience.com
```

<details>
<summary>展开归档的 75 项域名，与上方 34 项合计 109 项</summary>

```text
ant.dev
antspace.dev
api.github.com
api.ipify.org
api.revenuecat.com
browser-intake-datadoghq.com
cdn.jsdelivr.net
cdn.openaimerge.com
cdn.tailwindcss.com
cdn.workos.com
cdnjs.cloudflare.com
challenges.cloudflare.com
chat.com
chatgpt.com
chatgpt.livekit.cloud
chatgpt.site
clau.de
code.jquery.com
crixet.com
ct.sendgrid.net
fcmtoken.googleapis.com
featuregates.org
fonts.googleapis.com
fonts.gstatic.com
formulae.brew.sh
forwarder.workos.com
frontend-apps-multi-region.workos.com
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
js.stripe.com
o207216.ingest.sentry.io
o33249.ingest.sentry.io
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
rum.browser-intake-datadoghq.com
segment.io
setup.workos.com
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

<details>
<summary>展开 8 个已被同表父域覆盖的子域</summary>

| 同表父域 | 已包含的子域 |
| --- | --- |
| `github.com` | `api.github.com` |
| `ipify.org` | `api.ipify.org` |
| `datadoghq.com` | `http-intake.logs.us5.datadoghq.com`、`http-intake.us5.datadoghq.com` |
| `stripe.com` | `js.stripe.com` |
| `sentry.io` | `o207216.ingest.sentry.io`、`o33249.ingest.sentry.io` |
| `browser-intake-datadoghq.com` | `rum.browser-intake-datadoghq.com` |

</details>
