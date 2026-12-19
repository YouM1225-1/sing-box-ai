"""Claude Duet entry points, shared payment opt-in and destination boundaries."""
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from common import ROOT, Invalid, canonical, load, sha, source_document, write_json
from validate import reference_match

ENTRIES = {"claude.ai", "claude.com", "downloads.claude.ai"}
LINK = "app.link.com"


class DuetTests(unittest.TestCase):
    def scratch_root(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        root = Path(scratch.name)
        shutil.copytree(ROOT / "sources", root / "sources")
        shutil.copyfile(ROOT / "tools.lock.json", root / "tools.lock.json")
        (root / ".tools").mkdir()
        (root / ".tools/sing-box").symlink_to(ROOT / ".tools/sing-box")
        return root

    def test_snapshot_cannot_be_mixed_into_static_provenance(self):
        root = self.scratch_root()
        for artifact in ("anthropic", "anthropic-ip", "openai"):
            path = root / "sources" / (artifact + ".yaml")
            original = path.read_bytes()
            rows = load(path)
            rows[0]["sources"].append({"kind": "sail-snapshot", "reference": "claude-agent-sail-20261219"})
            write_json(path, rows)
            with self.subTest(artifact=artifact), self.assertRaisesRegex(Invalid, "SAIL snapshots"):
                canonical(root)
            path.write_bytes(original)

    def test_link_is_an_independent_exact_opt_in(self):
        root = self.scratch_root()
        policy_path = root / "sources/policy.yaml"
        policy = load(policy_path)
        for enabled in (False, True):
            with self.subTest(enabled=enabled):
                policy["enabled_optional"] = [LINK] if enabled else []
                write_json(policy_path, policy)
                rows = canonical(root)[0]["anthropic"]
                direct = [r for r in rows if "claude-duet" in r.get("product", [])]
                self.assertEqual({r["value"] for r in direct}, ENTRIES | ({LINK} if enabled else set()))
                for row in direct:
                    self.assertEqual(row["sources"], [{"kind": "official", "reference": "claude-duet"}])
                    self.assertEqual((row["type"], row["direction"]), ("domain", "destination"))
                    self.assertEqual(row["shared_dependency"], row["value"] == LINK)
                    self.assertEqual(row["status"], "optional" if row["value"] == LINK else "feature-required")
                for host in ENTRIES:
                    self.assertTrue(reference_match(direct, domain=host))
                self.assertEqual(reference_match(rows, domain=LINK), enabled)
                self.assertEqual(LINK in source_document(rows)["rules"][0]["domain"], enabled)
                for host in ("duetdisplay.com", "link.com", "support.link.com", "x.app.link.com",
                             "app.link.com.invalid", "shop.app", "help.shop.app"):
                    self.assertFalse(reference_match(rows, domain=host), host)
                # An independently approved keyword already covers lookalikes.
                self.assertTrue(reference_match(rows, domain="notclaude.invalid"))
                self.assertFalse(reference_match(direct, domain="notclaude.invalid"))

    @unittest.skipUnless(os.environ.get("SINGBOX_TEST_BATCH"), "Generate a batch first")
    def test_candidate_delta_from_v020(self):
        batch = Path(os.environ["SINGBOX_TEST_BATCH"])
        manifest = load(batch / "manifest.json")
        self.assertIn("claude-duet", manifest["features"])
        old = ROOT / "artifacts/v0.1.20"
        for filename in ("openai.srs", "anthropic-ip.srs", "unifi/ipv4.txt", "unifi/ipv6.txt"):
            self.assertEqual(sha(batch / filename), sha(old / filename), filename)
        expected = load(old / "anthropic.json")
        domains = set((old / "unifi/domains.txt").read_text().splitlines()) | ENTRIES
        if LINK in manifest["enabled_optional"]:
            expected["rules"][0]["domain"] = sorted(expected["rules"][0]["domain"] + [LINK])
            domains.add(LINK)
        else:
            self.assertEqual(sha(batch / "anthropic.srs"), sha(old / "anthropic.srs"))
        self.assertEqual(load(batch / "anthropic.json"), expected)
        self.assertEqual(set((batch / "unifi/domains.txt").read_text().splitlines()), domains)
        selected = manifest["provenance"]["anthropic"]
        self.assertEqual({r["value"] for r in selected if "claude-duet" in r.get("features", [])}, ENTRIES)
        self.assertFalse(any(r["type"] == "source_ip_cidr" for r in selected))
