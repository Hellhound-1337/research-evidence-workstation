from datetime import datetime, timedelta
from decimal import Decimal as D
from fractions import Fraction as F
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import session_review as s

ROOT=Path(__file__).resolve().parents[1]
VALUES=s.DEFAULT|dict(session_source='fictional',session_id='FRIDAY',
    watch='FICT-ALDER,FICT-BIRCH,FICT-CEDAR,FICT-ELM,FICT-ASH',shock_bp='125')


class SessionReviewTests(unittest.TestCase):
    def test_independent_fictional_snapshot_parity(self):
        raw=s.DEMO.read_bytes()
        doc=json.loads(raw); obs=doc['sessions'][0]['rows'][0]
        prices=[D(bar['close_cents']) for bar in obs['bars']]
        vol=[D(bar['volume']) for bar in obs['bars']]
        expected_ema=prices[0]*D('.8')**8+sum(prices[n]*D('.2')*D('.8')**(8-n) for n in range(1,9))
        expected_proxy=sum(a*b for a,b in zip(prices,vol))/sum(vol)
        expected_mid=F(obs['quote']['bid_cents']+obs['quote']['ask_cents'],2)
        self.assertEqual(expected_mid,1040)
        out=s.run(VALUES); a,b,c,d,e=out['rows']
        self.assertEqual(a['indicators'],dict(ema9_cents=f'{expected_ema:.6f}',close_weighted_vwap_cents=f'{expected_proxy:.6f}'))
        self.assertEqual(a['quote_age_seconds'],30)
        self.assertEqual(F(a['scenario_delta_cents']),expected_mid*F(125,10000))
        self.assertEqual(F(a['scenario_mid_cents']),1053)
        self.assertEqual([r['gates'] for r in (b,c,d,e)],[['stale-quote'],['missing-quote'],['bar-gap-or-order'],['series-not-in-selected-session']])
        self.assertEqual(b['quote_age_seconds'],31)
        for r in (b,c,d,e):
            self.assertIsNone(r['scenario_mid_cents'])
        for r in out['rows']:
            self.assertEqual(r['disposition'],'NO TRADE')
        previous=None
        for record,row in zip(out['audit'],out['rows']):
            canon=lambda value:json.dumps(value,separators=(',',':'),sort_keys=True).encode()
            self.assertEqual(record['result_sha256'],sha256(canon(row)).hexdigest())
            self.assertEqual(record['prior_sha256'],previous)
            previous=sha256(canon({k:v for k,v in record.items() if k!='sha256'})).hexdigest()
            self.assertEqual(record['sha256'],previous)

    def test_known_future_session_and_boundaries(self):
        fresh=s.run(VALUES|dict(session_id='MONDAY',watch='',shock_bp='-75'))
        a,b=fresh['rows']
        self.assertEqual(F(a['scenario_mid_cents']),F(1985,2))
        self.assertEqual(b['gates'],['future-quote'])
        self.assertIsNone(b['scenario_mid_cents'])
        doc=json.loads(s.DEMO.read_bytes())
        obs=doc['sessions'][0]['rows'][0]
        for bar in obs['bars']:
            bar['at']=(datetime.fromisoformat(bar['at'])-timedelta(seconds=61)).isoformat().replace('+00:00','Z')
        obs['quote']['bid_cents']=1100
        r=s.run(VALUES|dict(session_source='operator',session_text=json.dumps(doc),watch='FICT-ALDER'))['rows'][0]
        self.assertEqual(r['bar_age_seconds'],121)
        self.assertEqual(r['gates'],['stale-bars','crossed-quote'])
        self.assertIsNone(r['indicators'])
        self.assertIsNone(r['scenario_mid_cents'])

    def test_off_no_state_and_source_bound_replay_with_refusals(self):
        self.assertEqual(s.run(s.DEFAULT)['rows'],[])
        with self.assertRaisesRegex(ValueError,'off'):
            s.run(s.DEFAULT|{'watch':'FICT-ALDER'})
        with self.assertRaisesRegex(ValueError,'exact session'):
            s.run(VALUES|{'session_id':'MISSING'})
        with self.assertRaisesRegex(ValueError,'distinct'):
            s.run(VALUES|{'watch':'FICT-ALDER,FICT-ALDER'})
        doc=s.DEMO.read_text()
        f=VALUES|dict(session_source='operator',session_text=doc)
        data=s.run(f)
        proof=json.dumps(data).encode()
        self.assertEqual(s.verify(proof,doc.replace('\n','\r\n')),data)
        for bad in (doc+' ',None):
            with self.assertRaises(ValueError):
                s.verify(proof,bad)
        data['rows'][0]['scenario_mid_cents']='999999'
        with self.assertRaisesRegex(ValueError,'does not reproduce'):
            s.verify(json.dumps(data).encode(),doc)
        with tempfile.TemporaryDirectory() as folder:
            filename=Path(folder)/'result.json'
            filename.write_bytes(proof)
            command=[sys.executable,'-B',str(ROOT/'forge_app.py'),'--verify-session',str(filename)]
            rejected=subprocess.run(command,capture_output=True)
            self.assertEqual((rejected.returncode,rejected.stdout),(2,b''))
            recovered=subprocess.run(command+['--session-original',str(s.DEMO)],check=True,capture_output=True)
            self.assertEqual(json.loads(recovered.stdout),s.run(f))

    def test_real_retained_context_is_separate_and_can_show_absence(self):
        import csv
        from forge_ui import form
        p=s.CONTEXT_DEFAULT|{'context_mode':'retained'}
        report=s.run(VALUES,p)
        context=report['retained_context']
        issuers=context['filings']['summary']
        self.assertEqual([x['cik'] for x in issuers],[789019,320193])
        self.assertEqual(issuers[1]['latest']['facts']['revenue']['usd'],478_834_000_000)
        rates=context['treasury']
        with (ROOT/'treasury_202204_excerpt.csv').open() as f:
            csv_rows={row['date']:row for row in csv.DictReader(f)}
        def spread(day):
            row=csv_rows[day]
            return 100*(D(row['10y'])-D(row['2y']))
        dates=[row['date'] for row in rates['selection']['roles']]
        self.assertEqual(dates,['2022-04-04','2022-04-05'])
        self.assertEqual(D(rates['spread_change_bp']),spread(dates[1])-spread(dates[0]))
        self.assertEqual(D(rates['spread_change_bp']),4)
        self.assertNotIn('scenario_second_spread_bp',rates)
        self.assertEqual(report['rows'],s.run(VALUES)['rows'])
        html=form(session_fields=VALUES|p,session_result=report)
        for expected in ('Retained EDGAR filing facts','Retained US Treasury nominal par yields','separate.','Observed spread change: 4.00 bp.'):
            self.assertIn(expected,html)
        early=p|dict(context_filing_date='2025-10-30',context_rate_date='2022-03-31')
        old=s.run(VALUES,early)
        self.assertIsNone(old['retained_context']['filings']['summary'][1]['latest'])
        self.assertIsNone(old['retained_context']['treasury']['spread_change_bp'])
        self.assertEqual(old['rows'],report['rows'])
        self.assertIn('Observed spread change withheld',form(session_fields=VALUES|early,session_result=old))
        self.assertEqual(s.verify(json.dumps(report).encode()),report)
        report['retained_context']['treasury']['spread_change_bp']='5'
        with self.assertRaisesRegex(ValueError,'does not reproduce'):
            s.verify(json.dumps(report).encode())
