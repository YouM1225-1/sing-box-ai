# v0.1.21 构建与发布记录

2026-12-19。从[审阅后的输入提交](https://github.com/YouM1225-1/sing-box-ai/commit/ba8b8f9c16c88f94b0b5bff1961d4b25415c454b)分别在两个新目录构建[正式批次](../../../artifacts/v0.1.21/manifest.json)。两次都通过发布校验和 6,860 项原生匹配，13 个文件逐字节一致。三份 SRS、三份源 JSON、三份 UniFi 文本、用例和匹配结果与[归档候选](../../../artifacts/v0.1.21-rc.1/SHA256SUMS)及审阅后同输入候选一致。两批候选分别通过 122 项回归，无跳过。

[Duet 核查报告](../../claude-duet-2026-12-19.md)和[测试摘要](review.json)记录来源、选择理由与验证边界。输入差异可对照[更新前](before.json)与[更新后](after.json)。原生匹配与本机回环测试不能证明生产网关或用户设备实际行为。

在本版 checkout 使用 Python 3.13 和锁定依赖，运行 `python scripts/export_unifi.py --check-current` 核对导出。发布后可运行 `python docs/evidence/release-v0.1.21/remote-probe.py --binary .tools/sing-box --output "$(mktemp -d)/fixed"` 验证固定下载地址。本版仍为 Latest 时可另选新目录加 `--latest` 复验。原生进程从空缓存下载三份规则，匹配请求均在本机回环拒绝。
