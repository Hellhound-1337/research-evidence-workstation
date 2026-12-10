import csv, hashlib, io, json, random, subprocess, sys, unittest
from pathlib import Path
import q04, scenario
HERE=Path(__file__).resolve().parent.parent
def cli(*args):
    return subprocess.run([sys.executable,str(HERE/'scenario.py'),*args],capture_output=True)
class ScenarioTest(unittest.TestCase):
    def test_parity_audit_and_determinism(self):
        a=cli()
        self.assertEqual(a.returncode,0,a.stderr)
        self.assertEqual(a.stdout,cli().stdout)
        report=json.loads(a.stdout); original=q04.run(q04.DEFAULT)
        self.assertEqual([r['indicators']['features'] for r in report['scenarios'][0]['rows']],[r['features'] for r in original['watchlist']])
        self.assertEqual([r['gates'] for r in report['scenarios'][0]['rows']],[r['gates'] for r in original['watchlist']])
        self.assertEqual([s['summary']['blocked'] for s in report['scenarios']],[6,6,7,7])
        for sc in report['scenarios']:
            self.assertEqual(sc['summary']['no_trade'],7)
            self.assertTrue(all(r['disposition']=='NO TRADE' for r in sc['rows']))
            self.assertTrue(q04.verify_trace(sc['full_trace'],sc['derived_input_sha256']))
        got=report.pop('report_sha256')
        self.assertEqual(got,hashlib.sha256(q04.canonical(report)).hexdigest())
    def test_aggregate_csv_and_error_recovery(self):
        a=cli('--format','csv')
        self.assertEqual(a.returncode,0,a.stderr)
        self.assertEqual(a.stdout,cli('--format','csv').stdout)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(a.stdout.decode())))),24)
        for args in [('--symbol','AAPL'),('--symbol','FICT-UNKNOWN'),('--scenario','observed','--scenario','observed')]:
            bad=cli(*args)
            self.assertEqual(bad.returncode,2)
            self.assertFalse(bad.stdout)
        good=cli('--scenario','observed','--symbol','FICT-MISMATCH')
        self.assertEqual(good.returncode,0,good.stderr)
        self.assertEqual(len(json.loads(good.stdout)['scenarios'][0]['rows']),1)
    def test_seeded_quote_age_oracle(self):
        raw=json.loads(q04.DEFAULT.read_bytes())
        rnd=random.Random(447)
        for age in [0,30,31,-1]+[rnd.randrange(-200,201) for _ in range(256)]:
            row=json.loads(json.dumps(raw['rows'][0]));row['quote']={'at':scenario.fmt_time(q04.stamp(raw['session_at'])-age),'bid_cents':100,'ask_cents':101}
            got=q04.run(scenario.Blob(q04.canonical(dict(raw,rows=[row]))))['watchlist'][0]
            self.assertEqual(got['disposition'],'NO TRADE')
            self.assertEqual('STALE_QUOTE' in got['gates'],age>30)
            self.assertEqual('FUTURE_QUOTE' in got['gates'],age<0)
