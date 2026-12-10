import csv, hashlib, io, json, unittest
import q04
from replay_window import build, export

class ClockWindow(unittest.TestCase):
    def test_independent_boundaries_and_provenance(self):
        r=build(-2,62,['FICT-CLEAR','FICT-MISMATCH'])
        # Independent subtraction from pinned times 14:59:30, 14:59:50, 14:59:00,
        # then inclusive 30s and 120s policies; old bars no longer expose witness.
        a,b=r['rows']
        self.assertEqual((a['blocked_seconds'], b['blocked_seconds']), (62,65))
        def spans(c): return [(i['start_s'],i['end_s'],i['gates']) for i in c['segments']]
        self.assertEqual(spans(a),[(-2,0,[]),(1,60,['STALE_QUOTE']),(61,62,['STALE_BARS','STALE_QUOTE'])])
        self.assertEqual(spans(b),[(-2,20,['WITNESS_DISAGREEMENT']),(21,60,['WITNESS_DISAGREEMENT','STALE_QUOTE']),(61,62,['STALE_BARS','STALE_QUOTE'])])
        self.assertEqual(a['segments'][0]['end_utc'],'2026-12-08T15:00:00Z')
        self.assertEqual(r['samples'][2]['derived_input_sha256'],r['source_sha256'])
        self.assertEqual(r.pop('report_sha256'),hashlib.sha256(q04.canonical(r)).hexdigest())
    def test_missing_future_and_csv(self):
        r=build(-1,1,['FICT-FUTURE','FICT-MISSING'])
        self.assertEqual(r['rows'][0]['segments'][0]['gates'],['FUTURE_QUOTE'])
        self.assertEqual(r['rows'][0]['segments'][1]['gates'],[])
        self.assertEqual(r['rows'][1]['segments'][0]['gates'],['MISSING_QUOTE'])
        self.assertTrue(all(x['disposition']=='NO TRADE' for x in csv.DictReader(io.StringIO(export(r)))))
    def test_input_bounds(self):
        for a,b,s in [(3,2,['FICT-CLEAR']),(-181,0,['FICT-CLEAR']),(-91,90,['FICT-CLEAR']),(0,0,['AAPL']),(0,0,['FICT-CLEAR']*2),(0,0,[])]:
            with self.assertRaises(ValueError): build(a,b,s)
