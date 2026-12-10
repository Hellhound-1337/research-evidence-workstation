import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import q04

ROOT=Path(__file__).resolve().parents[1]

class WorkstationTest(unittest.TestCase):
    def setUp(self):
        self.d=q04.run(q04.DEFAULT)

    def focus(self,symbol):
        return next(x for x in self.d["watchlist"] if x["symbol"]==symbol)

    def test_known_answer_and_unconditional_no_trade(self):
        x=self.focus("FICT-CLEAR")
        self.assertEqual(x["features"],{"ema9_cents":"1055.368709","close_weighted_vwap_cents":"1050.689655"})
        self.assertEqual(x["quote_age_seconds"],30)
        self.assertEqual(x["gates"],[])
        self.assertTrue(all(r["disposition"]=="NO TRADE" for r in self.d["watchlist"]))

    def test_parity_on_distinct_synthetic_shapes(self):
        rng=random.Random(11)
        for n in (9,10,12,30,60):
            for _ in range(5):
                b=[{"close_cents":rng.randrange(1,1000000),"volume":rng.randrange(1,1000)} for _ in range(n)]
                self.assertEqual(q04.calculate(b),q04.oracle(b))
        self.assertEqual(self.d["metrics"]["oracle_exact"],5)

    def test_data_quality_gates(self):
        for sym,gate in (("STALE","STALE_QUOTE"),("MISSING","MISSING_QUOTE"),("FUTURE","FUTURE_QUOTE"),
                         ("MISMATCH","WITNESS_DISAGREEMENT"),("GAP","BAR_GAP_OR_ORDER"),("OLD","STALE_BARS")):
            self.assertIn(gate,self.focus("FICT-"+sym)["gates"])
        self.assertIsNone(self.focus("FICT-GAP")["features"])
        self.assertIsNone(self.focus("FICT-OLD")["features"])

    def test_independent_disagreement_fails_closed(self):
        with patch("q04.oracle",return_value={"ema9_cents":"1.000000","close_weighted_vwap_cents":"1.000000"}):
            e=q04.run(q04.DEFAULT)
        self.assertEqual(e["metrics"]["oracle_exact"],0)
        self.assertTrue(all(x["disposition"]=="NO TRADE" for x in e["watchlist"]))
        self.assertIn("ORACLE_DISAGREEMENT",e["watchlist"][0]["gates"])

    def test_trace_tamper(self):
        t=self.d["audit"]
        self.assertTrue(q04.verify_trace(t,self.d["source_sha256"]))
        t[0]["features"]["ema9_cents"]="1"
        self.assertFalse(q04.verify_trace(t,self.d["source_sha256"]))

    def test_declared_real_and_nonfictional_symbols_refused(self):
        x=json.loads(q04.DEFAULT.read_text())
        with tempfile.TemporaryDirectory() as p:
            f=Path(p)/"case.json"; x["kind"]="actual"; f.write_text(json.dumps(x))
            with self.assertRaises(ValueError): q04.run(f)
            x["kind"]="synthetic"; x["rows"][0]["symbol"]="NOT-SYNTHETIC"; f.write_text(json.dumps(x))
            with self.assertRaises(ValueError): q04.run(f)

    def test_cli_reproducibility(self):
        r=subprocess.run([sys.executable,"q04.py"],cwd=ROOT,check=True,capture_output=True,text=True)
        self.assertEqual(json.loads(r.stdout),self.d)

if __name__=="__main__":
    unittest.main()
