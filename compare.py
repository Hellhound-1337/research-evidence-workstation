"""Offline evidence inspection for the bundled fictional Q04 replay."""
import argparse
from collections import Counter
from decimal import Decimal
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import sys

import q04

PIN = "b40d1301055df36da6e2a84e82a47de780d03c895be98bcc43600a27e9672f52"
REASONS = {
    "INSUFFICIENT_BARS": "Too few completed bars to calculate indicators.",
    "BAR_GAP_OR_ORDER": "The supplied minute bars skip an interval or are out of sequence.",
    "FUTURE_BAR": "The last supplied bar is later than replay time.",
    "STALE_BARS": "The last supplied bar is too old at replay time.",
    "ORACLE_DISAGREEMENT": "The two indicator calculations disagree.",
    "WITNESS_DISAGREEMENT": "The fixture witness disagrees with the candidate calculation.",
    "MISSING_QUOTE": "No quote evidence was supplied.",
    "CROSSED_QUOTE": "The synthetic bid exceeds its ask.",
    "FUTURE_QUOTE": "The quote is later than replay time.",
    "STALE_QUOTE": "The quote is too old at replay time.",
}
UNCERTAINTY = "Fixture checks and calculation agreement are not confidence estimates. No outcome probabilities are estimated."


def quality(age, max_age):
    if age is None:
        return "missing"
    if age < 0:
        return "future"
    return "stale" if age > max_age else "fresh"


def comparison(x, y):
    if x is None or y is None:
        return {"state": "unavailable", "candidate_minus_reference_cents": None}
    return {"state": "agree" if x == y else "conflicting",
            "candidate_minus_reference_cents": {k: str(Decimal(x[k])-Decimal(y[k])) for k in x}}


def build(symbol=None):
    raw = q04.DEFAULT.read_bytes()
    if sha256(raw).hexdigest() != PIN:
        raise ValueError("Bundled synthetic fixture checksum mismatch.")
    baseline = q04.run(q04.DEFAULT)
    if baseline["source_sha256"] != PIN:
        raise ValueError("Bundled synthetic fixture changed during replay.")
    data = json.loads(raw)
    out = []
    policy = baseline["policy"]
    for i, (source, row, audit) in enumerate(zip(data["rows"], baseline["watchlist"], baseline["audit"], strict=True)):
        if symbol and symbol != row["symbol"]:
            continue
        bars, quote, gates = source["bars"], source["quote"], row["gates"]
        q_age = row["quote_age_seconds"]
        last = bars[-1] if bars else None
        b_age = q04.stamp(data["session_at"])-q04.stamp(last["at"]) if last else None
        out.append({
            "symbol": row["symbol"], "no_trade": True,
            "fixture_link": {"source": "fixtures/replay.json", "pointer": f"/rows/{i}",
                             "quote_pointer": f"/rows/{i}/quote", "bars_pointer": f"/rows/{i}/bars",
                             "witness_pointer": f"/rows/{i}/witness", "audit_sha256": audit["sha256"],
                             "previous_audit_sha256": audit["previous_sha256"]},
            "quote": {"last": quote, "age_seconds": q_age,
                      "freshness": quality(q_age, policy["quote_max_seconds_inclusive"]),
                      "integrity": "crossed" if "CROSSED_QUOTE" in gates else "uncrossed" if quote else "unavailable"},
            "bars": {"last_supplied": last, "count": len(bars), "age_seconds": b_age,
                     "freshness": quality(b_age, policy["bar_max_seconds_inclusive"]),
                     "sequence": "gap_or_order" if "BAR_GAP_OR_ORDER" in gates else "contiguous" if len(bars)>1 else "not_assessable",
                     "adequacy": "insufficient" if "INSUFFICIENT_BARS" in gates else "sufficient"},
            "indicators": {k: row[k] for k in ("features", "oracle", "witness")},
            "comparisons": {k: comparison(row["features"], row[k]) for k in ("oracle", "witness")},
            "vetoes": [{"code": g, "explanation": REASONS[g]} for g in gates],
            "uncertainty": UNCERTAINTY,
        })
    if not out:
        raise ValueError("Symbol is not in the bundled synthetic fixture.")
    return {"label": "Fictional replay only. NO TRADE on every row.", "as_of": data["session_at"],
            "source_link": "fixtures/replay.json", "source_sha256": PIN,
            "policy": policy, "shown": len(out),
            "veto_counts": dict(sorted(Counter(v["code"] for r in out for v in r["vetoes"]).items())),
            "rows": out}


def render(report):
    e = lambda value: escape(str(value), quote=True)
    def summary(label, item):
        age = item["age_seconds"]
        duration = "unavailable" if age is None else f"{age} s"
        return f"{label}: {item['freshness']} ({duration})"

    nav = "".join(f'<li><a href="#{e(r["symbol"])}">{e(r["symbol"])}</a></li>' for r in report["rows"])
    cards = []
    for r in report["rows"]:
        vals = r["indicators"]
        table = []
        for label, ref in (("Candidate","features"), ("Independent calculation","oracle"), ("Fixture witness","witness")):
            row = vals[ref] or {}
            table.append(f'<tr><th scope="row">{label}</th><td>{e(row.get("ema9_cents", "Unavailable"))}</td>'
                         f'<td>{e(row.get("close_weighted_vwap_cents", "Unavailable"))}</td>'
                         f'<td>{e(r["comparisons"].get(ref,{}).get("state","reference"))}</td></tr>')
        veto = "".join(f'<li><code>{e(v["code"])}</code> {e(v["explanation"])}</li>' for v in r["vetoes"])
        trace = r["fixture_link"]
        cards.append(f"""<article id="{e(r['symbol'])}"><h2>{e(r['symbol'])}</h2>
<p><strong>NO TRADE</strong> · {'Evidence blocked' if veto else 'No fixture veto; no trading authority'}</p>
<ul><li>{e(summary('Quote', r['quote']))}; {e(r['quote']['integrity'])}</li>
<li>{e(summary('Bars', r['bars']))}; {r['bars']['count']} bars, {e(r['bars']['sequence'])}, {e(r['bars']['adequacy'])}</li></ul>
<h3>Evidence vetoes</h3>{('<ul>'+veto+'</ul>') if veto else '<p>None.</p>'}
<table><caption>Indicator comparison · cents</caption><thead><tr><th scope="col">Reference</th><th scope="col">EMA9</th>
<th scope="col">Bar-close VWAP proxy</th><th scope="col">Comparison</th></tr></thead><tbody>{''.join(table)}</tbody></table>
<details><summary>Fixture pointers and unsigned audit hash</summary>
<p>From <code>{e(trace['source'])}</code>: quote <code>{e(trace['quote_pointer'])}</code>,
bars <code>{e(trace['bars_pointer'])}</code>, witness <code>{e(trace['witness_pointer'])}</code>.</p>
<p>Row hash: <code>{e(trace['audit_sha256'])}</code></p></details>
<p>{e(r['uncertainty'])}</p></article>""")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Q04 · Replay Evidence Comparison</title>
<style>body{{font:1rem/1.5 system-ui,sans-serif;background:#eef3f8;color:#172538;max-width:64rem;margin:auto;padding:1rem}}
article{{background:#fff;padding:1rem;margin:1.25rem 0;border:1px solid #a1b1c3;border-radius:.45rem}}
th,td{{padding:.35rem;text-align:left;border-bottom:1px solid #bac7d4}}table{{width:100%}}
caption{{text-align:left;font-weight:bold}}code{{overflow-wrap:anywhere}}nav ul{{display:flex;flex-wrap:wrap;gap:1rem 2rem}}
a{{color:#18467e}}:focus-visible{{outline:3px solid #13548a}}</style></head><body><main>
<h1>Q04 Replay Evidence Comparison</h1><p>{e(report['label'])}</p>
<p>Replay time: {e(report['as_of'])}. Quote limit: {report['policy']['quote_max_seconds_inclusive']} s;
bar limit: {report['policy']['bar_max_seconds_inclusive']} s; limits inclusive. Freshness is timing only, not completeness or integrity.</p>
<p>Bundled fixture checksum: <code>{e(report['source_sha256'])}</code></p>
<nav aria-label="Jump to synthetic symbol"><ul>{nav}</ul></nav>{''.join(cards)}</main></body></html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--symbol", help="Show one exact FICT identifier")
    parser.add_argument("--html", type=Path, help="Create a new offline HTML report; cannot overwrite any file")
    args = parser.parse_args()
    try:
        report = build(args.symbol)
        if args.html:
            with args.html.open("x", encoding="utf-8") as out:
                out.write(render(report))
        print(json.dumps(report, indent=2, allow_nan=False))
    except (ValueError, OSError, TypeError, RuntimeError) as error:
        print(f"Q04 compare: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
