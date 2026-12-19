# sing-box-ai

OpenAI 与 Claude 的 sing-box 规则集。下载 [最新发行](https://github.com/YouM1225-1/sing-box-ai/releases/latest) 或固定版本的资产，校验同一发行的 `SHA256SUMS`。当前仓库版本见 [VERSION](VERSION)，版本差异与验证见 [v0.1.21 审计](docs/claude-duet-2026-12-19.md)。

| 文件 | 适用范围 |
|---|---|
| [openai.srs](dist/openai.srs) | ChatGPT、Voice、登录、搜索旧入口、Merge 连接器及 Codex 安装与反馈 |
| [anthropic.srs](dist/anthropic.srs) | Claude 网页、Duet 入口与 Mac 下载、API、Code、Desktop、Artifacts 及启用的依赖 |
| [anthropic-ip.srs](dist/anthropic-ip.srs) | 服务侧识别来自 Anthropic 的连接，按来源 IP 匹配，不能用于鉴权 |
| [UniFi 文本](docs/unifi.md) | 仅从上述两个目的规则集派生的静态清单 |

使用前检查本地 DNS 与路由顺序。关键词、共享服务和宽网段也会命中其他产品。服务端识别来源时先核对实际对端，反向代理可能改变可见来源。消费者要支持 SRS v2，发布与实机验收分别记录。

v0.1.21 明确登记 Duet 入口，UniFi 域名表新增 `downloads.claude.ai`。Link 网页审批默认关闭。网站运营者可用[独立工具](scripts/claude_agent.py)刷新 Claude-Agent 托管浏览器的来源地址。动态地址不随以上静态文件分发。

## 复现

在仓库根目录使用 [锁定的 Go 版本和编译器平台](tools.lock.json)。首次准备依赖需要联网。推荐 Python 3.13，Python 3.9 的兼容版本由 [requirements.txt](requirements.txt) 选择。

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r requirements.txt
python scripts/bootstrap.py
(cd tests/harness && go mod download && go mod verify)
python scripts/sync.py --output build/review.json
batch=$(mktemp -d)/candidate
python scripts/generate.py --mode candidate --output "$batch"
python scripts/validate.py "$batch"
SINGBOX_TEST_BATCH="$batch" python -m unittest discover -s tests
python scripts/export_unifi.py --check-current
```

如果 `.tools/sing-box` 属于旧版本，先归档旧二进制再运行 bootstrap。校验器按锁文件核对 SHA-256 和源码修订，原生测试使用本地 Go 模块缓存。详见[维护与发布](docs/plan.md)。
