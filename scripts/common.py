"""Shared offline checks. Network access stays in the explicit fetch commands."""
from __future__ import annotations

import datetime as dt
import hashlib
import ipaddress
import json
import os
import re
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ("openai", "anthropic", "anthropic-ip")
TYPES = {"domain", "domain_suffix", "domain_keyword", "domain_regex", "ip_cidr", "source_ip_cidr"}
STATUSES = {"required", "feature-required", "optional", "compatibility", "compatibility-critical", "user-requested"}
COMMON_FIELDS = {"value", "type", "product", "direction", "status", "shared_dependency", "sources", "reason", "features"}
REVIEW_FIELDS = {"review_status", "evidence", "first_seen", "last_verified", "review_after"}
FORBIDDEN = {"amazonaws.com", "api.aws", "cloudflare.com", "cloudflare.net", "azure.com", "azureedge.net", "windows.net", "googleapis.com", "githubusercontent.com", "blob.core.windows.net", "webpubsub.azure.com", "googlesource.com", "imgix.net", "livekit.cloud", "b-cdn.net"}
OLD_IPS = ("34.162.46.92", "34.162.102.82", "34.162.136.91", "34.162.142.92", "34.162.183.95")


class Invalid(ValueError):
    pass


def need(condition, message):
    if not condition:
        raise Invalid(message)


class UniqueLoader(getattr(yaml, "CSafeLoader", yaml.SafeLoader)):
    def construct_mapping(self, node, deep=False):
        keys = [self.construct_object(k, deep=deep) for k, _ in node.value]
        need(all(isinstance(k, str) for k in keys), "YAML keys must be strings")
        need(len(set(keys)) == len(keys), "Duplicate YAML key")
        return super().construct_mapping(node, deep)


def unique_object(pairs):
    obj = dict(pairs)
    need(len(obj) == len(pairs), "Duplicate JSON key")
    return obj


def invalid_constant(value):
    raise Invalid(f"Non-finite JSON value: {value}")


def load(path, *, limit=2_000_000):
    path = Path(path)
    need(path.is_file() and not path.is_symlink() and path.stat().st_size <= limit, f"Missing/oversize/linked input: {path}")
    with path.open(encoding="utf-8") as f:
        if path.suffix == ".json":
            try:
                return json.load(f, object_pairs_hook=unique_object, parse_constant=invalid_constant)
            except json.JSONDecodeError as exc:
                raise Invalid(f"Invalid JSON: {path}: {exc}") from exc
        return yaml.load(f, Loader=UniqueLoader)


def write_json(path, value):
    data = json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2) + "\n"
    write_text_atomic(path, data)


def write_text_atomic(path, data):
    path = Path(path)
    need(not path.is_symlink(), f"Refusing to overwrite symlink: {path}")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        try:
            tmp.write(data.encode("utf-8"))
            tmp.close()
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def output_path(path, root=ROOT):
    """Batch commands may not modify their inputs, published output or archives."""
    path = Path(path)
    need(not path.is_symlink(), "Symlink output is not allowed")
    path = path.resolve()
    root = root.resolve()
    if path.is_relative_to(root):
        parts = path.relative_to(root).parts
        need(parts and parts[0].lower() not in {
            "sources", "scripts", "tests", "dist", "artifacts", "docs", ".git", ".tools",
            "tools.lock.json", "requirements.txt", "version",
        }, f"Protected output path: {path}")
    return path


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def local_path(root, value):
    need(isinstance(value, str) and value and not Path(value).is_absolute(), "Expected a repository-relative path")
    path = root / value
    need(".." not in Path(value).parts and path.resolve() == root.resolve() / value, f"Path escapes repository or follows a symlink: {value}")
    return path.resolve()


def date(value):
    need(isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value), "Dates must be quoted YYYY-MM-DD strings")
    try:
        return dt.date.fromisoformat(value)
    except ValueError as e:
        raise Invalid(str(e)) from e


def today():
    return dt.datetime.now(dt.timezone.utc).date()


@lru_cache(maxsize=8192)
def network_for(value):
    try:
        return ipaddress.ip_network(value)
    except ValueError as exc:
        raise Invalid(str(exc)) from exc


def normalize(typ, value):
    need(isinstance(value, str) and value and value == value.strip(), "Empty or whitespace-padded value")
    if typ == "domain_keyword":
        need(re.fullmatch(r"[A-Za-z0-9-]+", value), "Invalid literal domain keyword")
        return value.lower()
    if typ in {"ip_cidr", "source_ip_cidr"}:
        net = network_for(value)
        need(net.prefixlen != 0, "Default-route CIDR is forbidden")
        return str(net)
    if typ == "domain_regex":
        return value
    need(typ in {"domain", "domain_suffix"}, f"Unknown type: {typ}")
    dot = typ == "domain_suffix" and value.startswith(".")
    base = value[1:] if dot else value
    base = base.removesuffix(".").lower()
    try:
        base = base.encode("idna").decode("ascii")
    except UnicodeError as e:
        raise Invalid("Invalid IDNA domain") from e
    labels = base.split(".")
    need(1 < len(labels) and len(base) <= 253, f"Invalid domain: {value}")
    need(all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", s) for s in labels), f"Invalid domain: {value}")
    try:
        ipaddress.ip_address(base)
    except ValueError:
        pass
    else:
        raise Invalid("IP literal in domain field")
    return ("." if dot else "") + base


def public_suffix(domain, psl):
    """PSL exact/wildcard/exception rules, including private suffixes."""
    labels = domain.split(".")
    best = labels[-1]
    for i in range(len(labels)):
        tail = ".".join(labels[i:])
        if "!" + tail in psl:
            return ".".join(labels[i + 1:])
        if tail in psl:
            best = tail if len(tail) > len(best) else best
        if i and "*." + tail in psl:
            wildcard = ".".join(labels[i - 1:])
            best = wildcard if len(wildcard) > len(best) else best
    return best


def input_files(root):
    paths = [root / "VERSION", root / "tools.lock.json", root / "requirements.txt"]
    for folder in ("sources", "scripts", "tests"):
        paths += [p for p in (root / folder).rglob("*") if p.is_file() and "__pycache__" not in p.parts and not p.name.endswith(".pyc")]
    return {str(p.relative_to(root)): sha(local_path(root, str(p.relative_to(root)))) for p in sorted(paths)}


def parse_dlc(text):
    """Parse the pinned provenance sidecar, never the production baseline."""
    result = []
    for number, original in enumerate(text.splitlines(), 1):
        line = original.split("#", 1)[0].strip()
        if not line:
            continue
        token, *attrs = line.split()
        need(all(a.startswith("@") and len(a) > 1 for a in attrs), f"Unknown DLC syntax at line {number}")
        prefix, sep, value = token.partition(":")
        if not sep:
            prefix, value = "domain", token
        need(prefix != "include" and not token.startswith("&"), f"DLC include/affiliation not implemented: line {number}")
        need(prefix in {"domain", "full", "regexp", "keyword"}, f"Unknown DLC prefix at line {number}")
        typ = {"domain": "domain_suffix", "full": "domain", "regexp": "domain_regex", "keyword": "domain_keyword"}[prefix]
        result.append({"type": typ, "value": value if typ == "domain_keyword" else normalize(typ, value), "attributes": attrs, "line": number})
    need(result, "Empty DLC input")
    return result


def covered(candidate, rows):
    """Exact, suffix, literal keyword and CIDR containment; no regex inference."""
    typ, value = candidate["type"], candidate["value"]
    for row in rows:
        if row["type"] == typ and row["value"] == value:
            return True
        if row["type"] == "domain_keyword" and typ in {"domain", "domain_suffix", "domain_keyword"} and row["value"] in value:
            return True
        if row["type"] == "domain_suffix" and typ in {"domain", "domain_suffix"}:
            parent, child = row["value"], value.lstrip(".")
            if parent.startswith("."):
                if child.endswith(parent) or typ == "domain_suffix" and value == parent:
                    return True
            elif child == parent or child.endswith("." + parent):
                return True
        if typ in {"ip_cidr", "source_ip_cidr"} and row["type"] == typ:
            child, parent = network_for(value), network_for(row["value"])
            if child.version == parent.version and child.subnet_of(parent):
                return True
    return False


def discovery_entries(root):
    path = root / "sources/discovery/pending.yaml"
    if not path.exists():
        return []
    document = load(path)
    need(isinstance(document, dict) and document.get("schema") == 1 and isinstance(document.get("entries"), list), "Invalid discovery registry")
    seen = set()
    for row in document["entries"]:
        need(isinstance(row, dict) and row.get("artifact") in ARTIFACTS, "Invalid discovery artifact")
        ident = f"{row['artifact']}:{row.get('type')}:{row.get('value')}"
        need(row.get("id") == ident and ident not in seen, "Invalid/duplicate discovery id")
        need(row.get("review_status") == "pending", "Discovery registry must contain pending candidates")
        seen.add(ident)
    return document["entries"]


def archives(root):
    document = load(root / "sources/upstreams.yaml")
    need(document.get("schema") == 1 and document.get("archives"), "Empty/unknown upstream registry")
    result = {}
    for item in document["archives"]:
        need(item["id"] not in result, "Duplicate upstream id")
        path = local_path(root, item["path"])
        need(path.is_file() and sha(path) == item["sha256"], f"Archive hash mismatch: {item['id']}")
        if "metadata_path" in item or "metadata_sha256" in item:
            metadata = local_path(root, item.get("metadata_path"))
            need(metadata.is_file() and sha(metadata) == item.get("metadata_sha256"), f"Archive metadata hash mismatch: {item['id']}")
        need(item["url"].startswith("https://"), "Upstream URL must be HTTPS")
        if item.get("commit"):
            need(re.fullmatch(r"[0-9a-f]{40}", item["commit"]), "Upstream commit must be full SHA")
            need(item["commit"] in item["url"], "Upstream URL is not pinned to commit")
        result[item["id"]] = item
    return result


def baseline_inputs(root, registry):
    """Read archived SRS bytes with the pinned native reader before adding rows."""
    binary, _ = compiler(root)
    rows, metadata = {}, {}
    commits = set()
    with tempfile.TemporaryDirectory(prefix="sing-box-ai-baseline-") as scratch:
        for artifact in ("openai", "anthropic"):
            item, sidecar = registry["geosite-" + artifact], registry["dlc-" + artifact]
            need(item["kind"] == "srs-baseline" and item.get("role") == "baseline" and item.get("artifact") == artifact, "SRS must be the declared product baseline")
            need(sidecar["kind"] == "dlc" and sidecar.get("role") == "crosscheck" and sidecar.get("artifact") == artifact, "DLC must be a provenance crosscheck")
            need(sidecar.get("commit") and sidecar["url"] == f"https://raw.githubusercontent.com/v2fly/domain-list-community/{sidecar['commit']}/data/{artifact}", "Unpinned DLC product")
            need(item.get("commit") and item["url"] == f"https://raw.githubusercontent.com/SagerNet/sing-geosite/{item['commit']}/geosite-{artifact}.srs", "Baseline must be pinned SagerNet product SRS")
            commits.add(item["commit"])
            source = local_path(root, item["path"])
            need(source.stat().st_size <= 2_000_000 and source.read_bytes()[:4] in (b"SRS\x01", b"SRS\x02"), "Unsupported baseline SRS version")
            decoded = Path(scratch) / (artifact + ".json")
            run([binary, "rule-set", "decompile", "--output", decoded, source])
            document = load(decoded)
            need(isinstance(document, dict) and document.get("version") in (1, 2), "Unreviewed upstream format version")
            version = document["version"]
            document["version"] = 2
            key = semantic_key(document)
            rule = document["rules"][0]
            need("source_ip_cidr" not in rule, "Product baseline must have destination direction")
            need("domain_keyword" not in rule, "Baseline keyword expansion requires an explicit user instruction")
            dlc = parse_dlc(local_path(root, sidecar["path"]).read_text())
            need(key == semantic_key(source_document(dlc)), "Pinned DLC and SRS baseline disagree")
            baseline = []
            for typ, values in sorted(rule.items()):
                for value in ([values] if isinstance(values, str) else values):
                    need(normalize(typ, value) == value, "Baseline normalization requires review")
                    need(typ not in {"domain", "domain_suffix"} or value.lstrip(".") not in FORBIDDEN, "Unacceptable shared parent in baseline")
                    baseline.append({"type": typ, "value": value, "direction": "destination", "origin": "baseline", "sources": [{"kind": "srs-baseline", "reference": item["id"]}], "dlc_provenance": [{"reference": sidecar["id"], **r} for r in dlc if covered(r, [{"type": typ, "value": value}])]})
            rows[artifact] = baseline
            metadata[artifact] = {"repo": "SagerNet/sing-geosite", "ref": item["commit"], "path": item["path"], "sha256": item["sha256"], "input_binary_version": version, "semantic_sha256": hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest(), "crosscheck": {"path": sidecar["path"], "sha256": sidecar["sha256"], "ref": sidecar["commit"], "equivalent": True}}
    need(len(commits) == 1, "Product baselines must come from the same SagerNet commit")
    need(registry["dlc-openai"]["commit"] == registry["dlc-anthropic"]["commit"], "DLC inputs must share a commit")
    return rows, metadata


def unchanged_release_exception(root, as_of):
    """One dated, version-bound permission to carry unchanged artifacts forward."""
    reference = load(root / "sources/policy.yaml").get("unchanged_release_exception")
    if reference is None or not (root / "VERSION").is_file():
        return None
    path = local_path(root, reference["path"])
    need(sha(path) == reference.get("sha256"), "Release exception hash mismatch")
    proof = load(path)
    if proof.get("project_version") != (root / "VERSION").read_text().strip() or proof.get("approved_on") != str(as_of):
        return None
    need(proof.get("schema") == 1 and proof.get("kind") == "operator-exception" and proof.get("scope") == "unchanged-artifact-publication", "Invalid release exception scope")
    need(proof.get("confirmed_by") == "maintainer" and proof.get("instruction"), "Release exception lacks user instruction")
    need(proof.get("runtime_validation") is False and proof.get("deployment_authorized") is False, "Release exception cannot claim runtime validation")
    need(set(proof.get("source_hashes", {})) == {"sources/anthropic.yaml", "sources/anthropic-ip.yaml"}, "Release exception source scope mismatch")
    for relative, digest in proof["source_hashes"].items():
        need(sha(local_path(root, relative)) == digest, "Release exception requires unchanged sources")
    need(set(proof.get("artifacts", {})) == {"anthropic.srs", "anthropic-ip.srs"} and all(re.fullmatch(r"[0-9a-f]{64}", h) for h in proof["artifacts"].values()), "Release exception artifact scope mismatch")
    need(isinstance(proof.get("entries"), list) and len(proof["entries"]) == 1, "Release exception entry scope mismatch")
    return {"reference": reference, "proof": proof}


def preserved_entry_release_exception(root, as_of):
    """A dated publication permission preserving expired entries and a bound delta."""
    reference = load(root / "sources/policy.yaml").get("preserved_entry_release_exception")
    if reference is None or not (root / "VERSION").is_file():
        return None
    path = local_path(root, reference["path"])
    need(sha(path) == reference.get("sha256"), "Preserved-entry exception hash mismatch")
    proof = load(path)
    if proof.get("project_version") != (root / "VERSION").read_text().strip() or proof.get("approved_on") != str(as_of):
        return None
    need(proof.get("schema") == 1 and proof.get("kind") == "operator-exception" and proof.get("scope") == "preserved-entry-publication", "Invalid preserved-entry exception scope")
    need(proof.get("confirmed_by") == "maintainer" and proof.get("instruction"), "Preserved-entry exception lacks instruction")
    need(proof.get("runtime_validation") is False and proof.get("deployment_authorized") is False, "Preserved-entry exception cannot claim runtime validation")
    for key in ("baseline_manifest", "baseline_source"):
        item = proof[key]
        need(sha(local_path(root, item["path"])) == item.get("sha256"), "Preserved-entry baseline hash mismatch")
    baseline = load(local_path(root, proof["baseline_manifest"]["path"]))
    need(baseline["inputs"]["sources/anthropic.yaml"] == proof["baseline_source"]["sha256"], "Preserved-entry source is not the published baseline")
    before = load(local_path(root, proof["baseline_source"]["path"]))
    after = load(root / "sources/anthropic.yaml")
    additions = proof.get("additions", [])
    entries = proof.get("entries", [])
    need(isinstance(additions, list) and additions and after == before + additions, "Preserved-entry exception allows only the bound additions")
    need(isinstance(entries, list) and entries and all(entry in before and entry in after for entry in entries), "Preserved-entry exception requires unchanged review metadata")
    need(set(proof.get("source_hashes", {})) == {f"sources/{a}.yaml" for a in ARTIFACTS}, "Preserved-entry source scope mismatch")
    for relative, digest in proof["source_hashes"].items():
        need(sha(local_path(root, relative)) == digest, "Preserved-entry source hash mismatch")
    need(set(proof.get("artifacts", {})) == {a + ".srs" for a in ARTIFACTS} and all(re.fullmatch(r"[0-9a-f]{64}", h) for h in proof["artifacts"].values()), "Preserved-entry artifact scope mismatch")
    return {"reference": reference, "proof": proof}


def review_entry(entry, mode, as_of, root):
    need(REVIEW_FIELDS <= entry.keys(), "Missing compatibility review fields")
    state = entry["review_status"]
    need(state in {"pending", "approved"}, "Unknown review_status")
    first = date(entry["first_seen"])
    need(first <= as_of, "Future first_seen")
    evidence = entry["evidence"]
    need(isinstance(evidence, list) and evidence, "Missing compatibility evidence")
    verified_products = {}
    for e in evidence:
        need(all(e.get(k) for k in ("kind", "reference", "observed_on", "conclusion", "product")), "Incomplete evidence")
        observed = date(e["observed_on"])
        need(first <= observed <= as_of, "Evidence date is outside review period")
        ref = local_path(root, e["reference"])
        need(ref.is_file(), "Evidence reference does not exist")
        if e["kind"] in {"runtime-validation", "user-confirmation"}:
            proof = load(ref)
            need(proof.get("result") == "passed" and proof.get("conclusion"), "Evidence does not attest success")
            need(proof.get("kind") == e["kind"], "Evidence kind mismatch")
            need(proof.get("observed_on") == e["observed_on"], "Evidence observation date mismatch")
            need(set(e["product"]) <= set(proof.get("products", [])), "Evidence product mismatch")
            need(proof.get("rule") == {"type": entry["type"], "value": entry["value"]}, "Evidence rule mismatch")
            if e["kind"] == "runtime-validation":
                need(all(proof.get(k) for k in ("environment", "client_version", "method", "verified_on")), "Runtime evidence lacks environment/version/method/date")
                need(date(proof["verified_on"]) == observed, "Runtime verification date does not match observation")
            else:
                need(proof.get("confirmed_by") == "maintainer" and proof.get("statement"), "Missing maintainer confirmation")
                anchors = load(root / "sources/policy.yaml").get("initial_confirmations", [])
                need(any(a.get("reference") == e["reference"] and a.get("sha256") == sha(ref) and a.get("approved_on") == e["observed_on"] for a in anchors), "User confirmation is not the pinned initial approval; renewal needs runtime validation")
                need(date(proof.get("verified_on")) == observed, "Initial confirmation date mismatch")
            verified_products.setdefault(observed, set()).update(e["product"])
    last, after = entry["last_verified"], entry["review_after"]
    need((last is None) == (after is None), "Partial review dates")
    if last is None:
        need(state == "pending", "Approved entry needs review dates")
    else:
        last, after = date(last), date(after)
        need(first <= last <= as_of and last < after <= last + dt.timedelta(days=30), "Invalid 30-day review window")
    if state == "approved":
        need(set(entry["product"]) <= verified_products.get(last, set()), "History alone cannot approve compatibility; need product-specific validation/confirmation at last_verified")
    if mode == "release":
        valid = state == "approved" and last is not None and as_of < after
        if not valid and state == "approved" and last is not None:
            exception = unchanged_release_exception(root, as_of)
            valid = exception is not None and entry in exception["proof"]["entries"]
        if not valid and state == "approved" and last is not None:
            exception = preserved_entry_release_exception(root, as_of)
            valid = exception is not None and entry in exception["proof"]["entries"]
        need(valid, f"Unapproved/expired compatibility: {entry['value']}")


def reviewed_network(entry, artifact, registry, root):
    """Permit an explicitly approved, observed Anthropic /48, not service validation."""
    need(artifact == "anthropic" and entry["type"] == "ip_cidr" and entry["direction"] == "destination" and entry["status"] == "compatibility", "Network coverage exception is destination Anthropic compatibility only")
    network = ipaddress.ip_network(entry["value"])
    need(network.version == 6 and network.prefixlen == 48, "Network coverage exception requires an exact IPv6 /48")
    proofs = [load(local_path(root, e["reference"])) for e in entry["evidence"] if e["kind"] == "user-confirmation" and e["observed_on"] == entry["last_verified"]]
    need(len(proofs) == 1, "Network coverage requires one current pinned user confirmation")
    proof = proofs[0]
    need(proof.get("scope") == "network-coverage" and proof.get("artifact") == artifact and proof.get("direction") == entry["direction"] and proof.get("rule") == {"type": entry["type"], "value": entry["value"]}, "Network confirmation scope/rule mismatch")
    need(proof.get("service_usage_verified") is False and proof.get("consumer_validation") is False, "Network coverage must not claim service or consumer validation")
    references = proof.get("network_evidence", {})
    expected = {
        "asn_registry": ("network-registry", "https://rdap.arin.net/registry/autnum/399358"),
        "allocation_registry": ("network-registry", "https://rdap.arin.net/registry/ip/2607:6bc0::"),
        "announced_prefixes": ("routing-observation", "https://stat.ripe.net/data/announced-prefixes/data.json?resource=AS399358"),
    }
    need(isinstance(references, dict) and set(references) == set(expected), "Network coverage lacks primary registry/routing references")
    snapshots = {}
    for role, (kind, url) in expected.items():
        item = registry.get(references[role], {})
        need(item.get("kind") == kind and item.get("url") == url and {"kind": kind, "reference": references[role]} in entry["sources"], "Network coverage primary source mismatch")
        snapshots[role] = load(local_path(root, item["path"]))
    asn, allocation, routing = (snapshots[key] for key in expected)
    need(asn.get("startAutnum") == asn.get("endAutnum") == 399358 and asn.get("name") == "ANTHROPIC", "Network coverage ASN ownership mismatch")
    for record in (asn, allocation):
        need(any(e.get("handle") == "AP-2440" and "registrant" in e.get("roles", []) for e in record.get("entities", [])), "Network coverage registrant mismatch")
    need(allocation.get("ipVersion") == "v6" and allocation.get("name") == "ANTHROPIC-V6" and allocation.get("startAddress") == "2607:6bc0::" and allocation.get("endAddress") == "2607:6bc0:ffff:ffff:ffff:ffff:ffff:ffff" and network.subnet_of(ipaddress.ip_network("2607:6bc0::/32")), "Network coverage allocation mismatch")
    data = routing.get("data", {})
    observed = date(entry["last_verified"])
    need(routing.get("status") == "ok" and routing.get("data_call_name") == "announced-prefixes" and data.get("resource") == "399358" and date(data.get("latest_time", "")[:10]) == observed, "Network routing snapshot ASN/date mismatch")
    need(any(row.get("prefix") == str(network) and any(date(t.get("starttime", "")[:10]) <= observed <= date(t.get("endtime", "")[:10]) for t in row.get("timelines", [])) for row in data.get("prefixes", [])), "Network coverage prefix was not announced on the approval date")
    return True


def requested_coverage(entry, artifact, registry, root, as_of):
    """Honor an explicit scope expansion without claiming service validation."""
    products = {"openai": ["openai-website-coverage"], "anthropic": ["claude-website-coverage"]}
    need(artifact in products and entry["direction"] == "destination" and entry["product"] == products[artifact], "Requested coverage scope mismatch")
    need(not (set(entry) & REVIEW_FIELDS) and not entry.get("features"), "Requested coverage is not a compatibility/runtime review")
    need(len(entry["sources"]) == 1 and entry["sources"][0]["kind"] == "user-instruction", "Requested coverage needs one pinned user instruction")
    item = registry[entry["sources"][0]["reference"]]
    proof = load(local_path(root, item["path"]))
    need(proof.get("schema") == 1 and proof.get("kind") == "user-instruction" and proof.get("scope") == "website-coverage", "Invalid coverage instruction")
    need(proof.get("confirmed_by") == "maintainer" and proof.get("statement") and date(proof.get("approved_on")) <= as_of, "Missing/future coverage instruction")
    need(proof.get("artifact") == artifact and proof.get("direction") == entry["direction"] and proof.get("products") == entry["product"] and proof.get("excluded") == ["ntp"], "Coverage instruction scope mismatch")
    need(proof.get("service_usage_verified") is False and proof.get("consumer_validation") is False, "Coverage instruction must not claim service or consumer validation")
    need(proof.get("website_url") == item["url"], "Coverage instruction website mismatch")
    need({"type": entry["type"], "value": entry["value"]} in proof.get("rules", []), "Rule is not in the pinned coverage instruction")
    need(entry["type"] == "ip_cidr" or entry["shared_dependency"], "Requested coverage shared dependency mismatch")


def check_fact_record(ident, facts, record):
    """Require endpoint evidence, including wildcard scope and IP direction."""
    values = {r["value"] for r in record["facts"]}
    for fact in facts:
        typ, value = fact["type"], fact["value"]
        if typ == "domain":
            supported = value in values or "wss://" + value in values or "wss://" + value + "/" in values
        elif typ == "domain_suffix":
            if value.startswith("."):
                supported = "*" + value in values
            elif ident == "claude-identity":
                supported = value == "withpersona.com" and value in values
            else:
                supported = {value, "*." + value} <= values
        elif typ == "domain_regex":
            supported = value == r"^[^.]+-review\.googlesource\.com$" and "*-review.googlesource.com" in values
        else:
            scope = {"ip_cidr": "Inbound IP addresses", "source_ip_cidr": "Outbound IP addresses"}.get(typ)
            supported = scope and any(r["value"] == value and r.get("scope") == scope for r in record["facts"])
        need(supported, f"Official fact missing from source record: {ident} {value}")


def voice_prefixes(voice):
    need(isinstance(voice, dict) and set(voice) == {"creationTime", "prefixes"} and
         isinstance(voice["prefixes"], list) and voice["prefixes"], "Invalid/empty Voice JSON")
    try:
        created = dt.datetime.fromisoformat(voice["creationTime"].replace("Z", "+00:00"))
    except (ValueError, TypeError, AttributeError) as exc:
        raise Invalid("Invalid Voice creationTime") from exc
    need(created.tzinfo is not None, "Missing Voice time zone")
    values = set()
    for prefix in voice["prefixes"]:
        need(isinstance(prefix, dict) and set(prefix) in ({"ipv4Prefix"}, {"ipv6Prefix"}), "Unknown Voice JSON prefix field")
        key, value = next(iter(prefix.items()))
        need(isinstance(value, str), "Invalid Voice IP")
        net = network_for(value)
        need(net.version == (4 if key == "ipv4Prefix" else 6), "Voice IP family mismatch")
        need(str(net) == value and net.is_global and not net.is_multicast and net.prefixlen == net.max_prefixlen,
             f"Voice requires a global host prefix; review scope change: {value}")
        need(value not in values, f"Duplicate Voice prefix: {value}")
        values.add(value)
    return sorted(values)


def canonical(root=ROOT, mode="candidate", as_of=None):
    need(mode in {"candidate", "release"}, "Unknown build mode")
    policy = load(root / "sources/policy.yaml")
    as_of = as_of or date(policy["review_as_of"])
    need(policy.get("schema") == 1 and policy.get("features"), "Invalid policy")
    enabled = policy["enabled_optional"]
    need(isinstance(enabled, list) and len(enabled) == len(set(enabled)), "Invalid optional selection")
    pending = discovery_entries(root)
    chosen = policy.get("selected_pending", [])
    need(isinstance(chosen, list) and len(chosen) == len(set(chosen)) and set(chosen) <= {r["id"] for r in pending}, "Invalid pending selection")
    need(mode != "release" or not chosen, "Selected pending candidates cannot be released")
    registry = archives(root)
    baselines, baseline_info = baseline_inputs(root, registry)
    policy = {**policy, "baseline_inputs": baseline_info}
    facts, indexed_facts = {}, {}
    for ident, item in registry.items():
        if item["kind"] == "official":
            doc = load(local_path(root, item["path"]))
            need(doc.get("schema") == 1 and doc.get("id") == ident and doc.get("facts") and doc.get("url") == item["url"], "Invalid official snapshot")
            raw = registry.get(doc.get("raw_reference"), {})
            need(raw.get("sha256") and doc.get("raw_sha256") == raw["sha256"] and doc.get("locators"), "Official facts lack archived source provenance")
            if ident == "openai-voice":
                need(raw.get("id") == "voice-raw" and raw.get("kind") == "voice-json", "Voice provenance must reference the original JSON")
            else:
                need(raw.get("kind") == "official-source-record" and raw.get("id") == ident + "-source", "Official provenance must reference its own archived source record")
                record = load(local_path(root, raw["path"]))
                need(record.get("schema") == 1 and record.get("id") == raw["id"] and record.get("kind") == raw["kind"] and record.get("url") == raw["url"], "Source record identity mismatch")
                response_hash = record.get("original_response", {}).get("sha256", "")
                need(re.fullmatch(r"[0-9a-f]{64}", response_hash) and response_hash == doc.get("original_response_sha256") == raw.get("original_response_sha256"), "Original response provenance mismatch")
                need(record.get("retrieved_at") and record.get("extraction_method") and record.get("facts") and all(r.get("value") and r.get("locator") for r in record["facts"]), "Source record lacks retrieval/fact locators")
                check_fact_record(ident, doc["facts"], record)
            need(item.get("raw_reference") == doc.get("raw_reference"), "Official registry raw reference mismatch")
            for fact in doc["facts"]:
                product = fact["artifact"]
                typ = fact["type"]
                need(product in ARTIFACTS and (typ == "source_ip_cidr") == (product == "anthropic-ip")
                     and fact["direction"] == ("source" if product == "anthropic-ip" else "destination"),
                     "Official fact direction mismatch")
                need(fact["status"] in {"required", "feature-required", "optional"}, "Invalid official fact status")
                key = (ident, product, typ, normalize(typ, fact["value"]))
                need(key not in indexed_facts, "Duplicate official fact")
                indexed_facts[key] = fact
            facts[ident] = doc["facts"]
    psl, icann_psl = set(), set()
    private_section = False
    for line in local_path(root, registry["psl"]["path"]).read_text().splitlines():
        if line == "// ===BEGIN PRIVATE DOMAINS===":
            private_section = True
        if line and not line.startswith("//"):
            marker = "!" if line.startswith("!") else "*." if line.startswith("*.") else ""
            body = line[len(marker):].encode("idna").decode("ascii")
            psl.add(marker + body)
            if not private_section:
                icann_psl.add(marker + body)
    result, normalization = {}, []
    optional_seen = set()
    for artifact in ARTIFACTS:
        rows = load(root / f"sources/{artifact}.yaml")
        need(isinstance(rows, list), f"Invalid supplements: {artifact}")
        need(all(isinstance(r, dict) and r.get("review_status") != "pending" for r in rows), "Pending candidates belong in the discovery registry")
        entries = [(r, True) for r in rows]
        entries += [({k: v for k, v in r.items() if k not in {"id", "artifact"}}, r["id"] in chosen) for r in pending if r["artifact"] == artifact]
        selected = list(baselines.get(artifact, []))
        for row in selected:
            if row["type"] in {"domain", "domain_suffix"}:
                host = row["value"].lstrip(".")
                need(public_suffix(host, icann_psl) != host, f"Public suffix in baseline: {host}")
                if public_suffix(host, psl) == host:
                    exceptions = policy.get("baseline_private_suffixes", {}).get(artifact, [])
                    need(host in exceptions, f"Unreviewed private suffix in baseline: {host}")
            elif row["type"] == "domain_regex":
                need(row["value"] in policy.get("baseline_regex", {}).get(artifact, []), "Unreviewed baseline regex")
        for row in pending:
            if row["artifact"] == artifact:
                need(not covered(row, selected), f"Baseline incorporates pending scope: {row['value']}")
        for entry, include in entries:
            need(isinstance(entry, dict) and COMMON_FIELDS - {"features"} <= entry.keys(), "Missing canonical fields")
            need(set(entry) <= COMMON_FIELDS | REVIEW_FIELDS, "Unknown canonical field")
            typ, status = entry["type"], entry["status"]
            need(typ in TYPES and status in STATUSES, "Unknown type/status")
            need(typ != "domain_keyword" or status == "user-requested", "Keyword expansion needs an explicit user instruction")
            direction = "source" if artifact == "anthropic-ip" else "destination"
            need(entry["direction"] == direction, f"Wrong direction: {artifact}")
            need((typ == "source_ip_cidr") == (artifact == "anthropic-ip"), "Source/destination type mismatch")
            need(isinstance(entry["shared_dependency"], bool), "shared_dependency must be boolean")
            need(isinstance(entry["product"], list) and entry["product"] and all(isinstance(p, str) and p for p in entry["product"]), "Missing product")
            need(isinstance(entry["reason"], str) and entry["reason"], "Missing reason")
            value = normalize(typ, entry["value"])
            if value != entry["value"]:
                normalization.append({"artifact": artifact, "type": typ, "input": entry["value"], "normalized": value})
            if typ in {"domain", "domain_suffix"}:
                domain = value.lstrip(".")
                need(domain not in FORBIDDEN and public_suffix(domain, icann_psl) != domain, f"Public/shared parent is forbidden: {value}")
                if public_suffix(domain, psl) == domain:
                    # Private PSL boundaries also contain official Claude product scopes.
                    exception = policy.get("official_private_suffix_exceptions", {}).get(value)
                    need(exception and status in {"required", "feature-required"} and any(s.get("kind") == "official" and s.get("reference") == exception for s in entry["sources"]), f"Unreviewed private suffix: {value}")
            if typ == "domain_regex":
                need(value in policy["approved_regex"], "Regex is not in reviewed expression allowlist")
            need(isinstance(entry["sources"], list) and entry["sources"], "Missing provenance")
            official_matches = []
            for source in entry["sources"]:
                ref = source.get("reference")
                need(ref in registry and source.get("kind") == registry[ref]["kind"], "Unknown/mismatched provenance")
                need(source["kind"] != "sail-snapshot", "Historical SAIL snapshots cannot supply static rules")
                if source["kind"] == "official" and status in {"required", "feature-required", "optional"}:
                    fact = indexed_facts.get((ref, artifact, typ, value))
                    need(fact is not None, f"No matching official fact: {value}")
                    official_matches.append(fact)
            if status in {"required", "feature-required", "optional"}:
                need(any(f["status"] == status and set(entry["product"]) <= set(f["product"]) and f["shared_dependency"] == entry["shared_dependency"] and set(f.get("features", [])) == set(entry.get("features", [])) for f in official_matches), f"No matching official fact: {value}")
            elif status == "user-requested":
                requested_coverage(entry, artifact, registry, root, as_of)
            else:
                review_entry(entry, mode if include else "candidate", as_of, root)
                need(typ in {"domain", "domain_regex"} or typ == "domain_suffix" and entry["review_status"] == "pending" or typ == "ip_cidr" and reviewed_network(entry, artifact, registry, root), "Non-official CIDR/suffix expansion requires a reviewed official fact or exact network approval")
            if status == "feature-required":
                need(entry.get("features") and set(entry["features"]) <= set(policy["features"]), "Feature dependency not enabled")
            if status == "optional":
                optional_seen.add(value)
                if value not in enabled:
                    continue
            if include:
                selected.append({**entry, "value": value, "origin": "supplement"})
        need(selected, f"Empty selected rules: {artifact}")
        result[artifact] = selected
    need(set(enabled) <= optional_seen, "Unknown optional selection")
    # A mandatory fact may be supplied by the full SRS or by an approved supplement.
    for ident, rows in facts.items():
        if ident == "openai-voice":
            continue  # Exact three-way comparison below, without subnet inference.
        for fact in rows:
            if fact["status"] in {"required", "feature-required"}:
                value = {"type": fact["type"], "value": normalize(fact["type"], fact["value"])}
                eligible = [r for r in result[fact["artifact"]] if r["origin"] == "baseline" or set(fact["product"]) <= set(r["product"])]
                need(covered(value, eligible), f"Missing official baseline: {fact['value']}")
    raw = registry["voice-raw"]
    path = local_path(root, raw["path"])
    metadata = load(local_path(root, raw["metadata_path"]))
    need(metadata.get("url") == raw["url"] == "https://openai.com/chatgpt-voice.json"
         and metadata.get("status") == 200 and metadata.get("size") == path.stat().st_size
         and metadata.get("sha256") == raw["sha256"], "Voice metadata does not describe raw response")
    voice_values = voice_prefixes(load(path))
    need(all(f["type"] == "ip_cidr" and f["artifact"] == "openai" and f["status"] == "feature-required"
             and f["features"] == ["chatgpt-voice"] for f in facts["openai-voice"]), "Invalid Voice fact scope")
    actual_voice = [r["value"] for r in result["openai"] if r["type"] == "ip_cidr" and "chatgpt-voice" in r.get("features", [])]
    need(sorted(actual_voice) == voice_values == sorted(f["value"] for f in facts["openai-voice"]), "Voice JSON, facts and canonical differ")
    return result, policy, normalization


def source_document(rows):
    rule = {}
    unique = [{"type": typ, "value": value} for typ, value in sorted({(r["type"], r["value"]) for r in rows})]
    hosts = [r for r in unique if r["type"] not in {"ip_cidr", "source_ip_cidr"}]
    for row in hosts:
        if covered(row, [other for other in hosts if other != row]):
            continue
        rule.setdefault(row["type"], set()).add(row["value"])
    # Discard contained ranges only. Adjacent Voice hosts must stay explicit.
    for typ in ("ip_cidr", "source_ip_cidr"):
        nets = {network_for(r["value"]) for r in unique if r["type"] == typ}
        lengths = {(net.version, net.prefixlen) for net in nets}
        for net in nets:
            if not any(net.supernet(new_prefix=length) in nets for family, length in lengths
                       if family == net.version and length < net.prefixlen):
                rule.setdefault(typ, set()).add(str(net))
    return {"version": 2, "rules": [{k: sorted(v) for k, v in sorted(rule.items())}]}


def semantic_key(document):
    need(isinstance(document, dict) and set(document) == {"version", "rules"}, "Unknown source root")
    need(document["version"] == 2 and isinstance(document["rules"], list) and len(document["rules"]) == 1, "Expected v2, one default rule")
    rule = document["rules"][0]
    need(isinstance(rule, dict) and rule and set(rule) <= TYPES, "Unknown/logical/empty SRS rule")
    need(all(isinstance(v, str) or isinstance(v, list) and all(isinstance(s, str) for s in v) for v in rule.values()), "Invalid SRS field type")
    fields = {k: ({v} if isinstance(v, str) else set(v)) for k, v in rule.items()}
    need(all(v and all(isinstance(s, str) for s in v) for v in fields.values()), "Empty/invalid SRS field")
    exact = fields.get("domain", set()).copy()
    dots = set()
    for suffix in fields.get("domain_suffix", set()):
        if not suffix.startswith("."):
            exact.add(suffix)
        dots.add("." + suffix.lstrip("."))
    dots = {s for s in dots if not any(s != parent and s.endswith(parent) for parent in dots)}
    exact = {s for s in exact if not any(s.endswith(parent) for parent in dots)}
    key = {"domain": sorted(exact), "domain_suffix": sorted(dots), "domain_regex": sorted(fields.get("domain_regex", set()))}
    if fields.get("domain_keyword"):
        key["domain_keyword"] = sorted(fields["domain_keyword"])
    for typ in ("ip_cidr", "source_ip_cidr"):
        nets = [ipaddress.ip_network(s) for s in fields.get(typ, set())]
        key[typ] = [str(n) for family in (4, 6) for n in ipaddress.collapse_addresses(n for n in nets if n.version == family)]
    return key


def compiler(root=ROOT, binary=None):
    binary = Path(binary or root / ".tools/sing-box").resolve()
    tools = load(root / "tools.lock.json")
    dependency = "pyyaml_python39_version" if sys.version_info[:2] == (3, 9) else "pyyaml_version"
    need(yaml.__version__ == tools[dependency], "PyYAML version mismatch; install the locked requirements")
    lock = tools["sing_box"]
    need(binary.is_file(), "Compiler missing; run python3 scripts/bootstrap.py")
    digest = sha(binary)
    matches = [p for p, data in lock["platforms"].items() if data["binary_sha256"] == digest]
    need(len(matches) == 1, "Compiler binary is not hash-pinned")
    version = run([binary, "version"]).stdout.splitlines()
    need(version and version[0] == "sing-box version " + lock["version"], "Compiler version mismatch")
    need("Revision: " + lock["commit"] in version, "Compiler revision mismatch")
    return binary, {"version": lock["version"], "commit": lock["commit"], "platform": matches[0], "sha256": digest}


def run(args, **kwargs):
    completed = subprocess.run([str(a) for a in args], capture_output=True, text=True, check=False, **kwargs)
    need(completed.returncode == 0, f"Command failed: {args[0]}\n{completed.stderr[-4000:]}")
    return completed
