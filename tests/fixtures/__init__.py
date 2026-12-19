"""Pinned inputs for historical release assertions, independent of new supplements."""
import json
import shutil
from pathlib import Path

import yaml

FIXTURES = Path(__file__).parent
REPOSITORY = FIXTURES.parents[1]


def restore_v0_1_18_supplements(root):
    """Recreate the exact bytes bound by the v0.1.18 exception, offline."""
    shutil.copyfile(FIXTURES / "anthropic-v0.1.18.yaml", root / "sources/anthropic.yaml")
    prefix = json.loads((FIXTURES / "official-ip-v0.1.11.json").read_text())["files"]["sources/openai.yaml"]
    rows = yaml.safe_load(prefix)
    existing = {row["value"] for row in rows}
    template = next(row for row in rows if row.get("features") == ["chatgpt-voice"])
    voice = json.loads((REPOSITORY / "docs/evidence/release-v0.1.12/chatgpt-voice.json").read_text())
    with (root / "sources/openai.yaml").open("w") as stream:
        stream.write(prefix)
        for item in voice["prefixes"]:
            ip = item["ipv4Prefix"]
            if ip not in existing:
                stream.write(yaml.safe_dump([dict(template, value=ip)], sort_keys=False))


def restore_official_ips_v011(root):
    """Keep historical assertions bound to their original IP snapshots."""
    snapshot = json.loads(Path(__file__).with_name("official-ip-v0.1.11.json").read_text())
    for relative, content in snapshot["files"].items():
        (root / relative).write_text(content)
    path = root / "sources/upstreams.yaml"
    registry = yaml.safe_load(path.read_text())
    previous = {row["id"]: row for row in snapshot["archives"]}
    # New mandatory hosts and the Intercom tenant must not leak into older deltas.
    historical = json.loads((REPOSITORY / "artifacts/v0.1.18/manifest.json").read_text())
    for row in historical["upstreams"]:
        if row["id"].removesuffix("-source") in {"claude-code", "claude-desktop", "claude-support"}:
            previous[row["id"]] = row
            relative = Path(row["path"]).relative_to("sources/official")
            shutil.copyfile(FIXTURES / "v0.1.18" / relative, root / row["path"])
    policy_path = root / "sources/policy.yaml"
    policy = yaml.safe_load(policy_path.read_text())
    # Keep pending observations made after those historical releases out of their date checks.
    discovery = json.loads((REPOSITORY / "docs/evidence/release-v0.1.19/after.json").read_text())
    entries = [{k: v for k, v in row.items() if k not in ("upstream", "classification", "selected")}
               for row in discovery["discovery"] if row.get("review_status") == "pending"]
    (root / "sources/discovery/pending.yaml").write_text(json.dumps({"schema": 1, "entries": entries}))
    policy["enabled_optional"] = historical["enabled_optional"]
    policy["features"] = historical["features"]
    policy_path.write_text(yaml.safe_dump(policy, sort_keys=False))
    registry["archives"] = [previous.get(row["id"], row) for row in registry["archives"]
                            if row["id"] not in {"claude-duet", "claude-duet-source", "claude-agent-sail-20261219"}]
    path.write_text(yaml.safe_dump(registry, sort_keys=False))


def restore_anthropic_v018(root):
    restore_official_ips_v011(root)
    shutil.copyfile(Path(__file__).with_name("anthropic-v0.1.8.yaml"), root / "sources/anthropic.yaml")
    path = root / "sources/upstreams.yaml"
    registry = yaml.safe_load(path.read_text())
    registry["archives"] = [r for r in registry["archives"] if r["id"] not in {"claude-identity", "claude-identity-source"}]
    path.write_text(yaml.safe_dump(registry, sort_keys=False))


def restore_anthropic_v019(root):
    restore_official_ips_v011(root)
    shutil.copyfile(Path(__file__).with_name("anthropic-v0.1.9.yaml"), root / "sources/anthropic.yaml")
