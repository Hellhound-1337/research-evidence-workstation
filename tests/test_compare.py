import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def cli(*args):
    return subprocess.run([sys.executable, "compare.py", *args], cwd=ROOT,
                          capture_output=True, text=True)


class Compare(unittest.TestCase):
    def test_dispositions_and_original_trace_linkage(self):
        result = cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        d = json.loads(result.stdout)
        old = json.loads((ROOT / "evidence/replay.json").read_text())
        fixture = json.loads((ROOT / d["source_link"]).read_text())
        self.assertEqual(d["source_sha256"], old["source_sha256"])
        self.assertEqual(d["shown"], 7)
        self.assertEqual(len(d["veto_counts"]), 6)
        for i, (row, original, trace) in enumerate(zip(d["rows"], old["watchlist"], old["audit"], strict=True)):
            self.assertTrue(row["no_trade"])
            self.assertEqual([x["code"] for x in row["vetoes"]], original["gates"])
            self.assertEqual(row["indicators"]["features"], original["features"])
            self.assertEqual(row["fixture_link"]["audit_sha256"], trace["sha256"])
            self.assertEqual(row["fixture_link"]["quote_pointer"], f"/rows/{i}/quote")
            self.assertEqual(row["quote"]["last"], fixture["rows"][i]["quote"])

    def test_state_axes_and_uncertainty_are_separate(self):
        d = {r["symbol"]: r for r in json.loads(cli().stdout)["rows"]}
        self.assertEqual(d["FICT-STALE"]["quote"]["freshness"], "stale")
        self.assertEqual(d["FICT-MISSING"]["quote"]["freshness"], "missing")
        self.assertEqual(d["FICT-FUTURE"]["quote"]["freshness"], "future")
        self.assertEqual(d["FICT-OLD"]["bars"]["freshness"], "stale")
        gap = d["FICT-GAP"]
        self.assertEqual(gap["bars"]["freshness"], "fresh")
        self.assertEqual(gap["bars"]["sequence"], "gap_or_order")
        self.assertEqual(gap["comparisons"]["oracle"]["state"], "unavailable")
        row = d["FICT-MISMATCH"]
        self.assertEqual(row["quote"]["freshness"], "fresh")
        self.assertEqual(row["comparisons"]["oracle"]["state"], "agree")
        self.assertEqual(row["comparisons"]["witness"]["state"], "conflicting")
        self.assertIn("not confidence estimates", row["uncertainty"])

    def test_cli_offline_html_symbol_filter_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "compare.html"
            first = cli("--symbol", "FICT-MISMATCH", "--html", str(f))
            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertEqual(json.loads(first.stdout)["shown"], 1)
            page = f.read_text()
            self.assertIn('href="#FICT-MISMATCH"', page)
            self.assertIn('id="FICT-MISMATCH"', page)
            self.assertIn("NO TRADE", page)
            self.assertIn("conflicting", page)
            self.assertNotIn("FICT-STALE", page)
            self.assertIsNone(re.search(r'<(?:script|form)|(?:src|href)="https?:', page))
            self.assertEqual(cli("--html", str(f)).returncode, 2)
            self.assertEqual(f.read_text(), page)
        self.assertEqual(cli("--symbol", "OTHER").returncode, 2)


if __name__ == "__main__":
    unittest.main()
