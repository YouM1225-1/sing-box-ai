# UniFi 静态列表

2026-12-19，sing-box-ai v0.1.21，导出格式 2。[清单摘要和逐条映射](../dist/unifi/manifest.json)与正式批次同源。三份文本均为 ASCII、每行一项。

| 文件 | 条数 | 范围 |
|---|---:|---|
| [domains.txt](../dist/unifi/domains.txt) | 118 | 选中的精确域名和后缀，含被关键词覆盖而未单列在精简 SRS 中的明确名称 |
| [ipv4.txt](../dist/unifi/ipv4.txt) | 863 | 859 个 Voice 地址和 4 个目的网段 |
| [ipv6.txt](../dist/unifi/ipv6.txt) | 1 | 已选择的 IPv6 目的范围 |

运行 `python scripts/export_unifi.py --check-current` 核对版本、发布审阅、制品方向、验证结果、归档和 dist。独立导出使用 `python scripts/export_unifi.py --batch <批次目录> --output <新目录>`。旧版本 1 按原语义恢复。

本版比 v0.1.20 多列 [Duet 的 Mac 下载主机](claude-duet-2026-12-19.md) `downloads.claude.ai`，原表已有父域 `claude.ai`。双栈地址清单逐字节不变。域名表不能表达 6 个关键词和 1 条正则，详见 manifest 的 `omitted`。去掉前导点可能增加根域，精确主机也可能连同子域生效。保留已启用的共享域和宽网段。固定来源集与动态 Claude-Agent 来源均不进入导出。

静态导入后网关不会随 GitHub 更新。先对照旧组和本地增补，按集合去重，只改有差异的成员。回读组引用、策略顺序、地址集合与 DNS 下发结果。DNS 学习依赖实际查询路径和缓存，同一地址还可能承载多个站点。控制器接受配置不能证明所有客户端均已阻断。历史检查见 [DNS 预热](unifi-dns-warmup-2026-11-18.md) 和 [Claude 试点复核](unifi-claude-direct-block-review-2026-12-03.md)。

## v0.1.20 七个新增主机的实测

2026-12-14 在同一网关上核对[七个精确主机](audit-v0.1.20.md)。正常分流时，13 个主机与 IPv4 地址组合全部完成证书校验，活动连接均先匹配 OpenAI 并走代理。六个主机的根路径返回 404，SearchGPT 返回 302。没有登录账号、授权连接器或提交反馈。

绕过代理时只测试目的地址。五个 Merge 主机共用一组地址，每轮按 7 个名称对应的 26 个双栈组合计数，去重后共 10 个地址。测试前后均以非目标双栈流量校验出站路径。

| 现场状态 | TCP/443 阻断 | UDP/443 空数据包阻断 |
|---|---:|---:|
| 规则已下发，仅学到 Sentry 的两个地址 | 2/26 | 未测 |
| 网关自行解析全部七项后 | 26/26 | 26/26 |
| 限定七项的定期预解析触发后 | 26/26 | 26/26 |

初测其余 24 次 TCP 尝试均出现在 WAN。复测按入口、出口和每次尝试的域名规则丢包计数交叉确认。未测试完整的直连 HTTPS 或 QUIC 会话。

[网关 DNS 学习](https://thekelleys.org.uk/dnsmasq/docs/dnsmasq-man.html)依赖网关实际处理的查询。定期预解析是该环境单独部署的措施，不随静态列表分发。它能缩短部分漏拦窗口，无法覆盖所有缓存地址、解析差异、节点离线或网关重载。将本轮共享地址永久加入静态表可能影响无关站点，因此双栈清单保持不变。

## 分组预解析与应用阻断

2026-12-14 复测。静态导出仍为 v0.1.20。下列试验依赖现场网关和 DNS 路径，导入三个文本文件不会自动部署定时任务或[应用过滤](https://help.ui.com/hc/en-us/articles/28314415752727-Application-Filtering-in-UniFi)。

在上述七项之后单独校验 `files.openai.com`、`oaistatic.com`、`oaistatsig.com` 和 `downloads.claude.ai`。首尾两项由原有父域覆盖。参见 [OpenAI 网络指南](https://help.openai.com/en/articles/9247338-network-recommendations-for-chatgpt-errors-on-web-and-apps)和 [Claude Code 下载依赖](https://code.claude.com/docs/en/network-config)。两组共 11 个精确主机，每轮 22 个 A 和 AAAA 查询。预检结果一致、地址未与代理和解析器冲突时才向网关查询。网关若返回不同地址，停止后续查询，已返回的地址仍可能被学习。

| 测试范围 | 观察结果 |
|---|---|
| 11 个预解析名称 | 去重后 IPv4、IPv6 各 12 个地址。按名称和地址组合计数，40 次 TCP 和 40 次空 UDP 均在网关入口可见，出口未见，域名规则的丢包计数增加 80 |
| `chatgpt.com`、`ws.chatgpt.com`、`chat.openai.com` | 启用单独的 ChatGPT 应用规则后，12 个双栈样本的 TCP SYN 均已出 WAN，并完成建连。网关入口可见 TLS 握手数据，出口未见，应用规则丢包计数增加 |
| `api.openai.com` | 同一应用规则下，2 个 IPv4 和 2 个 IPv6 样本均有 TLS 握手数据出网，随后连接重置。不能据此认定 API 直连已被阻断 |
| 正常代理 | 以上 15 个名称共 28 个 IPv4 组合均通过证书校验，活动连接匹配对应的 OpenAI 或 Anthropic 代理规则 |

四个核心入口的解析路径存在分歧，未加入预解析。应用识别可能晚于建连。复测时应分开核对入口、出口、规则命中与证书校验结果。空 UDP 样本无法证明完整 QUIC 会话的结果。本次不涉及登录、语音或业务内容。
