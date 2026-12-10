"""Offline source research: aggregate filing facts and nominal Treasury yields only."""
import csv
from datetime import date, datetime
from decimal import Decimal, localcontext
import hashlib
import io
import json
from pathlib import Path
import re

import treasury_archive

MAX_SEC = 4_500_000
MAX_TREASURY = 200_000
BASE = Path(__file__).resolve().parent
CURATED = BASE / "fixtures" / "forge_msft_10k_facts.json"
APPLE = BASE / "fixtures" / "forge_aapl_10k_facts.json"
CURATED_PINS={
    CURATED.name:"8a5157efec77ec301c9f3096fee7ec01312dd7573327557e1bac2ba21e82db69",
    APPLE.name:"e57fa72db66edd80a48bc2f7f4a04779417e99b1c65bafab9b2424475798c2fb",
    "treasury_202204_excerpt.csv":"24aab133164220466c2fdd3196b35071f5ce684a905e5239568f27c9e7b6144f",
}
REPLAY_KEYS=("filings_source","filing_cutoff","rates_source","rate_cutoff","short","long","first","second","shock")


def pinned(path):
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=CURATED_PINS[path.name]:
        raise ValueError("The named curated source does not match its pinned fingerprint. No report was produced.")
    return raw


def canonical(doc):
    return json.dumps(doc,sort_keys=True,separators=(",",":"),allow_nan=False,ensure_ascii=True).encode()


def replay(doc):
    metadata=doc.get("reproducibility") if isinstance(doc,dict) else None
    if not isinstance(metadata,dict) or metadata.get("schema")!="q04-pinned-replay-2":
        raise ValueError("Use a current Q04 report with a pinned archive replay receipt.")
    if metadata.get("scope")!="bundled-archives":
        raise ValueError("Only bundled archives can be reproduced from this receipt. Local imports are not included.")
    cfg=metadata.get("controls")
    if not isinstance(cfg,dict) or set(cfg)!=set(REPLAY_KEYS) or any(not isinstance(v,str) or len(v)>32 for v in cfg.values()):
        raise ValueError("Invalid or incomplete archived control settings.")
    if cfg["filings_source"] not in ("curated","apple","watchlist") or cfg["rates_source"]!="archive":
        raise ValueError("A replay cannot substitute operator inputs or unapproved source modes.")
    expected=resolve(cfg|{"filing_json":"","rates_csv":""})
    if canonical(doc)!=canonical(expected):
        raise ValueError("Archived report does not match a fresh deterministic replay.")
    return expected

TENORS = {"1m":1,"2m":2,"3m":3,"4m":4,"6m":6,"1y":12,"2y":24,"3y":36,"5y":60,"7y":84,"10y":120,"20y":240,"30y":360}
OFFICIAL = {k: f"{v} Mo" if v < 12 else f"{v//12} Yr" for k,v in TENORS.items()}
TAGS = {"revenue":"RevenueFromContractWithCustomerExcludingAssessedTax","net_income":"NetIncomeLoss","assets":"Assets"}
ISO = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",re.ASCII)
ACC = re.compile(r"[0-9]{10}-[0-9]{2}-[0-9]{6}",re.ASCII)
RATE = re.compile(r"-?[0-9]{1,2}(?:\.[0-9]{1,4})?",re.ASCII)
WHOLE = re.compile(r"-?[0-9]{1,4}",re.ASCII)


def parse_date(s):
    if not isinstance(s,str) or not ISO.fullmatch(s):
        raise ValueError("Use an ISO date (YYYY-MM-DD).")
    result=date.fromisoformat(s)
    if not 1990 <= result.year <= 2099:
        raise ValueError("Supported dates are 1990–2099.")
    return result


def clean_json(raw):
    if len(raw)>MAX_SEC:
        raise ValueError("Filing JSON exceeds the 4,500,000 byte local limit.")
    def dedup(fields):
        out={}
        for k,v in fields:
            if k in out: raise ValueError("Filing JSON has duplicate object keys.")
            out[k]=v
        return out
    def nonfinite(_):
        raise ValueError("Non-finite JSON is not supported.")
    try:
        doc=json.loads(raw.decode("utf-8-sig"),object_pairs_hook=dedup,parse_constant=nonfinite)
    except (UnicodeError,RecursionError):
        raise ValueError("Filing JSON must be valid bounded UTF-8, without deep nesting.") from None
    if not isinstance(doc,dict):
        raise ValueError("Expected a SEC Companyfacts JSON object.")
    return doc


def filing_facts(raw):
    doc=clean_json(raw)
    cik=doc.get("cik")
    name=doc.get("entityName")
    if type(cik) is not int or not 0<cik<10_000_000_000 or not isinstance(name,str) or not 1<=len(name)<=150 or not name.isprintable():
        raise ValueError("Missing supported CIK or entity name.")
    xbrl=doc.get("facts")
    gaap=xbrl.get("us-gaap") if isinstance(xbrl,dict) else None
    if not isinstance(gaap,dict):
        raise ValueError("Expected SEC US-GAAP Companyfacts taxonomy.")
    candidates={}
    for metric,tag in TAGS.items():
        if tag not in gaap: continue
        meta=gaap[tag]
        units=meta.get("units") if isinstance(meta,dict) else None
        if not isinstance(units,dict): raise ValueError("Invalid Companyfacts unit map.")
        values=units.get("USD",[])
        if not isinstance(values,list) or len(values)>16_000: raise ValueError("Invalid USD fact array size or type.")
        for fact in values:
            if not isinstance(fact,dict): raise ValueError("Invalid Companyfacts observation.")
            if fact.get("form") not in ("10-K","10-K/A"): continue
            end=parse_date(fact.get("end"))
            filed=parse_date(fact.get("filed"))
            accn=fact.get("accn")
            if not isinstance(accn,str) or not ACC.fullmatch(accn) or filed<end:
                raise ValueError("Invalid SEC filing date or accession.")
            if metric=="assets":
                if "start" in fact: continue
                start=None
            else:
                start=parse_date(fact.get("start"))
                if not 330<=(end-start).days<=400: continue
            value=fact.get("val")
            if type(value) is not int or abs(value)>10**16:
                raise ValueError("USD values must be bounded integers.")
            key=(end,filed,accn)
            candidates.setdefault(key,{}).setdefault(metric,set()).add((start,value))
    return cik, name, candidates


def round_pct(num,den):
    if den is None or den <= 0 or num is None: return None
    with localcontext() as ctx:
        ctx.prec=40
        return str((Decimal(num)*100/Decimal(den)).quantize(Decimal(".001")))


def company(raw, cutoff, source, limit=8):
    cik,name,candidates=filing_facts(raw)
    visible={}
    for (end,filed,accn), metrics in candidates.items():
        if filed>cutoff: continue
        visible.setdefault(end,[]).append((filed,accn,metrics))
    result=[]
    for end, filings in sorted(visible.items(),reverse=True)[:limit][::-1]:
        latest=max(f[0] for f in filings)
        peers=[(a,m) for f,a,m in filings if f==latest and any(k in m for k in ("revenue","net_income"))]
        if not peers:
            peers=[(a,m) for f,a,m in filings if f==latest]
        accession,metrics=peers[0] if len(peers)==1 else (None,{})
        cells={}
        for key in TAGS:
            values=metrics.get(key,set())
            if len(values)==1:
                start,value=next(iter(values))
                cells[key]={"state":"observed","usd":value,"period_start": start.isoformat() if start else None}
            elif values or len(peers)>1:
                cells[key]={"state":"ambiguous","usd":None,"period_start":None}
            else:
                cells[key]={"state":"not_present","usd":None,"period_start":None}
        rev,net=(cells[k] for k in ("revenue","net_income"))
        margin=round_pct(net["usd"],rev["usd"]) if rev["period_start"] and rev["period_start"]==net["period_start"] else None
        root=f"https://www.sec.gov/Archives/edgar/data/{cik}/{(accession or '').replace('-','')}/"
        result.append({"period_end":end.isoformat(),"filed":latest.isoformat(),"accession":accession,
                       "source_record":root+f"{accession}-index.htm" if accession else None,
                       "facts":cells,"net_margin_pct":margin,
                       "margin_state":"same_accession_and_duration" if margin is not None else "unavailable"})
    last=date.fromisoformat(result[-1]["period_end"]) if result else None
    age=(cutoff-last).days if last else None
    return {"entity_name":name,"cik":cik,"taxonomy":"us-gaap","source":source,
            "source_sha256":hashlib.sha256(raw).hexdigest(),"asof_filing_date_inclusive":cutoff.isoformat(),
            "age_since_latest_period_days":age,"freshness":"missing_at_cutoff" if age is None else "older_than_460_days" if age>460 else "within_annual_recency_threshold",
            "rule":"Most recent visible filing date per period; no mixing accessions, noncomparable durations, or units. Recency threshold is descriptive, not a guarantee.",
            "rows":result}


def treasury(raw, cutoff, short, long, first, second, shock):
    if len(raw)>MAX_TREASURY: raise ValueError("Treasury CSV exceeds 200,000 bytes.")
    if short not in TENORS or long not in TENORS or TENORS[short]>=TENORS[long]:
        raise ValueError("Select distinct maturities in increasing order.")
    try:
        reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig"),newline=""),strict=True)
        headers=reader.fieldnames or []
        header_keys=set(headers)
        official_headers={"Date",*OFFICIAL.values()}
        compact_headers={"date",*TENORS}
        if header_keys & official_headers and header_keys & compact_headers:
            raise ValueError("Mixed Treasury CSV layouts. Use either Date with spaced tenor labels (2 Yr, 10 Yr) or date with compact tenor labels (2y, 10y), not both. No report or scenario generated.")
        official="Date" in header_keys
        id_key="Date" if official else "date"
        selected=(OFFICIAL[short],OFFICIAL[long]) if official else (short,long)
        if len(header_keys)!=len(headers) or not {id_key,*selected} <= header_keys:
            raise ValueError("Treasury CSV does not have unique date and selected tenor columns.")
        rows={}
        for i,r in enumerate(reader,1):
            if None in r or any(v is None for v in r.values()) or i>4500:
                raise ValueError("Invalid Treasury CSV row or record limit.")
            text=r[id_key]
            d=parse_date(datetime.strptime(text,"%m/%d/%Y").date().isoformat()) if official and re.fullmatch(r"[0-9]{2}/[0-9]{2}/[0-9]{4}",text) else parse_date(text)
            if d in rows: raise ValueError("Duplicate observation date in Treasury CSV.")
            out=[]
            for column in selected:
                v=r[column].strip()
                if v in ("", "N/A"): out.append(None)
                elif RATE.fullmatch(v) and Decimal("-10")<=Decimal(v)<=Decimal("50"): out.append(Decimal(v))
                else: raise ValueError("Selected Treasury values must be bounded nominal percentages or missing.")
            rows[d]=out
    except (csv.Error,UnicodeError):
        raise ValueError("Treasury source must be valid UTF-8 CSV.") from None
    available=sorted(k for k in rows if k<=cutoff)
    if first and first>cutoff or second and second>cutoff:
        raise ValueError("Selected Treasury observations must not exceed the observation cutoff.")
    # Omitted dates can resolve only to existing dated rows, not guessed calendar days or nearest values.
    later=[d for d in available if first is None or d>first]
    b=second if second is not None else (later[-1] if later else None)
    before=[d for d in available if b is not None and d<b]
    a=first if first is not None else (before[-1] if before else None)
    if a and b and a>=b:raise ValueError("Choose two dates in chronological order.")
    def row(d,role,requested):
        if d is None:
            return {"selection_role":role,"selection_basis":"unresolved","date":None,
                    "source_status":"no_observation_resolved","short_yield_pct":None,"long_yield_pct":None,"spread_bp":None}
        x,y=rows.get(d,(None,None))
        status="date_not_in_import" if d not in rows else "selected_tenor_missing" if x is None or y is None else "available_in_import"
        return {"selection_role":role,"selection_basis":"explicit-date" if requested else "resolved-from-observations",
                "date":d.isoformat(),"source_status":status,
                "short_yield_pct":str(x) if x is not None else None,"long_yield_pct":str(y) if y is not None else None,
                "spread_bp":str((y-x)*100) if x is not None and y is not None else None}
    selections=[row(a,"first",first),row(b,"second",second)]
    complete=all(r["spread_bp"] is not None for r in selections)
    spreads=[Decimal(r["spread_bp"]) for r in selections] if complete else None
    newest=available[-1] if available else None
    age=(cutoff-newest).days if newest else None
    return {"units":"nominal yield percent; 1 percentage point = 100 basis points",
            "source_sha256":hashlib.sha256(raw).hexdigest(),"asof_observation_date_inclusive":cutoff.isoformat(),
            "freshness":"no_observation_by_cutoff" if age is None else
                         "older_than_7_calendar_days" if age>7 else "within_7_calendar_days",
            "age_since_latest_imported_observation_days":age,"latest_imported_observation":newest.isoformat() if newest else None,
            "matched_observations":len(available),"short_tenor":short,"long_tenor":long,
            "rows":[r for r in selections if r["date"] is not None],
            "selection":{"state":"comparable_two_observations" if complete else "incomplete_pair",
                         "roles":selections,"rule":"Both selected dates and tenors must exist. No nearest-date substitution or forward fill."},
            "spread_change_bp":str(spreads[1]-spreads[0]) if complete else None,
            "long_yield_scenario_bp":shock,"scenario_second_spread_bp":str(spreads[1]+shock) if complete else None,
            "vintage":"Observation-date filter only. Original publication times or revisions are not verified."}


def compare_issuer(summary):
    """Within-issuer revenue change only for two adjacent comparable visible periods."""
    rows=summary['rows']
    base={'cik':summary['cik'],'entity':summary['entity_name'],'state':summary['freshness'],
          'latest':rows[-1] if rows else None,'preceding':rows[-2] if len(rows)>=2 else None,
          'revenue_change_pct':None,'comparison_state':'missing-adjacent-comparable-periods'}
    if len(rows)<2:
        return base
    a,b=rows[-2:]
    old=a['facts']['revenue'];new=b['facts']['revenue']
    if not all(x['period_start'] and x['usd'] is not None and x['usd']>0 for x in (old,new)):
        return base
    last,end=parse_date(a['period_end']),parse_date(b['period_end'])
    old_start,start=parse_date(old['period_start']),parse_date(new['period_start'])
    if (start-last).days!=1 or abs((last-old_start).days-(end-start).days)>7:
        return base
    base.update(revenue_change_pct=round_pct(new['usd']-old['usd'],old['usd']),
                comparison_state='adjacent-within-issuer-periods-within-seven-days')
    return base


def resolve(fields):
    f=fields
    sec_type,rate_type=f["filings_source"],f["rates_source"]
    if sec_type not in ("curated","apple","watchlist","operator") or rate_type not in ("archive","operator"):
        raise ValueError("Unknown source selection.")
    if sec_type!="operator" and f["filing_json"].strip() or rate_type=="archive" and f["rates_csv"].strip():
        raise ValueError("Select the local import option for pasted material, or clear that input.")
    cutoff=parse_date(f["filing_cutoff"])
    treasury_cutoff=parse_date(f["rate_cutoff"])
    short,long=f["short"],f["long"]
    first=parse_date(f["first"]) if f["first"] else None
    second=parse_date(f["second"]) if f["second"] else None
    shock=f["shock"]
    if not WHOLE.fullmatch(shock) or not -500<=int(shock)<=500:
        raise ValueError("Hypothetical long-yield shift must be a whole number from −500 to 500 bp.")
    loaded=([CURATED,APPLE] if sec_type=="watchlist" else
            [APPLE if sec_type=="apple" else CURATED] if sec_type!="operator" else [])
    issuer_reports=[company(pinned(path),cutoff,"SEC filing-table factual excerpt") for path in loaded]
    for dossier in issuer_reports:
        dossier["reconstruction"]="Sparse numerical transcription of two EDGAR filings, not fetched Companyfacts."
        if dossier["cik"]==320193:
            public_docs={"0000320193-25-000079":"aapl-20250927.htm",
                         "0000320193-26-000026":"aapl-20260926.htm"}
            for row in dossier["rows"]:
                accession=row["accession"]
                if accession in public_docs:
                    root=f"https://www.sec.gov/Archives/edgar/data/320193/{accession.replace('-','')}/"
                    row["source_record"]=root+accession+"-index.html"
                    row["filing_table"]=root+public_docs[accession]
    sec=issuer_reports[0] if issuer_reports else company(f["filing_json"].encode("utf-8"),cutoff,
        "Operator-imported SEC Companyfacts-shaped JSON; source not independently authenticated")
    if rate_type=="archive":
        treasury_archive.load_archive()
        rates_raw=pinned(BASE/"treasury_202204_excerpt.csv")
    else: rates_raw=f["rates_csv"].encode("utf-8")
    rates=treasury(rates_raw,treasury_cutoff,short,long,first,second,int(shock))
    rates["source"]="U.S. Treasury April 2022 nominal par yield excerpt" if rate_type=="archive" else "Operator-imported Treasury-shaped CSV; source not independently authenticated"
    if rate_type=="archive": rates["source_url"]=treasury_archive.SOURCE
    out={"schema":"q04-forge-readonly-1","mode":"NO TRADE · Research only",
            "company":sec,"treasury":rates,
            "separation":"The sources have separate date axes. No causal link, price signal, valuation, investment advice, order or account access."}

    if sec_type=="watchlist":
        out['watchlist']={'filing_cutoff':cutoff.isoformat(),'issuers':issuer_reports,
                          'summary':[compare_issuer(x) for x in issuer_reports],
                          'scope':'Common filing cutoff, different fiscal year ends. Changes are within issuer, not rankings. Treasury has its own observation-only cutoff.'}
    can_replay=sec_type!="operator" and rate_type=="archive"
    out["reproducibility"]={"schema":"q04-pinned-replay-2","scope":"bundled-archives" if can_replay else "local-import-not-replayable",
                            "controls":{k:f[k] for k in REPLAY_KEYS},
                            "contains_source_data":False,"signature":"none"}
    return out
