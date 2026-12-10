"""Q04 operator-selectable offline scenario review. Synthetic only; no actions."""
import argparse
from collections import Counter
import csv
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import io
import json
import sys

import compare
import q04

SCENARIOS={'observed':0, 'delayed-31s':31, 'delayed-121s':121, 'clock-leads-60s':-60}
def pairs(xs):
    obj=dict(xs)
    if len(xs)!=len(obj):raise ValueError('duplicate JSON property')
    return obj
class Blob:
    def __init__(self,raw):self.raw=raw
    def open(self,mode):
        if mode!='rb':raise ValueError('read-only scenario')
        return io.BytesIO(self.raw)

def fmt_time(sec):
    return datetime.fromtimestamp(sec,tz=timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
def build(names, symbols=()):
    raw=q04.DEFAULT.read_bytes()
    origin=sha256(raw).hexdigest()
    if origin!=compare.PIN:raise ValueError('bundled fictional fixture checksum mismatch')
    if not names or len(set(names))!=len(names):raise ValueError('select unique scenarios')
    if len(set(symbols))!=len(symbols):raise ValueError('select unique symbols')
    data=json.loads(raw,object_pairs_hook=pairs)
    idx={item['symbol']:i for i,item in enumerate(data['rows'])}
    if set(symbols)-idx.keys():raise ValueError('symbol not found in pinned fixture')
    chosen=[s for s in idx if not symbols or s in symbols]
    reports=[]
    for name in names:
        if name not in SCENARIOS:raise ValueError('unknown scenario')
        offset=SCENARIOS[name]
        simulated=q04.stamp(data['session_at'])+offset
        replay=raw if not offset else q04.canonical(dict(data,session_at=fmt_time(simulated)))
        outcome=q04.run(Blob(replay)); policy=outcome['policy']; result=[]
        for symbol in chosen:
            i=idx[symbol]
            src,row,audit=data['rows'][i],outcome['watchlist'][i],outcome['audit'][i]
            if row['disposition']!='NO TRADE':raise RuntimeError('non-action invariant broken')
            quote, bars=src['quote'],src['bars']
            quote_age=row['quote_age_seconds']
            bar_age=simulated-q04.stamp(bars[-1]['at']) if bars else None
            result.append(dict(symbol=symbol,disposition='NO TRADE', quote_age_seconds=quote_age, bar_age_seconds=bar_age,
                quote_freshness=compare.quality(quote_age,policy['quote_max_seconds_inclusive']),
                bar_freshness=compare.quality(bar_age,policy['bar_max_seconds_inclusive']),
                gates=row['gates'], vetoes=[dict(code=g, explanation=compare.REASONS[g]) for g in row['gates']],
                indicators={key:row[key] for key in ('features','oracle','witness')},
                source_pointer=f'/rows/{i}',audit_sha256=audit['sha256'],previous_audit_sha256=audit['previous_sha256']))
        counts=Counter(g for row in result for g in row['gates'])
        reports.append(dict(scenario=name, as_of=outcome['as_of_utc'], clock_offset_seconds=offset,
            derived_input_sha256=outcome['source_sha256'], full_trace=outcome['audit'], full_trace_verified=outcome['metrics']['audit_verified'],
            summary=dict(rows=len(result),blocked=sum(bool(r['gates']) for r in result),
                reviewable=sum(not r['gates'] for r in result),no_trade=len(result),veto_counts=dict(sorted(counts.items()))),
            rows=result))
    report=dict(label='Fictional evidence only. NO TRADE on every row.', source='fixtures/replay.json',
        original_input_sha256=origin, original_as_of=data['session_at'], selection=dict(scenarios=list(names),symbols=chosen),
        audit_note='Unsigned deterministic hashes; scenario-derived inputs change only the replay clock; no probabilities.',
        scenarios=reports)
    return dict(report,report_sha256=sha256(q04.canonical(report)).hexdigest())
def aggregate(report):
    out=io.StringIO(newline='')
    w=csv.writer(out,lineterminator='\n')
    w.writerow(['scenario','as_of','offset_seconds','rows','blocked','reviewable','no_trade','veto_code','veto_rows','original_input_sha256','derived_input_sha256','report_sha256'])
    for sc in report['scenarios']:
        a=sc['summary']
        for reason,count in [('', '')]+list(a['veto_counts'].items()):
            w.writerow([sc['scenario'],sc['as_of'],sc['clock_offset_seconds'],a['rows'],a['blocked'],a['reviewable'],a['no_trade'],reason,count,
                        report['original_input_sha256'],sc['derived_input_sha256'],report['report_sha256']])
    return out.getvalue()
def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--scenario',action='append',choices=SCENARIOS)
    p.add_argument('--symbol',action='append',help='select exact FICT symbol; repeat to compare')
    p.add_argument('--format', choices=('json','csv'),default='json',help='CSV exports scenario aggregates and per-veto counts')
    a=p.parse_args(argv)
    try:
        result=build(a.scenario or list(SCENARIOS),a.symbol or ())
        print(aggregate(result) if a.format=='csv' else json.dumps(result,indent=2,allow_nan=False),end='' if a.format=='csv' else '\n')
    except (ValueError, OSError, TypeError, RuntimeError) as e:
        print(f'Q04 scenario: {e}',file=sys.stderr);return 2
    return 0
if __name__=='__main__':raise SystemExit(main())
