# v0.1.20 构建与发布记录

从[输入提交](https://github.com/YouM1225-1/sing-box-ai/commit/7f7db27ba1121cb60a2be513a5d81391aeefb328)独立构建两份[正式批次](../../../artifacts/v0.1.20/manifest.json)，逐件相同。三份 SRS、三份 JSON 和三份静态文本与[候选批次](../../../artifacts/v0.1.20-rc.1/SHA256SUMS)一致。两份正式批次的 6,734 个原生检查与发布校验均通过。同输入候选通过 111 项单元测试，无跳过。

[审计记录](../../audit-v0.1.20.md)和[隔离测试摘要](review.json)说明新增主机、范围与限制。用 `python scripts/export_unifi.py --check-current` 核对当前导出。对本版运行 `python docs/evidence/release-v0.1.20/remote-probe.py --binary .tools/sing-box --output <新目录>` 验证固定下载地址，仍为 Latest 时可在另一个输出目录加 `--latest` 复验。匹配探测限定在回环，原生进程真实下载规则。
