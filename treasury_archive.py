"""Offline comparison of a fixed U.S. Treasury nominal CMT archive excerpt."""
import argparse
import csv
from decimal import Decimal
from hashlib import sha256
from html import escape
import io
import json
from pathlib import Path
import re

SOURCE = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?field_tdr_date_value_month=202204&type=daily_treasury_yield_curve"
DAYS = ("2022-04-01", "2022-04-04", "2022-04-05")
TENORS = ("4m", "2y", "5y", "10y")
DURATION = dict(zip(TENORS, (4, 24, 60, 120)))
PIN = "24aab133164220466c2fdd3196b35071f5ce684a905e5239568f27c9e7b6144f"
SCOPE = ("Archived nominal par yields only. These are interpolated constant-maturity "
         "rates, not returns, executable prices, forecasts, or recommendations.")

def load_archive():
    with Path(__file__).with_name("treasury_202204_excerpt.csv").open("rb") as f:
        raw = f.read(513)
    if len(raw) > 512 or sha256(raw).hexdigest() != PIN:
        raise ValueError("Pinned fixed archive cannot be verified.")
    reader = csv.DictReader(io.StringIO(raw.decode("ascii"), newline=""))
    data = list(reader)
    if reader.fieldnames != ["date", *TENORS] or [r.get("date") for r in data] != list(DAYS):
        raise ValueError("Unexpected archive dates or columns.")
    for r in data:
        for t in TENORS:
            if r[t] != "N/A" and not re.fullmatch(r"[0-9]{1,2}\.[0-9]{2}", r[t]):
                raise ValueError("Unexpected archive value.")
    return {r["date"]: r for r in data}

def spread(a,b):
    return None if "N/A" in (a,b) else int((Decimal(b)-Decimal(a))*100)

def compare(first, second, short, long):
    if first not in DAYS or second not in DAYS or first >= second:
        raise ValueError("Choose two distinct listed days, earlier first.")
    if short not in TENORS or long not in TENORS or DURATION[short] >= DURATION[long]:
        raise ValueError("Choose two distinct listed maturities, shorter first.")
    data = load_archive()
    rows = []
    for d in (first, second):
        a,b=data[d][short],data[d][long]
        def cell(value):
            return {"yield_pct":None if value=="N/A" else value,
                    "status":"source_not_available" if value=="N/A" else "published_nominal_cmt"}
        rows.append({"observation_day":d,"short":cell(a),"long":cell(b),"spread_long_minus_short_bp":spread(a,b)})
    x,y=[r["spread_long_minus_short_bp"] for r in rows]
    return {"scope":SCOPE,"schema":"q04-treasury-archive-v1","shorter_tenor":short,"longer_tenor":long,
            "observations":rows,"spread_change_second_minus_first_bp":None if x is None or y is None else y-x,
            "units":{"yield":"percent","spread_and_change":"basis points"},
            "provenance":{"agency":"U.S. Department of the Treasury","source_url":SOURCE,"excerpt_sha256":PIN,
                          "source_checked_utc_date":"2026-12-08","original_published_at":None,
                          "vintage":"Archival table excerpt checked later, not point-in-time publication evidence."}}

def render(result):
    def display(v):
        return "Unavailable" if v is None else str(v)
    def yield_cell(v):
        return "Unavailable (source N/A)" if v["yield_pct"] is None else v["yield_pct"]+"%"
    rows = "".join("<tr><th scope='row'>%s</th><td>%s</td><td>%s</td><td>%s</td></tr>" %
                   tuple(map(escape, (r["observation_day"], yield_cell(r["short"]), yield_cell(r["long"]),
                                     display(r["spread_long_minus_short_bp"]))))
                   for r in result["observations"])
    short,long=escape(result["shorter_tenor"]),escape(result["longer_tenor"])
    change=escape(display(result["spread_change_second_minus_first_bp"]))
    return ("<!doctype html><html lang='en'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            "<title>Archived Treasury par-yield comparison</title><style>body{font:1rem/1.5 system-ui;color:#172033;margin:2rem auto;padding:0 1rem;max-width:50rem}td,th{text-align:left;padding:.45rem;border-bottom:1px solid #657185}code{overflow-wrap:anywhere}</style>"
            "<main><h1>Archived Treasury par-yield comparison</h1><p>"+escape(SCOPE)+"</p><table>"
            "<caption>U.S. Treasury nominal rates on two selected archive dates</caption>"
            f"<thead><tr><th scope='col'>Observation day</th><th scope='col'>{short} yield</th><th scope='col'>{long} yield</th>"
            f"<th scope='col'>Long minus short (bp)</th></tr></thead><tbody>{rows}</tbody></table>"
            f"<p>Spread change, second minus first (bp): <strong>{change}</strong>.</p>"
            f"<p><a href='{escape(SOURCE,quote=True)}'>Treasury April 2022 archived table</a>. Excerpt SHA-256: <code>{PIN}</code>."
            " Original publication time unknown; missing rates are not zero. No returns or prediction.</p></main></html>")

def main():
    p=argparse.ArgumentParser(description=SCOPE,allow_abbrev=False)
    p.add_argument("--first",choices=DAYS, required=True)
    p.add_argument("--second",choices=DAYS, required=True)
    p.add_argument("--short",choices=TENORS,required=True)
    p.add_argument("--long",choices=TENORS,required=True)
    p.add_argument("--format",choices=("json","html"),default="json")
    a=p.parse_args()
    try:
        result=compare(a.first,a.second,a.short,a.long)
    except (OSError,ValueError) as e:
        p.exit(2,"Archive comparison refused: "+str(e)+"\n")
    print(render(result) if a.format=="html" else json.dumps(result,indent=2,sort_keys=True,allow_nan=False))

if __name__=="__main__":
    main()
