"""验证固定或 Latest v0.1.21 的空缓存加载。业务请求限本机回环。"""
import argparse
import datetime
import hashlib
import ipaddress
import json
import pathlib
import re
import socket
import struct
import subprocess
import sys
import time
import tomllib
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
from common import archives, compiler, load, need, output_path
from claude_agent import source_hosts

VERSION = "0.1.21"
EXPECTED = {name.removesuffix(".srs"): digest for name, digest in
            load(ROOT / "sources/release-review.json")["artifacts"].items()}
VOICE = {row["ipv4Prefix"].split("/")[0] for row in load(ROOT / "sources/official/chatgpt-voice.json")["prefixes"]}
PREVIOUS = set(load(ROOT / "artifacts/v0.1.19/openai.json")["rules"][0]["domain"])
PREVIOUS_ADDITIONS = set(load(ROOT / "artifacts/v0.1.20/openai.json")["rules"][0]["domain"]) - PREVIOUS
# 用更早版本继续检验已经移除的 Voice 地址。
OLD = {s.split("/")[0] for s in load(ROOT / "artifacts/v0.1.18/openai.json")["rules"][0]["ip_cidr"]}
# 主入口先判 OpenAI，再判 Claude，随后仅来源地址，最后拒绝所有其他请求。
CASES = [(host, 0) for host in sorted(VOICE)] + [(host, 3) for host in sorted(OLD - VOICE)]
CASES += [(host, 1) for host in ("claude.ai", "api.anthropic.com", "cdn.plot.ly", "hcaptcha.com",
          "lupk8zyo.messenger.intercom-chat.com", "160.79.104.0",
          "153.61.208.0", "153.61.223.255", "153.61.227.255", "2607:6bc0::1", "2607:6bc0:ffff::1")]
CASES += [(host, 0) for host in ("chatgpt.com", "ws.chatgpt.com", "api.openai.com", "api.github.com",
          "release-assets.githubusercontent.com", "cdn.openaimerge.com", "challenges.cloudflare.com")]
CASES += [(host, 3) for host in ("unrelated.plot.ly", "probe.cdn.plot.ly", "probe.lupk8zyo.messenger.intercom-chat.com",
          "openai.org", "cloudflare.com", "chatgpt.com.test", "153.61.207.255", "153.61.228.0", "2607:6bc1::1")]
CASES += [(host, 0) for host in sorted(PREVIOUS_ADDITIONS)]
# Sentry 子域反例仍命中 Claude 关键词，不能误记为 OpenAI 命中。
CASES += [(host, 1) for host in ("o207216.ingest.us.sentry.io", "probe.o33249.ingest.us.sentry.io")]
CASES += [(host, 3) for host in ("api.openai.org", "openaimerge.com", "www.searchgpt.com",
                                  "api-oai-other.openaimerge.com", "probe.api-oai-usw2.openaimerge.com")]
SOURCE_DIRECTION_CASES = [(host, 3) for host in ("160.79.103.255", "160.79.104.0", "160.79.111.255",
                          "160.79.112.0", "153.61.207.255", "153.61.208.0", "153.61.223.255", "153.61.224.0")]

# 仅从已归档的 SAIL 样本产生回归用例。现场规则不得从该样本更新。
SAMPLE = ROOT / archives(ROOT)["claude-agent-sail-20261219"]["path"]
AGENT = [host.removesuffix("/32") for host in source_hosts(tomllib.loads(SAMPLE.read_text()))]
CASES += [(host, 1) for host in ("claude.com", "downloads.claude.ai", "support.claude.com", "assets.claude.com")]
CASES += [(host, 3) for host in ("duetdisplay.com", "app.link.com", "link.com", "x.app.link.com",
                                  "support.link.com", "help.shop.app")]
CASES += [(host, 1 if host == "153.61.208.16" else 3) for host in AGENT]
SOURCE_DIRECTION_CASES += [(host, 3) for host in AGENT]


def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def recv(sock, count):
    data = b""
    while len(data) < count:
        part = sock.recv(count - len(data))
        if not part:
            raise EOFError("socket closed")
        data += part
    return data


def request(port, host):
    with socket.create_connection(("127.0.0.1", port), timeout=3) as sock:
        sock.sendall(b"\x05\x01\x00")
        assert recv(sock, 2) == b"\x05\x00"
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            atyp, encoded = 3, bytes([len(host)]) + host.encode()
        else:
            atyp, encoded = (4 if address.version == 6 else 1), address.packed
        sock.sendall(bytes([5, 1, 0, atyp]) + encoded + struct.pack("!H", 443))
        try:
            response = recv(sock, 4)
            return {"connected": response[1] == 0, "reply": response[1], "socks_atyp": atyp}
        except (OSError, EOFError) as error:
            return {"connected": False, "result": type(error).__name__, "socks_atyp": atyp}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=pathlib.Path, required=True)
    parser.add_argument("--output", type=pathlib.Path, required=True)
    parser.add_argument("--latest", action="store_true", help="Probe Latest URLs against the same expected v0.1.21 hashes")
    args = parser.parse_args()
    need(__debug__, "请启用 Python 断言")
    binary, _ = compiler(ROOT, binary=args.binary)
    need(load(ROOT / "sources/release-review.json")["project_version"] == VERSION, "请使用该版本的 checkout")
    need(set(EXPECTED) == {"openai", "anthropic", "anthropic-ip"}, "制品集合不完整")
    need(len(PREVIOUS_ADDITIONS) == 7 and "o33249.ingest.us.sentry.io" in PREVIOUS_ADDITIONS, "上版新增主机不符")
    need(len(AGENT) == 10 and "153.61.208.16" in AGENT, "Claude-Agent 样本不符")
    need(len(VOICE) == 859 and len(OLD - VOICE) == 27, "Voice 版本不符")
    out = output_path(args.output)
    out.mkdir(parents=True, exist_ok=False)
    release_path = "latest/download" if args.latest else "download/v0.1.21"
    result = {
        "schema": 1,
        "version": VERSION,
        "url_mode": "latest" if args.latest else "fixed",
        "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "method": f"Native sing-box beta.1 with {release_path} GitHub release URLs, empty initial cache, default HTTP client and no download_detour. All test business destinations rejected on loopback SOCKS.",
        "boundary": "Actual HTTPS fetch via existing Mac network. No N100, TUN, system DNS/routes/firewall or production configuration/service changes. Does not prove production startup or authenticated product functionality.",
        "script_sha256": sha(pathlib.Path(__file__).read_bytes()),
        "binary_sha256": sha(binary.read_bytes()),
        "binary_version": subprocess.check_output([str(binary), "version"], text=True),
        "assets": {}, "requests": [], "source_direction_requests": [], "passed": False,
    }
    with socket.socket() as primary_reservation, socket.socket() as source_reservation:
        primary_reservation.bind(("127.0.0.1", 0))
        source_reservation.bind(("127.0.0.1", 0))
        port = primary_reservation.getsockname()[1]
        source_port = source_reservation.getsockname()[1]
    cache = out / "cold-cache.db"
    assert not cache.exists()
    sets = [{"type": "remote", "tag": product, "format": "binary", "url": f"https://github.com/YouM1225-1/sing-box-ai/releases/{release_path}/{product}.srs", "update_interval": "24h"} for product in EXPECTED]
    config = {
        "log": {"level": "debug", "disabled": False, "timestamp": True},
        "dns": {"servers": [{"type": "local", "tag": "bootstrap-dns"}], "final": "bootstrap-dns"},
        "inbounds": [
            {"type": "socks", "tag": "audit-socks", "listen": "127.0.0.1", "listen_port": port},
            {"type": "socks", "tag": "source-audit-socks", "listen": "127.0.0.1", "listen_port": source_port},
        ],
        "outbounds": [{"type": "direct", "tag": "unused-direct"}],
        "http_clients": [{"tag": "bootstrap-http"}],
        "route": {"default_http_client": "bootstrap-http", "default_domain_resolver": "bootstrap-dns", "rule_set": sets, "rules": [
            {"inbound": ["audit-socks"], "rule_set": "openai", "action": "reject", "no_drop": True},
            {"inbound": ["audit-socks"], "rule_set": "anthropic", "action": "reject", "no_drop": True},
            {"rule_set": "anthropic-ip", "action": "reject", "no_drop": True},
            {"action": "reject", "no_drop": True},
        ]},
        "experimental": {"cache_file": {"enabled": True, "path": str(cache.resolve())}},
    }
    config_path, log_path = out / "config.json", out / "runtime.log"
    write(config_path, config)
    checked = subprocess.run([str(binary), "check", "-c", str(config_path)], capture_output=True, text=True, check=False)
    result["config_check"] = {"exit": checked.returncode, "stderr": checked.stderr}
    assert checked.returncode == 0, checked.stderr
    child = None
    try:
        with log_path.open("w") as log:
            child = subprocess.Popen([str(binary), "run", "-c", str(config_path)], stdout=log, stderr=subprocess.STDOUT)
            deadline = time.monotonic() + 120
            while child.poll() is None and time.monotonic() < deadline and "sing-box started" not in log_path.read_text():
                time.sleep(.1)
            trace = log_path.read_text()
            assert child.poll() is None and "sing-box started" in trace, trace
            result["native_started"] = True
            for inbound, request_port, cases, result_key in (
                ("audit-socks", port, CASES, "requests"),
                ("source-audit-socks", source_port, SOURCE_DIRECTION_CASES, "source_direction_requests"),
            ):
                for host, index in cases:
                    offset = log_path.stat().st_size
                    response = request(request_port, host)
                    time.sleep(.01)
                    with log_path.open("rb") as reader:
                        reader.seek(offset)
                        trace = re.sub(r"\x1b\[[0-9;]*m", "", reader.read().decode("utf-8", errors="replace"))
                    matches = [{"index": int(i), "description": desc} for i, desc in re.findall(r"router: match\[(\d+)\] (.*)", trace)]
                    expected_description = [
                        "inbound=audit-socks rule_set=openai => reject",
                        "inbound=audit-socks rule_set=anthropic => reject",
                        "rule_set=anthropic-ip => reject", "=> reject",
                    ][index]
                    destination = f"[{host}]:443" if ":" in host else f"{host}:443"
                    inbound_seen = f"inbound/socks[{inbound}]: inbound connection to {destination}" in trace
                    row = {"host": host, "inbound": inbound, "expected_index": index, "inbound_host_logged": inbound_seen, "matches": matches, **response}
                    result[result_key].append(row)
                    # 拒绝本身不证明匹配正确：同时核验本请求入口、主机和唯一规则索引及描述。
                    assert not response["connected"] and inbound_seen, row
                    try:
                        address = ipaddress.ip_address(host)
                    except ValueError:
                        expected_atyp = 3
                    else:
                        expected_atyp = 4 if address.version == 6 else 1
                    assert response["socks_atyp"] == expected_atyp, row
                    assert matches == [{"index": index, "description": expected_description}], row
            result["primary_request_count"] = len(result["requests"])
            result["source_direction_request_count"] = len(result["source_direction_requests"])
            assert result["primary_request_count"] == len(CASES)
            assert result["source_direction_request_count"] == len(SOURCE_DIRECTION_CASES)
            assert child.poll() is None, "探测期间原生进程提前退出"
    finally:
        if child is not None:
            if child.poll() is None:
                child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait(timeout=5)
            result["process"] = {"pid": child.pid, "exited": child.poll() is not None, "exit": child.returncode}
        result["listeners"] = []
        for inbound, listening_port in (("audit-socks", port), ("source-audit-socks", source_port)):
            with socket.socket() as sock:
                sock.settimeout(.2)
                result["listeners"].append({"inbound": inbound, "host": "127.0.0.1", "port": listening_port, "closed": sock.connect_ex(("127.0.0.1", listening_port)) != 0})
        result["config_sha256"] = sha(config_path.read_bytes())
        result["runtime_log_sha256"] = sha(log_path.read_bytes())
        write(out / "results.json", result)
    assert result["process"]["exited"] and result["process"]["exit"] == 0 and all(listener["closed"] for listener in result["listeners"]), result
    cached = cache.read_bytes()
    native_log = re.sub(r"\x1b\[[0-9;]*m", "", log_path.read_text())
    for item in sets:
        product = item["tag"]
        with urllib.request.urlopen(item["url"], timeout=30) as response:
            data = response.read(2 * 1024 * 1024 + 1)
            assert len(data) <= 2 * 1024 * 1024, "发行制品超出探测大小上限"
            asset = {"url": item["url"], "http_status": response.status, "final_hostname": urllib.parse.urlparse(response.url).hostname, "bytes": len(data), "sha256": sha(data)}
        assert asset["http_status"] == 200 and asset["sha256"] == EXPECTED[product], asset
        asset["cache_contains_complete_expected_srs"] = data in cached
        assert asset["cache_contains_complete_expected_srs"], product
        asset["native_update_logged"] = bool(re.search(r"router: updated rule-set " + product + r"(?:\n|$)", native_log))
        assert asset["native_update_logged"], native_log
        (out / (product + ".srs")).write_bytes(data)
        result["assets"][product] = asset
    result["cache_sha256"] = sha(cached)
    result["config_sha256"] = sha(config_path.read_bytes())
    result["runtime_log_sha256"] = sha(log_path.read_bytes())
    result["passed"] = True
    write(out / "results.json", result)
    print(json.dumps({"passed": True, "primary_requests": len(result["requests"]), "source_direction_requests": len(result["source_direction_requests"]), "assets": result["assets"], "results": str(out / "results.json")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
