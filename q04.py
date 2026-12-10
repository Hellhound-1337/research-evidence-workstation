"""Strictly read-only fictional decision-support replay; every outcome is NO TRADE."""
import argparse
from datetime import datetime,timezone
from decimal import Decimal,ROUND_HALF_UP,localcontext
from fractions import Fraction
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re
import sys

STAMP=re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
SYMBOL=re.compile(r"FICT-[A-Z][A-Z0-9]{0,11}")
DEFAULT=Path(__file__).with_name("fixtures")/"replay.json"
MAX_QUOTE_AGE=30
MAX_BAR_AGE=120
WINDOW=9

def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()

def stamp(t):
    if type(t) is not str or not STAMP.fullmatch(t): raise ValueError("timestamp must be UTC YYYY-MM-DDTHH:MM:SSZ")
    return int(datetime.fromisoformat(t[:-1]+"+00:00").timestamp())

def integer(x,a,b):
    return type(x) is int and a<=x<=b

def keys(o,fields):
    if type(o) is not dict or set(o)!=set(fields.split()): raise ValueError("unexpected fixture fields")

def fmt(x):
    return f"{x.quantize(Decimal('0.000001'),rounding=ROUND_HALF_UP):f}"

def calculate(bars):
    """Exact rational sequential indicator implementation; prices remain in cents."""
    ema=Fraction(bars[0]["close_cents"])
    for b in bars[1:]: ema=(4*ema+b["close_cents"])/5
    v=sum(b["volume"] for b in bars)
    w=Fraction(sum(b["close_cents"]*b["volume"] for b in bars),v)
    with localcontext() as c:
        c.prec=48
        return {k:fmt(Decimal(x.numerator)/Decimal(x.denominator)) for k,x in {"ema9_cents":ema,"close_weighted_vwap_cents":w}.items()}

def oracle(bars):
    """Independent closed-form weighting and direct normalized weights."""
    values=[Decimal(row["close_cents"]) for row in bars]
    volumes=[Decimal(row["volume"]) for row in bars]
    with localcontext() as c:
        c.prec=48
        alpha=Decimal("0.2"); decay=Decimal("0.8")
        ema=values[0]*decay**(len(values)-1)
        ema+=sum((value*alpha*decay**j for j,value in enumerate(reversed(values[1:]))),Decimal(0))
        weights=[v/sum(volumes) for v in volumes]
        vwap=sum((v*w for v,w in zip(values,weights)),Decimal(0))
        return {"ema9_cents":fmt(ema),"close_weighted_vwap_cents":fmt(vwap)}

def trace_entry(seq,symbol,reasons,features,independent,witness,source_digest,previous):
    e={"index":seq,"symbol":symbol,"reasons":reasons,"features":features,"oracle":independent,
       "witness":witness,"source_sha256":source_digest,"previous_sha256":previous,"disposition":"NO TRADE"}
    return {**e,"sha256":sha256(canonical(e)).hexdigest()}

def verify_trace(trace,digest):
    previous=None
    for i,e in enumerate(trace,1):
        payload={k:v for k,v in e.items() if k!="sha256"}
        if (e.get("index")!=i or e.get("previous_sha256")!=previous or e.get("source_sha256")!=digest or
                e.get("sha256")!=sha256(canonical(payload)).hexdigest()):
            return False
        previous=e["sha256"]
    return True

def run(path):
    with path.open("rb") as handle:
        raw=handle.read(262145)
    if len(raw)>262144: raise ValueError("fixture too large")
    d=json.loads(raw)
    keys(d,"kind session_at rows")
    if d["kind"]!="synthetic" or type(d["rows"]) is not list or not 1<=len(d["rows"])<=50:
        raise ValueError("synthetic-only replay with 1–50 rows required")
    now=stamp(d["session_at"])
    digest=sha256(raw).hexdigest(); watch=[]; audit=[]; names=set()
    for n,row in enumerate(d["rows"],1):
        keys(row,"symbol bars quote witness")
        symbol=row["symbol"]
        if type(symbol) is not str or not SYMBOL.fullmatch(symbol) or symbol in names:
            raise ValueError("non-fictional, malformed or duplicate symbol")
        names.add(symbol)
        reasons=[]; features=None; independent=None
        witness=row["witness"]
        if witness is not None:
            keys(witness,"ema9_cents close_weighted_vwap_cents")
            if not all(type(x) is str and re.fullmatch(r"[0-9]{1,14}\.[0-9]{6}",x) for x in witness.values()):
                raise ValueError("invalid witness value")
        bars=row["bars"]; quote=row["quote"]
        if type(bars) is not list or len(bars)>120: raise ValueError("at most 120 bars per fixture symbol")
        ticks=[]; clean=[]
        for b in bars:
            keys(b,"at close_cents volume")
            tick=stamp(b["at"])
            if not integer(b["close_cents"],1,10**9) or not integer(b["volume"],1,10**12):
                raise ValueError("invalid close/volume; requires positive bounded integers")
            ticks.append(tick)
            clean.append(b)
        bar_quality=True
        if len(clean)<WINDOW:
            reasons.append("INSUFFICIENT_BARS");bar_quality=False
        if any(y-x!=60 for x,y in zip(ticks,ticks[1:])):
            reasons.append("BAR_GAP_OR_ORDER");bar_quality=False
        if ticks and ticks[-1]>now:
            reasons.append("FUTURE_BAR");bar_quality=False
        if ticks and now-ticks[-1]>MAX_BAR_AGE:
            reasons.append("STALE_BARS");bar_quality=False
        if bar_quality:
            features=calculate(clean);independent=oracle(clean)
            if features!=independent:
                reasons.append("ORACLE_DISAGREEMENT")
            if witness is not None and witness!=features:
                reasons.append("WITNESS_DISAGREEMENT")
        quote_age=None
        if quote is None:
            reasons.append("MISSING_QUOTE")
        else:
            keys(quote,"at bid_cents ask_cents")
            quote_age=now-stamp(quote["at"])
            if not integer(quote["bid_cents"],1,10**9) or not integer(quote["ask_cents"],1,10**9):
                raise ValueError("invalid quote cents")
            if quote["bid_cents"]>quote["ask_cents"]: reasons.append("CROSSED_QUOTE")
            if quote_age<0: reasons.append("FUTURE_QUOTE")
            elif quote_age>MAX_QUOTE_AGE: reasons.append("STALE_QUOTE")
        watch.append({"symbol":symbol,"features":features,"oracle":independent,"witness":witness,"quote_age_seconds":quote_age,
                      "bar_count":len(bars),"gates":reasons,"evidence_status":"blocked" if reasons else "reviewable synthetic evidence","disposition":"NO TRADE"})
        audit.append(trace_entry(n,symbol,reasons,features,independent,witness,digest,audit[-1]["sha256"] if audit else None))
    if not verify_trace(audit,digest): raise RuntimeError("audit integrity failed")
    eligible=[w for w in watch if w["oracle"] is not None]
    return {"label":"Synthetic replay only. No market, positions, accounts, connection or trading authority.",
            "source_sha256":digest,"as_of_utc":d["session_at"],"policy":{"quote_max_seconds_inclusive":MAX_QUOTE_AGE,"bar_max_seconds_inclusive":MAX_BAR_AGE,"bar_spacing_seconds":60,"minimum_bars":WINDOW,
                                                                   "no_trade_unconditional":True},
            "metrics":{"symbols":len(watch),"oracle_compared":len(eligible),
                       "oracle_exact":sum(x["features"]==x["oracle"] for x in eligible),"blocked_symbols":sum(bool(w["gates"]) for w in watch),
                       "no_trade":len(watch),"audit_verified":True},"watchlist":watch,"audit":audit}

def render(d):
    rows=[]
    for w in d["watchlist"]:
        fields=w["features"] or {}
        vals=(w["symbol"],fields.get("ema9_cents","Unavailable"),fields.get("close_weighted_vwap_cents","Unavailable"),
              ", ".join(w["gates"]) or "No evidence gate failed",w["disposition"])
        rows.append("<tr><th scope='row'>"+escape(str(vals[0]))+"</th>"+"".join("<td>"+escape(str(v))+"</td>" for v in vals[1:])+"</tr>")
    return ("<!doctype html><html lang='en'><meta charset='utf-8'><meta name='viewport' content='width=device-width'>"
            "<title>Q04 Fictional Evidence Workstation</title><style>body{font:16px system-ui;max-width:60rem;margin:2rem auto;padding:0 1rem;color:#182943;background:#f5f8fb}table{border-collapse:collapse;width:100%;background:white}th,td{padding:.75rem;border-bottom:1px solid #cad7e1;text-align:left}caption{text-align:left;font-weight:bold}</style>"
            "<h1>Q04 · Fictional Evidence Workstation</h1><p>Offline replay. All outcomes NO TRADE.</p>"
            f"<p>As of {escape(d['as_of_utc'])}. EMA and bar-close VWAP proxies are in cents.</p>"
            "<table><caption>Read-only synthetic watchlist</caption><thead><tr>"
            +"".join(f"<th scope='col'>{s}</th>" for s in ("Symbol","EMA9","VWAP proxy","Evidence gates","Disposition"))
            +"</tr></thead><tbody>"+"".join(rows)+"</tbody></table>"
            f"<p>Audit chain verified: {d['metrics']['audit_verified']}. Source SHA-256: <code>{d['source_sha256']}</code></p></html>")

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fixture",type=Path,default=DEFAULT)
    p.add_argument("--html",type=Path)
    a=p.parse_args(argv)
    try:
        x=run(a.fixture)
        if a.html:
            if a.html.resolve()==a.fixture.resolve(): raise ValueError("cannot overwrite fixture")
            a.html.write_text(render(x),encoding="utf-8")
        print(json.dumps(x,indent=2,allow_nan=False))
    except (ValueError,OSError,TypeError,RuntimeError) as e:
        print(f"Q04: {e}",file=sys.stderr);return 2
    return 0

if __name__=="__main__":
    raise SystemExit(main())
