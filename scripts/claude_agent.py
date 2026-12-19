"""Refresh Claude-Agent SAIL or export its unexpired source-only sing-box rule."""
import argparse
import datetime as dt
import hashlib
import http.client
import ipaddress
import json
import sys
import tempfile
import time
import urllib.request
from email.utils import parsedate_to_datetime
from pathlib import Path

from common import ROOT, Invalid, compiler, load, local_path, need, run, semantic_key, write_json

try:
    import tomllib
except ImportError:  # Static builds still support Python 3.9.
    tomllib = None

URL = "https://claude.com/.well-known/sail"
SCHEMA = "draft-kelley-webbotauth-sail-00"
LIMIT = 512 * 1024
MIN_REFRESH = 1800
MAX_LIFETIME = 30 * 24 * 3600
# SAIL section 4.4.2 also excludes globally reachable special-purpose addresses.
EXCLUDED = tuple(ipaddress.ip_network(net) for net in (
    "192.0.0.0/24", "192.88.99.0/24", "192.31.196.0/24", "192.175.48.0/24", "192.52.193.0/24",
))


def single_table(doc, field, name):
    rows = doc.get(field)
    need(isinstance(rows, list) and len(rows) == 1 and isinstance(rows[0], dict),
         f"Review changed {field} before refreshing")
    key = rows[0].get("name")
    need(isinstance(key, str) and key.isascii() and key.lower() == name, f"Unexpected {field} name")
    return rows[0]


def source_hosts(doc):
    """Accept only the reviewed Claude-Agent topology. Never merge other services."""
    service = single_table(doc, "services", "claude-agent")
    pool = single_table(doc, "prefix_sets", "agentic-browser-use")
    refs = service.get("prefix_sets")
    need(isinstance(refs, list) and len(refs) == 1 and isinstance(refs[0], str)
         and refs[0].isascii() and refs[0].lower() == pool["name"].lower(), "Unexpected SAIL reference")
    need(service.get("exhaustive") is True and pool.get("exclusive") is True, "SAIL assertions changed")
    need(service.get("ipv4_prefixes", []) == [] and service.get("ipv6_prefixes", []) == []
         and pool.get("ipv6_prefixes", []) == [],
         "Review direct prefixes or IPv6 before refreshing")
    values = pool.get("ipv4_prefixes")
    need(isinstance(values, list) and values, "Missing Claude-Agent IPv4 hosts")
    hosts = set()
    for value in values:
        need(isinstance(value, str), "Invalid IPv4 host")
        ip = ipaddress.IPv4Address(value.removesuffix("/32"))
        need(value in (str(ip), f"{ip}/32") and ip.is_global and not ip.is_multicast
             and not any(ip in net for net in EXCLUDED), "Expected a public unicast IPv4 host")
        need(ip not in hosts, "Duplicate Claude-Agent IP")
        hosts.add(ip)
    return [f"{ip}/32" for ip in sorted(hosts)]


def timestamp(value):
    need(isinstance(value, dt.datetime) and value.tzinfo is not None, "Expected offset date-time")
    return int(value.timestamp())


def parse(body, received, age):
    """Derive the deadline from the original receipt, never the cache file's mtime."""
    need(tomllib is not None, "Use Python 3.11+ for Claude-Agent SAIL")
    need(isinstance(body, str) and len(body.encode()) <= LIMIT, "Invalid or oversized SAIL body")
    need(type(received) is int and received > 0 and type(age) is int and age >= 0, "Invalid receipt time")
    doc = tomllib.loads(body)
    need(doc.get("schema") == SCHEMA, "Review changed SAIL schema")
    modified = timestamp(doc.get("modified"))
    need(modified <= received + 60, "Future SAIL modification time")
    need("expires_after" in doc or "expires" in doc, "Missing SAIL expiry")
    ttl = doc.get("expires_after", MAX_LIFETIME)
    need(type(ttl) is int and ttl > 0, "Invalid SAIL lifetime")
    deadline = received - age + min(ttl, MAX_LIFETIME)
    if "expires" in doc:
        absolute = timestamp(doc["expires"])
        need(absolute > modified, "Invalid absolute expiry")
        deadline = min(deadline, absolute)
    need(deadline > received, "SAIL already expired on receipt")
    record = dict(url=URL, received_at=received, http_age=age, expires_at=deadline,
                  modified=modified, sha256=hashlib.sha256(body.encode()).hexdigest(), body=body)
    return record, source_hosts(doc)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise Invalid("Review changed SAIL endpoint before following a redirect")


def fetch():
    request = urllib.request.Request(URL, headers={
        "User-Agent": "sing-box-ai/1 (+https://github.com/YouM1225-1/sing-box-ai)",
        "Accept": "application/sail+toml",
        "Cache-Control": "no-cache",
        "Accept-Encoding": "identity",
    })
    with urllib.request.build_opener(NoRedirect).open(request, timeout=15) as response:
        need(response.status == 200 and response.geturl() == URL, "Unexpected SAIL response")
        body = response.read(LIMIT + 1)
        received = int(time.time())
        size = response.headers.get("Content-Length")
        need(len(body) <= LIMIT and (size is None or int(size) == len(body)), "Oversized or truncated SAIL")
        age = int(response.headers.get("Age", "0"))
        need(age >= 0, "Invalid HTTP Age")
        if response.headers.get("Date"):
            date = timestamp(parsedate_to_datetime(response.headers["Date"]))
            age = max(age, received - date)
        return parse(body.decode("utf-8"), received, age)


def cached(path):
    item = load(path, limit=LIMIT * 6 + 2048)
    need(isinstance(item, dict), "Invalid Claude-Agent cache")
    record, hosts = parse(item.get("body"), item.get("received_at"), item.get("http_age"))
    need(record == item and record["received_at"] <= time.time(), "Inconsistent Claude-Agent cache")
    return record, hosts


def refresh(path):
    import fcntl

    path.parent.mkdir(parents=True, exist_ok=True)
    with local_path(path.parent, "refresh.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        previous = cached(path) if path.exists() else None
        if previous:
            old, old_hosts = previous
            if time.time() < min(old["expires_at"], old["received_at"] + MIN_REFRESH):
                return old, old_hosts
        record, hosts = fetch()
        if previous:
            need(record["modified"] > old["modified"] or
                 (record["modified"] == old["modified"] and hosts == old_hosts),
                 "SAIL rolled back or addresses changed without a new revision")
        need(record["received_at"] <= time.time() < record["expires_at"], "Expired Claude-Agent response")
        write_json(path, record)
        return record, hosts


def export(path, binary=False):
    record, hosts = cached(path)
    need(time.time() < record["expires_at"], "Expired Claude-Agent cache, run refresh")
    rule = {"version": 2, "rules": [{"source_ip_cidr": hosts}]}
    if binary:
        tool, _ = compiler()
        with tempfile.TemporaryDirectory() as directory:
            source, target, decoded = (Path(directory) / name for name in ("source.json", "agent.srs", "decoded.json"))
            write_json(source, rule)
            run([tool, "rule-set", "compile", "--output", target, source])
            run([tool, "rule-set", "decompile", "--output", decoded, target])
            payload = target.read_bytes()
            need(payload[:4] == b"SRS\x02" and semantic_key(load(decoded)) == semantic_key(rule),
                 "Unexpected Claude-Agent SRS")
    else:
        payload = (json.dumps(rule, indent=2) + "\n").encode()
    need(cached(path)[0] == record, "Claude-Agent cache changed during export, retry")
    need(time.time() < record["expires_at"], "Claude-Agent cache expired during export")
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("refresh", help="update the isolated local cache over HTTPS")
    commands.add_parser("export", help="write a fresh rule to stdout").add_argument("--srs", action="store_true")
    args = parser.parse_args()
    try:
        need(tomllib is not None, "Use Python 3.11+ for Claude-Agent SAIL")
        path = local_path(ROOT, "build/claude-agent/cache.json")
        if args.command == "refresh":
            record, hosts = refresh(path)
            print(json.dumps({**{k: v for k, v in record.items() if k != "body"}, "ipv4_hosts": len(hosts)}))
        else:
            need(not args.srs or not sys.stdout.isatty(), "Redirect binary SRS output to a file or pipe")
            sys.stdout.buffer.write(export(path, args.srs))
    except (OSError, ValueError, http.client.HTTPException) as exc:
        parser.exit(1, f"Claude-Agent: {exc}\n")


if __name__ == "__main__":
    main()
