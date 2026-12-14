"""从同批目的规则派生 UniFi 文本；不联网、不部署、不授予发布资格。"""
import argparse
import hashlib
import ipaddress
import json
import re
from pathlib import Path

from common import (
    ARTIFACTS,
    ROOT,
    load,
    local_path,
    need,
    normalize,
    output_path,
    sha,
    source_document,
)

EXPORT_VERSION = 2
NAMES = ("domains.txt", "ipv4.txt", "ipv6.txt", "manifest.json")


def render(batch, manifest):
    batch = Path(batch)
    # v1 archives predate this marker. Reconstruct their exports byte-for-byte.
    version = manifest.get("unifi_export_version", 1)
    need(type(version) is int and version in (1, EXPORT_VERSION), "Unsupported UniFi export version")
    domains, networks, mappings, omitted, sources = set(), set(), [], [], {}
    artifacts = manifest.get("artifacts", [])
    for name in ("openai", "anthropic"):
        records = [a for a in artifacts if a.get("path") == name + ".srs"]
        need(len(records) == 1, "Missing/duplicate destination artifact")
        record = records[0]
        need(record.get("direction") == "destination" and record.get("source_path") == name + ".json", "UniFi requires destination artifacts")
        for filename, digest in ((name + ".json", record.get("source_sha256")), (name + ".srs", record.get("sha256"))):
            need(sha(local_path(batch, filename)) == digest, "UniFi source hash mismatch")
            sources[filename] = digest
        doc = load(batch / (name + ".json"))
        need(isinstance(doc, dict) and set(doc) == {"version", "rules"} and doc["version"] == 2, "Unknown UniFi source document")
        need(isinstance(doc["rules"], list) and len(doc["rules"]) == 1, "UniFi requires one default rule")
        rule = doc["rules"][0]
        need(isinstance(rule, dict) and rule and set(rule) <= {"domain", "domain_suffix", "domain_regex", "domain_keyword", "ip_cidr"}, "Unknown/source-only UniFi field")
        if version == 2:
            rows = manifest.get("provenance", {}).get(name)
            need(isinstance(rows, list) and rows and all(r.get("direction") == "destination" for r in rows),
                 "Missing or non-destination UniFi provenance")
            need(source_document(rows) == doc, "UniFi provenance differs from destination JSON")
            # Keyword minimization in the SRS drops explicit names (e.g. claude.ai).
            # Recover only finite, selected domain rules. Never guess from a keyword.
            rule = rule.copy()
            for kind in ("domain", "domain_suffix"):
                values = sorted({r["value"] for r in rows if r["type"] == kind})
                if values:
                    rule[kind] = values
        for kind, values in sorted(rule.items()):
            need(isinstance(values, list) and values and all(isinstance(v, str) and v for v in values), "Invalid UniFi source values")
            for value in sorted(set(values)):
                entry = {"artifact": name, "type": kind, "value": value}
                if kind in {"domain_regex", "domain_keyword"}:
                    omitted.append(entry)
                elif kind == "ip_cidr":
                    network = ipaddress.ip_network(value, strict=True)
                    need(network.is_global and not network.is_multicast and network.prefixlen, "Non-global UniFi destination")
                    networks.add(network)
                else:
                    host = value[1:] if kind == "domain_suffix" and value.startswith(".") else value
                    need(len(host) <= 253 and re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?", host), "Invalid UniFi domain")
                    need("." in host and all(0 < len(label) <= 63 and not label.startswith("-") and not label.endswith("-") for label in host.split(".")), "Invalid UniFi label")
                    need(normalize(kind, value) == value, "Noncanonical UniFi domain")
                    domains.add(host)
                    mappings.append(dict(entry, output=host))
    lines = {"domains.txt": sorted(domains)}
    for family in (4, 6):
        ordered = sorted((n for n in networks if n.version == family), key=lambda n: (int(n.network_address), n.prefixlen))
        lines[f"ipv{family}.txt"] = [str(n.network_address) if n.prefixlen == n.max_prefixlen else str(n) for n in ordered]
    # 空表不能作为有效阻断清单发布；新地址族无内容时须单独审阅契约。
    need(all(lines.values()), "Empty UniFi export")
    payloads = {name: ("\n".join(values) + "\n").encode("utf-8") for name, values in lines.items()}
    metadata = {
        "schema": 1, "export_version": version,
        "source_project_version": manifest["project_version"],
        "source_build_mode": manifest["build_mode"], "source_artifacts": sources,
        "files": {name: {"entries": len(lines[name]), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()} for name, data in payloads.items()},
        "domain_mappings": mappings, "omitted": omitted,
        "excluded_source_artifact": "anthropic-ip.srs",
        "limitations": [
            "域名文本不能保留 exact、suffix、regex、keyword 的完整匹配语义。",
            "suffix 前导点去除；可能扩大 apex 范围；regex/keyword 明列为未导出。",
            "保留目的规则的共享依赖与宽网段；不是纯官方最窄 IP 集合。",
            "静态导入需要手动同步；外部列表是否自动更新须在目标环境验证。",
            "生成、发布或控制器接受不代表实际阻断、DNS、IPv6、防绕过或重启验收。",
        ],
    }
    if version == 2:
        metadata["domain_source"] = "Selected destination provenance verified against the canonical JSON"
        metadata["limitations"].append("精确域名导入后可能连同子域一起生效。")
    payloads["manifest.json"] = (json.dumps(metadata, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")
    return payloads


def write_exports(batch, manifest, output):
    payloads = render(batch, manifest)
    digest = manifest.get("unifi_export_sha256")
    if digest is not None:
        need(hashlib.sha256(payloads["manifest.json"]).hexdigest() == digest, "UniFi export digest mismatch")
    output = Path(output)
    need(not output.exists(), "UniFi output exists; choose a new directory")
    output.mkdir(parents=True)
    for name, data in payloads.items():
        (output / name).write_bytes(data)


def check_exports(batch, manifest, output):
    output = Path(output)
    expected = render(batch, manifest)
    need(output.is_dir() and not output.is_symlink() and {p.name for p in output.iterdir()} == set(NAMES), "Missing/extra UniFi export files")
    for name, data in expected.items():
        path = local_path(output, name)
        need(path.is_file() and path.read_bytes() == data, "Stale/tampered UniFi export: " + name)


def check_current(root=ROOT, output=None):
    version = (root / "VERSION").read_text().strip()
    need(re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version), "Invalid release version")
    batch = local_path(root, "artifacts/v" + version)
    manifest = load(batch / "manifest.json")
    need(manifest["project_version"] == version and manifest["build_mode"] == "release", "UniFi requires current release")
    validation = manifest.get("validation") or {}
    approval = manifest.get("publication_approval") or {}
    review = load(root / "sources/release-review.json")
    need(validation.get("failures") == 0 and validation.get("cases", 0) > 0 and
         validation.get("clean_rebuild_equal") is True and validation.get("baseline_complete") is True and
         sha(local_path(batch, "matches.jsonl")) == validation.get("native_result_sha256"), "Unvalidated source release")
    need(approval.get("scope") == review.get("scope") == "artifact-publication" and
         approval.get("project_version") == review.get("project_version") == version and
         review.get("status") == "approved", "Invalid release approval")
    for field in ("operator_authorization", "semantic_diff_review"):
        ref = review[field]
        need(approval.get(field) == ref and sha(local_path(root, ref["path"])) == ref["sha256"],
             f"Invalid approval binding: {field}")
    if "unifi_export_version" in manifest or "unifi_export_sha256" in review:
        need(manifest.get("unifi_export_version") == EXPORT_VERSION and
             manifest["unifi_export_sha256"] == review.get("unifi_export_sha256"), "UniFi release approval mismatch")
        need(sha(local_path(batch, "cases.json")) == validation.get("cases_sha256"), "Archived test cases mismatch")
    artifacts = manifest["artifacts"]
    hashes = {a["path"]: a["sha256"] for a in artifacts}
    need(len(artifacts) == len(ARTIFACTS) and set(hashes) == {name + ".srs" for name in ARTIFACTS}
         and approval.get("artifacts") == review.get("artifacts") == hashes, "Release artifact list mismatch")
    for artifact in artifacts:
        filename = artifact["path"]
        source = Path(filename).stem + ".json"
        direction = "source" if filename == "anthropic-ip.srs" else "destination"
        need(artifact.get("direction") == direction and artifact.get("source_path") == source
             and sha(local_path(batch, source)) == artifact.get("source_sha256"), "Release JSON or direction mismatch")
        need(sha(local_path(root, "dist/" + filename)) == sha(local_path(batch, filename)) == hashes[filename],
             "Current SRS or archive differs from approved bytes")
    check_exports(batch, manifest, batch / "unifi")
    need(sha(batch / "unifi/manifest.json") == manifest.get("unifi_export_sha256"), "Archived UniFi digest mismatch")
    check_exports(batch, manifest, output if output is not None else root / "dist/unifi")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--check-current", action="store_true")
    args = parser.parse_args()
    if args.check_current:
        need(args.batch is None, "Choose check-current or export")
        check_current(output=args.output)
    else:
        need(args.batch is not None and args.output is not None, "Specify batch and output")
        write_exports(args.batch, load(args.batch / "manifest.json"), output_path(args.output))
    print("UniFi export check passed")


if __name__ == "__main__":
    main()
