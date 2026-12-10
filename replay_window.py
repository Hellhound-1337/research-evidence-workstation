"""Bounded exact second-grid clock sensitivity, fictional research only."""
import argparse
import csv
from hashlib import sha256
import io
import json
import sys

import compare
import q04
import scenario

CAP = 180

def build(start, end, symbols):
    if not -CAP <= start <= end <= CAP or end - start > CAP:
        raise ValueError('ordered offsets must be within ±180 seconds and span at most 180 seconds')
    if not symbols or len(set(symbols)) != len(symbols):
        raise ValueError('select one or more unique fixture IDs')
    raw = q04.DEFAULT.read_bytes()
    pin = sha256(raw).hexdigest()
    if pin != compare.PIN:
        raise ValueError('bundled fictional fixture checksum mismatch')
    source = json.loads(raw, object_pairs_hook=scenario.pairs)
    rows = {r['symbol']: i for i,r in enumerate(source['rows'])}
    if not set(symbols) <= rows.keys():
        raise ValueError('only exact IDs in the pinned fictional fixture are allowed')
    clock = q04.stamp(source['session_at'])
    out = {s: [] for s in symbols}
    samples = []
    for off in range(start, end+1):
        utc = scenario.fmt_time(clock+off)
        blob = raw if not off else q04.canonical(dict(source, session_at=utc))
        measured = q04.run(scenario.Blob(blob))
        samples.append(dict(offset_s=off, as_of_utc=utc, derived_input_sha256=measured['source_sha256']))
        if not measured['metrics']['audit_verified']:
            raise RuntimeError('core audit did not verify')
        for s in symbols:
            i=rows[s]; row=measured['watchlist'][i]
            if row['disposition'] != 'NO TRADE':
                raise RuntimeError('non-action invariant failure')
            seq=out[s]
            witness=dict(features_present=row['features'] is not None,gates=row['gates'])
            timed = (utc,measured['audit'][i]['sha256'])
            if seq and all(seq[-1][k] == v for k,v in witness.items()):
                seq[-1].update(end_s=off,end_utc=timed[0],end_audit_sha256=timed[1])
            else:
                seq.append(dict(start_s=off,end_s=off,start_utc=timed[0],end_utc=timed[0],
                    start_audit_sha256=timed[1],end_audit_sha256=timed[1],**witness,
                    explanations=[compare.REASONS[g] for g in row['gates']],disposition='NO TRADE'))
    cases=[]
    for s,seq in out.items():
        blocked=sum(r['end_s']-r['start_s']+1 for r in seq if r['gates'])
        verdict='clock-sensitive' if 0<blocked<len(samples) else 'always blocked' if blocked else 'never blocked in grid'
        cases.append(dict(symbol=s,source_pointer='/rows/'+str(rows[s]),description=verdict,
                          blocked_seconds=blocked,disposition='NO TRADE',segments=seq))
    model=dict(label='Fictional temporal sensitivity only. NO TRADE.',
        source_path='fixtures/replay.json',source_sha256=pin,source_as_of_utc=source['session_at'],
        start_offset_s=start,end_offset_s=end,grid_step_s=1,grid_size=len(samples),rows=cases,samples=samples,
        limitations=['Only the clock moves; fixture rows and baseline policy stay fixed.',
         'Counts are integer-second grid coverage, not probabilities or forecasts.',
         'No market, pricing, recommendation, account or order workflow.',
         'Audit hash links are reproducible, unsigned and not authentication.'])
    return dict(model,report_sha256=sha256(q04.canonical(model)).hexdigest())

def export(model):
    out=io.StringIO(newline='')
    columns=('symbol','source_pointer','description','start_s','end_s','start_utc','end_utc','gates',
             'disposition','source_sha256','start_audit_sha256','end_audit_sha256','report_sha256')
    w=csv.DictWriter(out,fieldnames=columns,lineterminator='\n'); w.writeheader()
    for r in model['rows']:
        for seg in r['segments']:
            w.writerow(dict(symbol=r['symbol'],source_pointer=r['source_pointer'],description=r['description'],
                **{k:seg[k] for k in columns[3:7]},gates='|'.join(seg['gates']),disposition=r['disposition'],
                source_sha256=model['source_sha256'],start_audit_sha256=seg['start_audit_sha256'],
                end_audit_sha256=seg['end_audit_sha256'],report_sha256=model['report_sha256']))
    return out.getvalue()

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--start-second', required=True, type=int)
    p.add_argument('--end-second', required=True, type=int)
    p.add_argument('--symbol', action='append', required=True)
    p.add_argument('--format',choices=('json','csv'),default='json')
    a=p.parse_args(argv)
    try:
        result=build(a.start_second,a.end_second,a.symbol)
        sys.stdout.write(export(result) if a.format=='csv' else json.dumps(result,indent=2,allow_nan=False)+'\n')
    except (ValueError,OSError,RuntimeError) as e:
        p.exit(2,'Q04 replay window: '+str(e)+'\n')

if __name__=='__main__':main()
