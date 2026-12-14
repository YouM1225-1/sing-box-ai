# UniFi 静态列表

2026-12-14，sing-box-ai v0.1.20，导出格式 2。[清单摘要和逐条映射](../dist/unifi/manifest.json)与正式批次同源。三份文本均为 ASCII、每行一项。

| 文件 | 条数 | 范围 |
|---|---:|---|
| [domains.txt](../dist/unifi/domains.txt) | 117 | 选中的精确域名和后缀，含被关键词覆盖而未单列在精简 SRS 中的明确名称 |
| [ipv4.txt](../dist/unifi/ipv4.txt) | 863 | 859 个 Voice 地址和 4 个目的网段 |
| [ipv6.txt](../dist/unifi/ipv6.txt) | 1 | 已选择的 IPv6 目的范围 |

运行 `python scripts/export_unifi.py --check-current` 核对版本、发布审阅、制品方向、验证结果、归档和 dist。独立导出使用 `python scripts/export_unifi.py --batch <批次目录> --output <新目录>`。旧版本 1 按原语义恢复。

本版比 v0.1.19 增加 7 个明列主机，双栈地址清单逐字节不变。域名表不能表达 6 个关键词和 1 条正则，详见 manifest 的 `omitted`。去掉前导点可能增加根域，精确主机也可能连同子域生效。保留已启用的共享域和宽网段。来源集不进入导出。

静态导入后网关不会随 GitHub 更新。先对照旧组和本地增补，按集合去重，只改有差异的成员。回读组引用、策略顺序、地址集合与 DNS 下发结果。DNS 学习依赖实际查询路径和缓存，同一地址还可能承载多个站点。控制器接受配置不能证明所有客户端均已阻断。历史检查见 [DNS 预热](unifi-dns-warmup-2026-11-18.md) 和 [Claude 试点复核](unifi-claude-direct-block-review-2026-12-03.md)。
