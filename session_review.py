"""Attended, read-only review of bounded local observation snapshots."""
from fractions import Fraction
from hashlib import sha256
import re
from pathlib import Path

from forge_sources import clean_json, canonical, resolve as resolve_archive
from q04 import calculate, oracle, integer, keys, stamp, WINDOW, MAX_BAR_AGE, MAX_QUOTE_AGE

LIMIT = 256_000
DEMO = Path(__file__).with_name('fixtures') / 'forge-review-sessions.json'
DEMO_PIN = 'cdc4fa294e5ec9808877983ae718bcb984d8c7cebe58f2b77ad2892828bdb200'
DEFAULT = dict(session_source='off', session_id='', session_text='', watch='', shock_bp='0')
CONTEXT_DEFAULT = dict(context_mode='off', context_filing_date='2026-11-03', context_rate_date='2022-04-05')
CODE = re.compile('[A-Z][A-Z0-9-]{0,15}', re.ASCII)
INTEGER = re.compile(r'[+-]?[0-9]{1,3}', re.ASCII)


def digest(data):
    return sha256(data).hexdigest()


def normal(text):
    return text.replace('\r\n', '\n').replace('\r', '\n').encode('utf-8')


def bundled():
    raw=DEMO.read_bytes()
    if digest(raw)!=DEMO_PIN:
        raise ValueError('Pinned fictional source did not match. No session result.')
    return raw


def parse(raw):
    if not 0 < len(raw) <= LIMIT:
        raise ValueError('Choose nonempty UTF-8 session JSON up to 256,000 bytes.')
    doc = clean_json(raw)
    keys(doc, 'schema sessions')
    if doc['schema'] != 'q04-observations-v1' or not isinstance(doc['sessions'], list) or not 1 <= len(doc['sessions']) <= 12:
        raise ValueError('Use the documented q04-observations-v1 format with 1–12 sessions.')
    sessions = {}
    seen_times = set()
    for node in doc['sessions']:
        keys(node, 'id as_of rows')
        name = node['id']
        horizon = stamp(node['as_of'])
        if not isinstance(name, str) or not CODE.fullmatch(name) or name in sessions or horizon in seen_times:
            raise ValueError('Session identifiers and declared clock instants must be distinct.')
        if not isinstance(node['rows'], list) or not 1 <= len(node['rows']) <= 30:
            raise ValueError('Each session needs 1–30 unique observation series.')
        seen_times.add(horizon)
        rows = {}
        for row in node['rows']:
            keys(row, 'symbol bars quote')
            symbol = row['symbol']
            if not isinstance(symbol, str) or not CODE.fullmatch(symbol) or symbol in rows:
                raise ValueError('Use distinct coded observation symbols per session.')
            bars, quote = row['bars'], row['quote']
            if not isinstance(bars, list) or len(bars) > 120:
                raise ValueError('Supply at most 120 completed 60-second bars per series.')
            for bar in bars:
                keys(bar, 'at close_cents volume')
                stamp(bar['at'])
                if not integer(bar['close_cents'], 1, 10**9) or not integer(bar['volume'], 1, 10**12):
                    raise ValueError('Bar close and volume need positive bounded integer units.')
            if quote is not None:
                keys(quote, 'at bid_cents ask_cents')
                stamp(quote['at'])
                if not all(integer(quote[k], 1, 10**9) for k in ('bid_cents', 'ask_cents')):
                    raise ValueError('Quote prices need positive bounded integer cents.')
            rows[symbol] = row
        sessions[name] = (node['as_of'], rows)
    return sessions


def row_review(symbol, item, end, shock):
    result = dict(symbol=symbol, disposition='NO TRADE', quote_age_seconds=None, bar_age_seconds=None,
                  bar_count=None, indicators=None, independent_parity=None, anchor_mid_cents=None,
                  scenario_mid_cents=None, scenario_delta_cents=None)
    if item is None:
        return result | dict(gates=['series-not-in-selected-session'], state='unknown')
    bars, quote = item['bars'], item['quote']
    result['bar_count'] = len(bars)
    ts = [stamp(b['at']) for b in bars]
    barriers = []
    if len(bars) < WINDOW:
        barriers.append('too-few-bars')
    if any(y-x != 60 for x, y in zip(ts, ts[1:])):
        barriers.append('bar-gap-or-order')
    if ts:
        result['bar_age_seconds'] = end-ts[-1]
        if any(t > end for t in ts):
            barriers.append('future-bar')
        if end-ts[-1] > MAX_BAR_AGE:
            barriers.append('stale-bars')
    if not barriers:
        actual, independent = calculate(bars), oracle(bars)
        result.update(indicators=actual, independent_parity=actual==independent)
        if actual != independent:
            barriers.append('indicator-disagreement')
            result['indicators'] = None
    if quote is None:
        barriers.append('missing-quote')
    else:
        age = end-stamp(quote['at'])
        result['quote_age_seconds'] = age
        if age < 0:
            barriers.append('future-quote')
        elif age > MAX_QUOTE_AGE:
            barriers.append('stale-quote')
        if quote['ask_cents'] < quote['bid_cents']:
            barriers.append('crossed-quote')
    if not barriers:
        mid = Fraction(quote['ask_cents']+quote['bid_cents'],2)
        delta = mid * Fraction(shock,10_000)
        result.update(anchor_mid_cents=str(mid),scenario_mid_cents=str(mid+delta),scenario_delta_cents=str(delta))
    return result | dict(gates=barriers, state='withheld' if barriers else 'reviewable')


def archived_context(context):
    if not isinstance(context,dict) or set(context)!=set(CONTEXT_DEFAULT) or any(
            not isinstance(x,str) or len(x)>32 for x in context.values()):
        raise ValueError('Invalid archived context controls.')
    if context['context_mode']=='off':
        return None
    if context['context_mode']!='retained':
        raise ValueError('Choose whether archived context is off or retained.')
    resolved=resolve_archive(dict(filings_source='watchlist',filing_cutoff=context['context_filing_date'],filing_json='',
                           rates_source='archive',rate_cutoff=context['context_rate_date'],rates_csv='',
                           first='',second='',short='2y',long='10y',shock='0'))
    treasury=resolved['treasury']
    # Context contains observed facts only: do not imply the separate session shift applies here.
    for k in ('long_yield_scenario_bp','scenario_second_spread_bp'):
        treasury.pop(k)
    return {'controls':context,'filings':resolved['watchlist'],'treasury':treasury,
            'separation':'EDGAR filing date, Treasury observation date and session capture clock are separate. '
                         'No shared event time, original availability, market price, causal link or trade inference.'}


def run(f,context=None):
    mode = f['session_source']
    name = f['session_id'].strip()
    watch = f['watch'].strip()
    shock_text = f['shock_bp'].strip()
    text = f['session_text']
    if mode == 'off':
        if name or watch or text.strip() or shock_text != '0' or (context and context.get('context_mode')!='off'):
            raise ValueError('Session review is off. Clear the session inputs or choose a source.')
        return dict(schema='q04-session-review-v1', mode='off', disposition='NO TRADE',
                    rows=[], audit=[], explanation='No observation source is enabled; no indicators, anchor or scenario.')
    if mode not in ('fictional','operator') or (mode == 'fictional' and text.strip()):
        raise ValueError('Select an explicit source without mixing pasted data and the fictional source.')
    if not INTEGER.fullmatch(shock_text) or abs(int(shock_text)) > 500:
        raise ValueError('Scenario shift must be a whole number between −500 and +500 bp.')
    if mode == 'fictional':
        raw = bundled()
    else:
        raw = normal(text)
    parsed = parse(raw)
    if name not in parsed:
        raise ValueError('Select an exact session ID. Available: '+', '.join(parsed))
    symbols = [v.strip() for v in watch.split(',')] if watch else list(parsed[name][1])
    if len(symbols) > 30 or any(not CODE.fullmatch(s) for s in symbols) or len(set(symbols)) != len(symbols):
        raise ValueError('Choose up to 30 distinct coded watchlist symbols, comma-separated.')
    now, inputs = parsed[name]
    controls=dict(session_source=mode,session_id=name,watch=watch,shock_bp=str(int(shock_text)))
    rows=[row_review(s,inputs.get(s),stamp(now),int(shock_text)) for s in symbols]
    identity=digest(raw)
    prev=None
    audit=[]
    for row in rows:
        entry=dict(record=len(audit)+1, source_sha256=identity, controls_sha256=digest(canonical(controls)),
                   result_sha256=digest(canonical(row)), prior_sha256=prev)
        prev=digest(canonical(entry))
        audit.append(entry|{'sha256':prev})
    out=dict(schema='q04-session-review-v1',mode=mode,disposition='NO TRADE', as_of_utc=now,
                scope='Newly authored fiction; not market observations.' if mode=='fictional' else
                    'Operator-attested local observations; feed, terms, units and original availability not independently authenticated.',
                policy=dict(quote_max_seconds=MAX_QUOTE_AGE,bar_max_seconds=MAX_BAR_AGE,bar_spacing_seconds=60,
                            minimum_bars=WINDOW,measured_benchmark='Last eligible quote midpoint; no currency conversion or execution modeled.',
                            scenario='Exact midpoint × (1 + basis points / 10,000), withholding on any evidence gate. Not a forecast.'),
                source_sha256=identity,controls=controls,rows=rows,audit=audit,
                limitations='Historical as-of labels are not publication/vintage or proof of a live feed. Indicators are descriptive. No order, position, account, action, advice or automated decision.')
    if context is not None:
        retained=archived_context(context)
        if retained is not None:
            out['retained_context']=retained
    return out


def verify(raw, source=None):
    if not 0 < len(raw) <= LIMIT:
        raise ValueError('Use bounded session review evidence.')
    report=clean_json(raw)
    controls=report.get('controls')
    if not isinstance(controls,dict) or set(controls)!=set(DEFAULT)-{'session_text'} or any(
            not isinstance(v,str) or len(v)>512 for v in controls.values()):
        raise ValueError('Missing exact session recipe.')
    if (controls['session_source']=='operator') != (source is not None):
        raise ValueError('Operator replay requires its original local JSON; fictional replay takes no input file.')
    if source is not None and digest(normal(source))!=report.get('source_sha256'):
        raise ValueError('Original source fingerprint does not match.')
    retained=report.get('retained_context')
    if retained is not None and not isinstance(retained,dict):
        raise ValueError('Invalid sample context receipt.')
    expected=run(controls|{'session_text':source or ''},retained.get('controls',{}) if retained else None)
    if canonical(expected)!=canonical(report):
        raise ValueError('Session replay does not reproduce the supplied evidence.')
    return expected
