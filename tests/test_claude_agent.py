"""Offline replay of the reviewed SAIL profile, freshness and source direction."""
import datetime as dt
import ipaddress
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import claude_agent as agent
from common import ROOT, Invalid, archives, load, run, write_json
from validate import harness


@unittest.skipIf(agent.tomllib is None, "Claude-Agent requires Python 3.11+")
class ClaudeAgentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        archive = archives(ROOT)["claude-agent-sail-20261219"]
        cls.snapshot_sha = archive["sha256"]
        cls.body = (ROOT / archive["path"]).read_text()
        cls.received = int(dt.datetime.fromisoformat(archive["retrieved_at"]).timestamp())

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name) / "cache.json"
        self.record, self.hosts = agent.parse(self.body, self.received, 0)
        write_json(self.path, self.record)
        clock = patch("claude_agent.time.time", return_value=self.received)
        self.now = clock.start()
        self.addCleanup(clock.stop)

    def test_snapshot_and_expiry(self):
        self.assertEqual(self.record["sha256"], self.snapshot_sha)
        self.assertEqual(len(self.hosts), 10)
        self.assertTrue(all(ipaddress.ip_network(host).prefixlen == 32 for host in self.hosts))
        self.assertEqual(self.record["expires_at"], self.received + 3600)
        self.assertEqual(json.loads(agent.export(self.path)), {"version": 2, "rules": [{"source_ip_cidr": self.hosts}]})
        explicit = dt.datetime.fromtimestamp(self.received + 60, dt.timezone.utc).isoformat()
        record, _ = agent.parse("expires = " + explicit + "\n" + self.body, self.received, 0)
        self.assertEqual(record["expires_at"], self.received + 60)
        self.now.return_value += 3599
        self.assertTrue(agent.export(self.path))
        self.now.return_value += 1
        for binary in (True, False):
            with self.assertRaisesRegex(Invalid, "Expired"):
                agent.export(self.path, binary)

    def test_changed_service_or_invalid_host_rejects_entire_document(self):
        for original, replacement in (
            (agent.SCHEMA, "other"), ("Claude-Agent", "ClaudeBot"), ("agentic-browser-use", "other"),
            ("exclusive     = true", "exclusive = false"), ("exhaustive  = true", "exhaustive = false"),
            ('["agentic-browser-use"]', '["other"]'), ('["agentic-browser-use"]', '["agentic-browser-use", "other"]'),
            ("ipv6_prefixes = []", 'ipv6_prefixes = ["2607:6bc0::1"]'),
            ("expires_after = 3600", ""), ("expires_after = 3600", "expires_after = true"),
            ("expires_after = 3600", "expires_after = 0"), ("2026-11-14", "2099-11-14"),
            ("[[services]]", '[[services]]\nipv4_prefixes = ["8.8.8.8"]'),
            ("[[services]]", '[[services]]\nname = "claude-agent"\n[[services]]'),
            ("[[prefix_sets]]", '[[prefix_sets]]\nname = "other"\n[[prefix_sets]]'),
            *[("34.31.25.14", ip) for ip in ("34.31.25.0/24", "34.31.25.14/31", "34.31.25.14/032",
                                             "34.67.187.248/32", "10.0.0.1", "100.64.1.1", "192.88.99.1",
                                             "224.0.0.1", "127.0.0.1", "2607:6bc0::1", "203.0.113.1")],
        ):
            with self.subTest(replacement=replacement), self.assertRaises(ValueError):
                agent.parse(self.body.replace(original, replacement), self.received, 0)
        with self.assertRaises(Invalid):
            agent.parse(" " * (agent.LIMIT + 1), self.received, 0)

    def test_request_constraints_and_cache_age(self):
        with patch("claude_agent.urllib.request.build_opener") as opener:
            response = opener.return_value.open.return_value.__enter__.return_value
            response.geturl.return_value = agent.URL
            response.status = 200
            response.read.return_value = self.body.encode()
            response.headers = {"Age": "300", "Date": "Sat, 19 Dec 2026 03:52:00 GMT"}
            record, _ = agent.fetch()
            self.assertEqual(record["expires_at"], self.received + 3300)
            self.assertEqual(opener.return_value.open.call_args.args[0].full_url, agent.URL)
            response.read.assert_called_once_with(agent.LIMIT + 1)
            for status, headers in ((200, {"Age": "3600"}), (200, {"Content-Length": "10000"}),
                                    (200, {"Date": "Sat, 19 Dec 2026 01:52:00 GMT"}), (403, {}), (206, {})):
                response.status, response.headers = status, headers
                with self.assertRaises(Invalid):
                    agent.fetch()
        with self.assertRaises(Invalid):
            agent.NoRedirect().redirect_request(None, None, 302, "", {}, "http://example.org/")

    def test_failed_refresh_preserves_previous_deadline(self):
        original = self.path.read_bytes()
        with patch("claude_agent.fetch", side_effect=OSError("unavailable")) as fetch:
            self.now.return_value += 1799
            self.assertEqual(agent.refresh(self.path)[0], self.record)
            fetch.assert_not_called()
            self.now.return_value += 1
            with self.assertRaises(OSError):
                agent.refresh(self.path)
            self.assertTrue(agent.export(self.path))
            self.now.return_value += 1800
            with self.assertRaises(OSError):
                agent.refresh(self.path)
            with self.assertRaises(Invalid):
                agent.export(self.path)
            self.assertEqual(self.path.read_bytes(), original)

    def test_rotation_replaces_instead_of_accumulating_and_refuses_rollback(self):
        self.now.return_value += 1800
        updated = self.body.replace("34.31.25.14", "34.31.25.15/32")
        with patch("claude_agent.fetch") as fetch:
            for date in ("2026-11-13", "2026-11-14"):
                fetch.return_value = agent.parse(updated.replace("2026-11-14", date), self.now.return_value, 0)
                with self.assertRaisesRegex(Invalid, "rolled back"):
                    agent.refresh(self.path)
                self.assertEqual(load(self.path), self.record)
            fetch.return_value = agent.parse(updated.replace("2026-11-14", "2026-11-15"), self.now.return_value, 0)
            agent.refresh(self.path)
            hosts = json.loads(agent.export(self.path))["rules"][0]["source_ip_cidr"]
            self.assertEqual(set(hosts), set(self.hosts) - {"34.31.25.14/32"} | {"34.31.25.15/32"})

    def test_cache_mutation_cannot_renew_or_change_scope(self):
        for changes in ({"received_at": self.received + 60}, {"expires_at": self.received + 9999},
                        {"http_age": -1}, {"url": "https://example.org"}, {"sha256": "0" * 64},
                        {"body": self.body.replace("34.31.25.14", "34.31.25.15")}, {"ip_cidr": self.hosts}):
            write_json(self.path, dict(self.record, **changes))
            with self.subTest(keys=tuple(changes)), self.assertRaises(Invalid):
                agent.export(self.path)

    def test_refresh_during_export_prevents_returning_superseded_hosts(self):
        rotated = self.body.replace("34.31.25.14", "34.31.25.15").replace("2026-11-14", "2026-11-15")
        newer, _ = agent.parse(rotated, self.received, 0)
        with patch("claude_agent.load", side_effect=[self.record, newer]), self.assertRaisesRegex(Invalid, "changed"):
            agent.export(self.path)

    @unittest.skipUnless(os.environ.get("SINGBOX_TEST_BATCH"), "Generate a batch first")
    def test_native_sources_and_existing_destination_overlap(self):
        batch = Path(os.environ["SINGBOX_TEST_BATCH"]).resolve()
        folder = self.path.parent
        cases = []
        for ext in ("json", "srs"):
            (folder / ("agent." + ext)).write_bytes(agent.export(self.path, ext == "srs"))
            for name in ("anthropic", "anthropic-ip", "openai"):
                (folder / (name + "." + ext)).write_bytes((batch / (name + "." + ext)).read_bytes())
        networks = [ipaddress.ip_network(line) for line in (batch / "unifi/ipv4.txt").read_text().splitlines()]
        for host in self.hosts + ["34.31.25.13/32", "34.31.25.15/32", "2607:6bc0::1/128"]:
            ip = ipaddress.ip_network(host).network_address
            overlap = str(ip) == "153.61.208.16"  # Independent historical /20 in each direction.
            if ip.version == 4:
                self.assertEqual(any(ip in net for net in networks), overlap, host)
            for name, src, dst in (("agent", host in self.hosts, False),
                                   ("anthropic", False, overlap or ip.version == 6),
                                   ("anthropic-ip", overlap, False), ("openai", False, False)):
                for ext in ("json", "srs"):
                    for field, want in (("Source", src), ("Destination", dst)):
                        cases.append({"File": name + "." + ext, "Name": field + ":" + str(ip),
                                      field: str(ip), "Want": want})
        write_json(folder / "cases.json", cases)
        native, _ = harness(ROOT, folder, "go")
        matches = [json.loads(line) for line in run([native, folder / "cases.json"]).stdout.splitlines()]
        self.assertEqual(len(matches), len(cases))
        self.assertTrue(all(row["pass"] for row in matches))
