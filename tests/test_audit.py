"""独立检查上游快照、规则方向、历史差异与发布边界。"""
import copy
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from common import (
    ROOT,
    Invalid,
    canonical,
    covered,
    discovery_entries,
    load,
    local_path,
    normalize,
    output_path,
    sha,
    voice_prefixes,
    write_json,
)
from export_unifi import write_exports
from validate import validate


class InputChecks(unittest.TestCase):
    def test_voice_requires_unique_canonical_public_hosts(self):
        raw = load(ROOT / "sources/official/chatgpt-voice.json")
        first = raw["prefixes"][0]
        for values in ([], [first, first], [{}], [{"ipv6Prefix": first["ipv4Prefix"]}],
                       [{"ipv4Prefix": "10.0.0.1/32"}], [{"ipv4Prefix": "8.8.8.0/24"}],
                       [dict(first, ipv6Prefix="2606:4700::1/128")]):
            with self.subTest(values=values), self.assertRaises(Invalid):
                voice_prefixes(dict(raw, prefixes=values))
        with self.assertRaises(Invalid):
            voice_prefixes(dict(raw, creationTime="2026-12-12"))
        with self.assertRaises(Invalid):
            normalize("ip_cidr", "8.8.8.1/24")

    def test_ambiguous_records(self):
        with tempfile.TemporaryDirectory() as d:
            for ext, data in (("yaml", "name: a\nname: b\n"), ("json", '{"a":1,"a":2}'),
                              ("json", '[NaN]'), ("json", '[Infinity]')):
                path = Path(d) / ("test." + ext)
                path.write_text(data)
                with self.assertRaises(Invalid):
                    load(path)

    def test_protected_paths_and_intermediate_symlinks(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "sources").mkdir()
            (root / "alias").symlink_to(root / "sources")
            with self.assertRaises(Invalid):
                local_path(root, "alias/file")
            for name in ("alias/file", "dist/test", "artifacts/version", "tests/out", ".git/config"):
                with self.assertRaises(Invalid):
                    output_path(root / name, root)


@unittest.skipUnless(os.environ.get("SINGBOX_TEST_BATCH"), "Generate a batch first")
class AuditBatch(unittest.TestCase):
    def setUp(self):
        self.batch = Path(os.environ["SINGBOX_TEST_BATCH"])
        self.manifest = load(self.batch / "manifest.json")

    def test_voice_exact_parity_and_ip_direction(self):
        raw = voice_prefixes(load(ROOT / "sources/official/chatgpt-voice.json"))
        facts = load(ROOT / "sources/official/openai-voice.json")["facts"]
        doc = load(self.batch / "openai.json")["rules"][0]
        self.assertEqual(raw, sorted(f["value"] for f in facts))
        self.assertEqual(raw, sorted(doc["ip_cidr"]))
        self.assertNotIn("source_ip_cidr", doc)
        source = load(self.batch / "anthropic-ip.json")["rules"][0]
        self.assertEqual(set(source), {"source_ip_cidr"})
        self.assertEqual(set(source["source_ip_cidr"]), {f["value"] for f in
                         load(ROOT / "sources/official/anthropic-ip.json")["facts"] if f["direction"] == "source"})

    def test_openai_v020_exact_additions_and_static_export(self):
        # A later candidate can retain VERSION while adding Duet export names.
        batch = ROOT / "artifacts/v0.1.20"
        prior = ROOT / "artifacts/v0.1.19"
        additions = {"api-oai-" + region + ".openaimerge.com"
                     for region in ("usw2", "euw1", "apne2", "apne3", "apse2")}
        additions.update({"o33249.ingest.us.sentry.io", "searchgpt.com"})
        old = load(prior / "openai.json")
        current = load(batch / "openai.json")
        hosts = old["rules"][0]["domain"]
        self.assertTrue(additions.isdisjoint(hosts))
        old["rules"][0]["domain"] = sorted(hosts + list(additions))
        self.assertEqual(current, old)
        for name in ("anthropic.srs", "anthropic-ip.srs", "unifi/ipv4.txt", "unifi/ipv6.txt"):
            self.assertEqual(sha(batch / name), sha(prior / name))
        self.assertEqual(set((batch / "unifi/domains.txt").read_text().splitlines()),
                         set((prior / "unifi/domains.txt").read_text().splitlines()) | additions)
        manifest = load(batch / "manifest.json")
        rows = {r["value"]: r for r in manifest["provenance"]["openai"]}
        for host in additions:
            self.assertEqual(rows[host]["type"], "domain")
            self.assertEqual(rows[host]["status"], "user-requested" if host == "searchgpt.com" else "optional")
        self.assertTrue((additions - {"searchgpt.com"}) <= set(manifest["enabled_optional"]))
        self.assertTrue({"openai.org", "openaimerge.com", "o207216.ingest.us.sentry.io"}.isdisjoint(rows))

    def test_optional_openai_hosts_can_be_disabled_without_losing_prior_entries(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            shutil.copytree(ROOT / "sources", root / "sources")
            shutil.copyfile(ROOT / "tools.lock.json", root / "tools.lock.json")
            (root / ".tools").mkdir()
            (root / ".tools/sing-box").symlink_to(ROOT / ".tools/sing-box")
            pending = {r["value"] for r in discovery_entries(root) if r["artifact"] == "openai"}
            self.assertTrue({"openai.org", "o207216.ingest.us.sentry.io"} <= pending)
            self.assertNotIn("o33249.ingest.us.sentry.io", pending)
            path = root / "sources/policy.yaml"
            policy = load(path)
            policy["enabled_optional"] = []
            write_json(path, policy)
            rows = canonical(root)[0]["openai"]
            for host in ("cdn.openaimerge.com", "searchgpt.com", "o33249.ingest.sentry.io", "o207216.ingest.sentry.io"):
                self.assertTrue(covered({"type": "domain", "value": host}, rows))
            for host in ("openaimerge.com", "api-oai-apne3.openaimerge.com", "o33249.ingest.us.sentry.io",
                         "o207216.ingest.us.sentry.io", "openai.org", "www.searchgpt.com"):
                self.assertFalse(covered({"type": "domain", "value": host}, rows))

    def test_reviewed_delta_from_v018(self):
        batch = self.batch if self.manifest["project_version"] == "0.1.19" else ROOT / "artifacts/v0.1.19"
        for name in ("openai", "anthropic", "anthropic-ip"):
            previous = load(ROOT / "artifacts/v0.1.18" / (name + ".json"))["rules"][0]
            current = load(batch / (name + ".json"))["rules"][0]
            if name == "openai":
                old, new = set(previous.pop("ip_cidr")), set(current.pop("ip_cidr"))
                self.assertEqual((len(old & new), len(new - old), len(old - new)), (396, 463, 27))
            if name == "anthropic":
                self.assertEqual(set(current.pop("domain")), set(previous.pop("domain")) |
                                 {"cdn.plot.ly", "lupk8zyo.messenger.intercom-chat.com"})
            self.assertEqual(previous, current)

    def test_export_includes_selected_literals_but_no_synthetic_names(self):
        hosts = set((self.batch / "unifi/domains.txt").read_text().splitlines())
        expected = {r["value"].lstrip(".") for name in ("openai", "anthropic")
                    for r in self.manifest["provenance"][name] if r["type"] in ("domain", "domain_suffix")}
        self.assertEqual(hosts, expected)
        self.assertTrue({"claude.ai", "anthropic.com", "cdn.plot.ly", "hcaptcha.com"} <= hosts)
        forged = copy.deepcopy(self.manifest)
        entries = forged["provenance"]["anthropic"]
        entries.append(dict(next(r for r in entries if r["value"] == "claude.ai"), value="audit-claude.invalid"))
        with tempfile.TemporaryDirectory() as d, self.assertRaisesRegex(Invalid, "digest"):
            write_exports(self.batch, forged, Path(d) / "forged")

    def test_candidate_cannot_be_released_or_reformatted(self):
        with tempfile.TemporaryDirectory() as d:
            batch = Path(d) / "test"
            shutil.copytree(self.batch, batch)
            path = batch / "manifest.json"
            self.manifest.update(build_mode="candidate", publication_approval=None)
            write_json(path, self.manifest)
            before = sha(path)
            with self.assertRaisesRegex(Invalid, "cannot be released"):
                validate(batch, for_release=True)
            self.assertEqual(before, sha(path))
            target = batch / "openai.json"
            target.write_text(json.dumps(load(target)))
            next(a for a in self.manifest["artifacts"] if a["source_path"] == target.name)["source_sha256"] = sha(target)
            write_json(path, self.manifest)
            with self.assertRaisesRegex(Invalid, "Noncanonical"):
                validate(batch)
