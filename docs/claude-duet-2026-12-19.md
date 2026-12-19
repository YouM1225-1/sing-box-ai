# Claude Duet 域名与 IP 专项核查

2026-12-19，v0.1.21 相对 v0.1.20 的核查记录。**客户端沿用现有目的 IP。网站运营者可单独刷新 Claude-Agent 来源地址。** 两者分开构建和验证。设备配置保持原状。

## 客户端选取

| 场景与证据 | 结论 |
|---|---|
| [Duet 网页入口](https://support.claude.com/en/articles/17631495-get-started-with-claude-duet) | 登记 `claude.ai`，入口路径为 `/duet`。域名规则覆盖整个主机，不能限定路径。 |
| [产品及应用获取页](https://claude.com/product/claude-duet) | 登记 `claude.com`。`assets.claude.com` 和 `support.claude.com` 已由现有规则覆盖。 |
| [Mac 安装指南](https://support.claude.com/en/articles/18942477-install-and-use-claude-duet-for-mac) | 登记 `downloads.claude.ai`。文中 DMG 链接的 HEAD 返回 200。 |
| [Link 网页审批](https://support.claude.com/en/articles/17666484-how-to-use-link-by-stripe-with-claude-duet) | `app.link.com` 也服务其他商户，用户可以改用 Link 移动应用。保留精确可选项，默认关闭。 |
| [Shop Pay](https://support.claude.com/en/articles/17666489-how-to-use-shop-pay-with-claude-duet) 与 Link 帮助 | `help.shop.app`、`support.link.com` 是外部支持链接，未选取。商店、连接器和用户浏览的网站也不整体纳入。 |

前三个主机按对应功能登记在 [claude-duet 事实](../sources/official/claude-duet.json)和[目的清单](../sources/anthropic.yaml)中。使用某个入口时才涉及相应主机。新记录保留了各自的来源，原有关键词或后缀已经能匹配它们。要启用共享 Link 网页审批，可在[策略](../sources/policy.yaml)的 `enabled_optional` 中增加 `app.link.com`，按 [README](../README.md#复现)重新构建。UniFi 域名表不能区分精确主机与后缀，导入前需考虑子域影响。

[Anthropic IP 说明](https://platform.claude.com/docs/en/api/ip-addresses)列出通用的客户端目的网段 `160.79.104.0/23`、`153.61.224.0/22`、`2607:6bc0::/48`。三段已覆盖。未找到 Duet 独立的客户端或语音媒体地址清单，未把 DNS 临时解析结果、共享 CDN、云厂商整段地址或其他产品的语音网段引入规则。详细响应摘要与定位见[来源记录](../sources/official/source-records/claude-duet.json)。

## 托管浏览器来源

[官方识别指南](https://support.claude.com/en/articles/18234133-how-do-anthropic-hosted-browsers-identify-themselves-when-they-browse-the-web-on-a-user-s-behalf)说明 Duet 等产品可以使用 Anthropic 托管浏览器。网站应同时核对可信对端 IP 和 User-Agent 中的 `Claude-Agent` 标记。反向代理场景只采用可信代理提供的来源信息。单凭 IP 或标记无法确定具体用户或完成鉴权，也无法区分 Duet 与其他共用该服务的产品。

[官方 SAIL](https://claude.com/.well-known/sail) 本次列出 10 个 IPv4 单地址，IPv6 列表为空，`expires_after` 为 3,600 秒。[采集样本](../sources/evidence/claude-agent-sail-2026-12-19.toml)仅供审阅与离线回归，不作为当前地址清单使用。通用固定来源集 `anthropic-ip.srs` 保留 `160.79.104.0/21` 和 `153.61.208.0/20`。

在仓库根目录使用 macOS 或 Linux、Python 3.11 以上及仓库锁定依赖。二进制导出另需锁定的 sing-box 编译器。运行以下命令可联网刷新，并在有效期内查看仅含 `source_ip_cidr` 的 JSON 规则。

```bash
python scripts/claude_agent.py refresh
python scripts/claude_agent.py export
```

需要临时 SRS 时使用独立目录，只有命令成功后才读取输出。

```bash
scratch=$(mktemp -d)
python scripts/claude_agent.py export --srs > "$scratch/claude-agent.srs"
```

- [刷新工具](../scripts/claude_agent.py)只请求固定 HTTPS 地址，拒绝重定向、非 200、截断和超过 512 KiB 的响应。缓存位于 `build/claude-agent/cache.json`。刷新时加锁，验证通过后原子替换。常规候选构建和测试不读取该缓存。
- 按 [SAIL 草案第 5 节](https://www.ietf.org/archive/id/draft-kelley-webbotauth-sail-00.html#section-5)从接收时刻计算期限，保守扣除 HTTP 缓存年龄，兼顾绝对截止时间和 30 天上限。清单有效时两次成功拉取至少间隔 1,800 秒。`modified` 仅用于版本核对，不能用于给旧副本续期。
- 本工具只接受当前已审阅的单一服务、地址池和公网 IPv4 单地址格式。地址轮换可自动替换。版本回退、同版本换址、增加服务、地址池、IPv6 或扩大前缀均需重新审阅。失败时返回非零，保留上一份缓存及其原到期时间。导出时重新解析缓存并核对摘要与期限，过期或导出期间发生变更就停止。
- 如需持续使用，可由服务侧调度器每 30 分钟运行一次 `refresh`，检查退出状态以及返回的 Unix 秒值 `expires_at`。**导出的 JSON 和 SRS 自身没有到期机制。** 加载方须在换址时替换规则，到期仍未刷新时停止依赖旧地址。本次未安装定时任务或变更任何服务。

## 对抗性审计与验证

| 反例 | 处理结果 |
|---|---|
| 添加 `duet` 关键词 | 会误命中 `duetdisplay.com` 和 `duet.example.org`，未采用。既有 `claude` 关键词仍可命中 `notclaude.invalid`，保留此前授权范围。 |
| 将 `link.com`、`shop.app` 扩为整域 | 未采用。隔离启用 Link 后，sing-box 仅新增 `app.link.com`，`x.app.link.com`、`support.link.com` 和 `help.shop.app` 均不命中。 |
| 直接把 10 个来源当作客户端目的，或断言它们全部不命中 | 两种做法都会出错。`153.61.208.16` 已被独立选择的目的 `153.61.208.0/20` 覆盖，另外 9 个未进入目的集。固定来源与动态来源也各自验证。 |
| 写入已过期内容、混入无关服务、重复地址、私网、加宽网段、刷新失败或版本回退 | 拒绝无效更新。验证轮换后旧地址移除、缓存不续期，并限制历史样本进入静态规则。 |

- **静态验证**　默认候选通过 6,860 项原生匹配、122 项回归及当前 UniFi 发行一致性校验。三份 SRS 和 UniFi 双栈地址表与 v0.1.20 逐字节一致。域名表只新增 `downloads.claude.ai`，共 118 项。临时启用 Link 的候选通过 6,874 项原生匹配。[来源方向测试](../tests/test_claude_agent.py)另外以 JSON、SRS 和两个方向验证 208 个组合。
- **实际加载**　锁定版本的 sing-box 在本机回环环境运行 16 个进程、376 次请求，DNS 与路由选择通过。测试使用本机替代出口，没有读取生产配置或验证网关原序。独立刷新工具取得的在线 SAIL 与采集样本摘要一致，JSON 和 SRS 导出均通过。
- **业务观测**　未登录的 `claude.ai/duet` 请求返回 HTTP 403，仅能说明该次请求结果。未进行账户登录、语音通话、支付、托管浏览器会话或手机、Mac 应用实测。
