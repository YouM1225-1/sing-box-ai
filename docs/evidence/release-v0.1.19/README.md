# v0.1.19 构建记录

[输入提交](https://github.com/YouM1225-1/sing-box-ai/commit/9d01926555466c8dac935e7e463e162cc6f4e7c0) 与 [正式清单](../../../artifacts/v0.1.19/manifest.json) 对应。与[候选](../../../artifacts/v0.1.19-rc.1/)逐件对照三个 SRS、三个规范 JSON 和三份 UniFi 文本，均相同。两次独立正式构建目录完全相同，分别通过 6,636 个原生检查和发布门槛。同输入候选通过 109 项测试，无跳过。

运行 `python scripts/export_unifi.py --check-current` 可检查归档、授权、验证结果与 dist。用本版本的 [remote-probe.py](remote-probe.py) 并传入 `--binary .tools/sing-box --output <新目录>` 检查固定下载。加 `--latest` 时要求本版仍为 Latest。探测仅在回环发起模拟业务请求。

详见[审计记录](../../audit-2026-12-14.md)。

[GitHub 发布](https://github.com/YouM1225-1/sing-box-ai/releases/tag/v0.1.19) 的六件资产已从草稿、固定版本和 Latest 分别回下载比对。固定版和 Latest 各有 913 次目的匹配探测和 8 次来源方向反例，包含 859 个 Voice 正例与 27 个移除地址。两个入口均从空缓存启动，成功加载三份 SRS。探测进程正常退出，监听全部关闭。

[发行与探测摘要](publication.json) · [资产校验和](SHA256SUMS) · [Latest 观察边界](latest-since.txt)
