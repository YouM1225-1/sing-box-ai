"""The screenshot supplement adds only the two hosts and destination /16."""
import copy
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from fixtures import restore_official_ips_v011

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from common import ROOT, canonical, load, semantic_key, source_document
from validate import reference_match


class ScreenshotCoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Keep the historical v0.1.10 delta independent of later supplements.
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            shutil.copytree(ROOT / "sources", root / "sources")
            restore_official_ips_v011(root)
            shutil.copyfile(ROOT / "tests/fixtures/anthropic-v0.1.10.yaml", root / "sources/anthropic.yaml")
            shutil.copyfile(ROOT / "tools.lock.json", root / "tools.lock.json")
            (root / ".tools").mkdir()
            (root / ".tools/sing-box").symlink_to(ROOT / ".tools/sing-box")
            cls.selected = canonical(root, "candidate")[0]

    def test_only_three_requested_destination_scopes_are_added(self):
        for artifact, rows in self.selected.items():
            expected = copy.deepcopy(load(ROOT / "artifacts/v0.1.9" / (artifact + ".json")))
            if artifact == "anthropic":
                expected["rules"][0]["domain"] += ["r.stripe.com", "fcmtoken.googleapis.com"]
                expected["rules"][0]["ip_cidr"].append("34.8.0.0/16")
            self.assertEqual(semantic_key(source_document(rows)), semantic_key(expected), artifact)
        additions = [r for r in self.selected["anthropic"] if r["value"] in {"r.stripe.com", "fcmtoken.googleapis.com", "34.8.0.0/16"}]
        self.assertEqual(len(additions), 3)
        for row in additions:
            self.assertEqual(row["status"], "user-requested")
            self.assertEqual(row["direction"], "destination")
            self.assertTrue(row["shared_dependency"])

    def test_domain_matches_are_exact(self):
        for host in ("r.stripe.com", "fcmtoken.googleapis.com"):
            for artifact, rows in self.selected.items():
                self.assertEqual(reference_match(rows, domain=host), artifact == "anthropic")
                for near in ("a." + host, "not" + host, host + ".invalid"):
                    self.assertFalse(reference_match(rows, domain=near), (artifact, near))
        for host in ("stripe.com", "googleapis.com", "other.stripe.com", "other.googleapis.com"):
            self.assertFalse(reference_match(self.selected["anthropic"], domain=host), host)

    def test_network_boundaries_and_source_direction(self):
        for artifact, rows in self.selected.items():
            for ip in ("34.8.0.0", "34.8.0.1", "34.8.128.1", "34.8.255.255"):
                self.assertEqual(reference_match(rows, destination=ip), artifact == "anthropic", (artifact, ip))
                self.assertFalse(reference_match(rows, source=ip), (artifact, ip))
            for ip in ("34.7.255.255", "34.9.0.0"):
                self.assertFalse(reference_match(rows, destination=ip), (artifact, ip))
                self.assertFalse(reference_match(rows, source=ip), (artifact, ip))


if __name__ == "__main__":
    unittest.main()
