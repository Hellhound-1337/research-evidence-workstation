"""Q04 source research presentation, rendered locally without remote assets."""
from html import escape

import session_review

DEFAULT={"filings_source":"curated","filing_cutoff":"2026-07-29","filing_json":"",
         "rates_source":"archive","rate_cutoff":"2022-04-05","rates_csv":"",
         "short":"2y","long":"10y","first":"2022-04-01","second":"2022-04-05","shock":"25"}
STYLE="""
:root{color-scheme:dark;--bg:#081824;--panel:#112b3b;--ink:#edf7ff;--dim:#bdd1df;--line:#466580;--accent:#6ce7cd}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:1rem/1.55 system-ui,sans-serif}
main,.container{max-width:77rem;margin:auto;padding:1.2rem}.masthead{border-bottom:1px solid var(--line);background:#102339}
h1,h2,p{margin-top:0}h1{font-size:clamp(1.7rem,4.5vw,3.2rem);letter-spacing:-.05em;margin-bottom:.35rem}h2{font-size:1.35rem}
p,small{color:var(--dim)}a{color:var(--accent)}small{display:block}.over{color:var(--accent);letter-spacing:.12em;font-weight:800}
.panel{padding:1.15rem;border:1px solid var(--line);background:var(--panel);margin-bottom:1rem;border-radius:.75rem;min-width:0;overflow-wrap:anywhere}
.cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,25rem),1fr));gap:1rem}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,12rem),1fr));gap:.6rem}
label,legend{display:block;font-weight:700}fieldset{margin:0;border:1px solid var(--line);border-radius:.5rem;padding:.7rem;min-width:0}
input,select,textarea,button{font:inherit;color:inherit;background:#0a1c2b;border:1px solid #6d899c;border-radius:.35rem;padding:.45rem}
input,select,textarea{width:100%;min-height:2.6rem}textarea{font:1rem ui-monospace,monospace;resize:vertical}
button{font-weight:750;cursor:pointer;padding:.55rem .7rem;margin:.65rem .3rem .1rem 0;border-color:var(--accent)}button.primary{background:var(--accent);color:#0b251f}
:focus-visible{outline:3px solid #ffda80;outline-offset:3px}.scroll{overflow:auto;max-width:100%}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;text-align:right}
td,th{padding:.3rem .5rem;border-bottom:1px solid var(--line);white-space:nowrap}th:first-child,caption{text-align:left}caption{padding-bottom:.5rem}
.flag{color:#ffe6a5;border:1px solid #cba64f;padding:.2rem .6rem;border-radius:9rem;font-weight:800}
.error{color:#ffe0db;background:#492b2c;border-left:3px solid #ff987e;padding:.7rem}.soft{margin:.6rem 0}summary{cursor:pointer;font-weight:650}
svg{display:block;width:100%;max-height:11rem;margin-bottom:.4rem}svg .num{fill:var(--accent)}svg .compare{fill:#94baff}
.skip{position:absolute;transform:translateY(-130%)}.skip:focus{position:static;transform:none}
@media(max-width:36rem){main,.container{padding:.85rem}.panel{padding:.85rem}td,th{padding:.3rem .4rem}}
"""


def form(fields=None, result=None, error="", *, session_fields=None, session_result=None, session_error=""):
    f=fields or DEFAULT
    v={k:escape(x,quote=True) for k,x in f.items()}
    def input_for(k,title,typ="text"):
        return f'<div><label for="{k}">{title}</label><input type="{typ}" id="{k}" name="{k}" value="{v[k]}" maxlength="32"></div>'
    def select(k,title,options):
        content="".join(f'<option value="{id}"{" selected" if f[k]==id else ""}>{label}</option>' for id,label in options)
        return f'<div><label for="{k}">{title}</label><select id="{k}" name="{k}">{content}</select></div>'
    def importer(k, name, extension, accept, file_kind):
        return f'<details{" open" if f[k]=="operator" else ""}><summary>Import a local {extension} file</summary><label for="{name}_file">Select {extension}</label><input type="file" id="{name}_file" accept="{accept}"><small id="{name}_status" role="status">Or paste {extension} content below.</small><label for="{file_kind}">{extension} text</label><textarea id="{file_kind}" name="{file_kind}" rows="6">{v[file_kind]}</textarea></details>'
    filings=select("filings_source","Filing source",[("curated","Microsoft · two archived 10-K filings"),("apple","Apple · two archived 10-K filings"),("watchlist","Watchlist · Microsoft and Apple"),("operator","Operator SEC Companyfacts JSON")])+input_for("filing_cutoff","Filing-date cutoff","date")+importer("filings_source","filing","JSON",".json,application/json","filing_json")
    rates=select("rates_source","Rate source",[("archive","U.S. Treasury · April 2022 excerpt"),("operator","Operator Treasury CSV")])+input_for("rate_cutoff","Observation-date cutoff","date")+importer("rates_source","rates","CSV",".csv,text/csv","rates_csv")
    tenors=[(m,m) for m in ("1m","2m","3m","4m","6m","1y","2y","3y","5y","7y","10y","20y","30y")]
    controls=select("short","Short tenor",tenors)+select("long","Long tenor",tenors)+input_for("first","First date (optional)","date")+input_for("second","Second date (optional)","date")+input_for("shock","Hypothetical long-yield shift (bp)")
    alert=f'<p class="error" role="alert">{escape(error)}</p>' if error else ""
    analysis=render(result) if result else '<section class="panel"><h2>Ready to inspect</h2><p>Run the published-data excerpts or supply authorized local SEC Companyfacts JSON and a Treasury CSV.</p></section>'
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Quantitative Research Workstation | Q04</title><script defer src="/local-files.js"></script><style>{STYLE}</style></head>
<body><a class="skip" href="#main">Skip to research tools</a><header class="masthead"><div class="container"><div class="over">Q04 · QUANTITATIVE RESEARCH</div>
<h1>Quantitative Research Workstation</h1><p><span class="flag">NO TRADE</span> · Inspect dated filing evidence and separate yield-curve context. No account or execution connection.</p>
<nav aria-label="Research views"><a href="#inputs">Configure</a> · <a href="#results">Evidence</a> · <a href="#session-review">Session and indicators</a> · <a href="/legacy">Earlier archive</a></nav></div></header>
<main id="main"><section class="panel" id="inputs"><h2>1 · Select independent evidence windows</h2>{alert}
<form method="post" action="/run" autocomplete="off"><div class="cols"><fieldset><legend>Company fundamentals</legend>{filings}</fieldset>
<fieldset><legend>Treasury curve</legend>{rates}<div class="grid">{controls}</div></fieldset></div>
<button class="primary">Run research</button><button formaction="/report.json">Export research JSON</button>
<p>All research inputs are shown above. Company cutoff is inclusive by EDGAR filing date, not intraday. Treasury cutoff is observation date, not availability at an earlier point in time. Inputs are not stored on the server.</p></form></section>
<div id="results">{analysis}</div>{session_panel(session_fields,session_result,session_error)}</main></body></html>
"""


def wrap(id, caption, columns, rows):
    heads="".join(f'<th scope="col">{escape(h)}</th>' for h in columns)
    body="".join(f'<tr><th scope="row">{escape(str(row[0]))}</th>'+''.join(f'<td>{escape(str(v))}</td>' for v in row[1:])+'</tr>' for row in rows)
    return f'<div class="scroll" tabindex="0" role="region" aria-labelledby="{id}"><table><caption id="{id}">{escape(caption)}</caption><thead><tr>{heads}</tr></thead><tbody>{body}</tbody></table></div>'


def number(cell):
    return f'{cell["usd"]/10**9:,.3f}' if cell["usd"] is not None else cell["state"].replace("_"," ")


def show(value):
    return value if value is not None else "Unavailable"


def render_company(co, title, index):

    data=co["rows"]
    company_rows=[(r["period_end"],r["filed"],*(number(r["facts"][k]) for k in ("revenue","net_income","assets")),
                   show(r["net_margin_pct"]),show(r["accession"])) for r in data]
    table=wrap("evidence-table"+str(index),"USD billions except margin (percent)",["Period end","Filing date","Revenue","Net income","Assets","Net margin %","Accession"],company_rows)
    values=[r["facts"]["revenue"]["usd"] for r in data]
    chart=""
    if any(x is not None and x>0 for x in values):
        scale=max(x for x in values if x is not None and x>0)
        bars=[]
        w=560/len(values)
        for i,v in enumerate(values):
            if v is None or v<=0: continue
            h=90*v/scale
            bars.append(f'<rect class="num" x="{25+i*w:.3f}" y="{107-h:.3f}" height="{h:.3f}" width="{.78*w:.3f}"/>')
        chart=f'<svg viewBox="0 0 600 112" role="img" aria-label="Positive annual revenue by period, with exact figures and missing/nonpositive facts in the table"><path d="M15 107H597" stroke="#7891a6"/>{"".join(bars)}</svg>'
    records="".join(f'<li>{escape(r["period_end"])} · <a href="{escape(r["source_record"],quote=True)}">EDGAR filing index</a>'+
                    (f' · <a href="{escape(r["filing_table"],quote=True)}">10-K statements</a>' if r.get("filing_table") else "")+
                    '</li>' for r in data if r["source_record"])
    return f"""<section class="panel"><h2>{escape(title)} · {escape(co["entity_name"])}</h2>
<p>{escape(co["source"])} · CIK {co["cik"]:010d} · through {co["asof_filing_date_inclusive"]} · {escape(co["freshness"].replace("_"," "))}</p>
{chart}{table if data else "<p>No qualifying annual fact filing was visible in this input by that cutoff.</p>"}
<details><summary>Filing provenance</summary><ul>{records}</ul><p>Input SHA-256 <code>{co["source_sha256"]}</code></p><p>{escape(co["rule"])}</p></details></section>"""


def render(result):
    rates=result["treasury"]
    on=result.get("watchlist")
    if on:
        watchrows=[]
        for row in on["summary"]:
            last=row["latest"]
            watchrows.append((row["entity"],last["period_end"] if last else "Missing at cutoff",
                              last["filed"] if last else "Unavailable",
                              show(row["revenue_change_pct"]),row["state"].replace("_"," ")))
        overview=wrap("watchlist-head","Within-issuer revenue comparison; no ranking",
                      ["Issuer","Fiscal period end","Filing date","Revenue change %","Evidence state"],watchrows)
        companies=(f'<section class="panel"><h2>2 · Archived filing watchlist</h2><p>{escape(on["scope"])}</p>{overview}</section>'+
                   "".join(render_company(issuer,"Filing evidence",index) for index,issuer in enumerate(on["issuers"])))
    else:
        companies=render_company(result["company"],"2 · Company filings","")
    rr=[(r["selection_role"].capitalize(),show(r["date"]),show(r["short_yield_pct"]),show(r["long_yield_pct"]),
         show(r["spread_bp"]),r["source_status"].replace("_"," "),r["selection_basis"].replace("-"," "))
        for r in rates["selection"]["roles"]]
    curves=(wrap("rates-table","Nominal percentages; spread = long minus short",["Selection","Observation","Short yield %","Long yield %","Spread bp","Source state","How selected"],rr)
            if rr else "<p>No imported Treasury observation available by that date.</p>")
    blocked='<p role="status">Spread change and hypothetical shift withheld. Both selected rows need both tenor values; no date or missing value is substituted.</p>'
    calc=(f'<p>Spread change: <strong>{show(rates.get("spread_change_bp"))} bp</strong>. With {rates.get("long_yield_scenario_bp","—")} bp shifted onto the second long yield only: <strong>{show(rates.get("scenario_second_spread_bp"))} bp</strong>.</p>' if rates["selection"]["state"]=="comparable_two_observations" else blocked)
    replay=result.get("reproducibility",{}).get("scope")=="bundled-archives"
    note=("This archive export saves the selected controls and can be verified with the offline --replay-report command."
          if replay else "This report uses local inputs. Source material is not included, so the archive-only replay does not accept it.")
    return f"""{companies}
<section class="panel"><h2>3 · Treasury rate context</h2>
<p>{escape(rates["source"])} · through {rates["asof_observation_date_inclusive"]} · {escape(rates["freshness"].replace("_"," "))} (archive cutoff, not live freshness).</p>
{curves}{calc}<p>The hypothetical rate shift is arithmetic only, not a valuation, repricing or forecast. An unreported yield remains unavailable.</p>
<details><summary>Rate provenance</summary><p>Input SHA-256 <code>{rates["source_sha256"]}</code></p><p>{escape(rates.get("vintage","No vintage information available."))}</p></details>
</section><section class="panel"><span class="flag">NO TRADE</span><p class="soft">{escape(result["separation"])}</p><p>{escape(note)}</p></section>"""


def session_panel(fields=None,result=None,error=""):
    f=session_review.DEFAULT|session_review.CONTEXT_DEFAULT|(fields or {})
    e=lambda v:escape(str(v),quote=True)
    opts="".join(f'<option value="{key}"{" selected" if f["session_source"]==key else ""}>{label}</option>'
                 for key,label in (("off","Off"),("fictional","Two bundled fictional sessions"),("operator","Authorized local JSON")))
    ctxopts="".join(f'<option value="{key}"{" selected" if f["context_mode"]==key else ""}>{label}</option>'
                    for key,label in (("off","Off"),("retained","Show retained SEC and Treasury evidence")))
    message=f'<p role="alert" class="error">{e(error)}</p>' if error else ""
    report="" if result is None else '<p role="status">Session review is off. Nothing measured or exported from a source.</p>'
    if result and result["mode"]!="off":
        def row(r):
            ind=r.get("indicators") or {}
            return [r["symbol"],r["state"],show(r["quote_age_seconds"]),show(r["bar_age_seconds"]),
                    show(ind.get("ema9_cents")),show(ind.get("close_weighted_vwap_cents")),
                    show(r["independent_parity"]),show(r["anchor_mid_cents"]),show(r["scenario_mid_cents"]),
                    show(r["scenario_delta_cents"]),", ".join(r["gates"]) or "None"]
        table=wrap("session-table","Selected evidence and exact hypothetical arithmetic; price units are cents",
                   ["Symbol","Evidence","Quote age s","Bar age s","EMA9","Close/volume proxy","Indicator parity","Quote midpoint",
                    "Scenario midpoint","Delta cents","Gates"],[row(x) for x in result["rows"]])
        report=(f'<h3>Session result · {e(result["controls"]["session_id"])}</h3><p>{e(result["as_of_utc"])} · {e(result["scope"])} '
                f'· NO TRADE. Shift: {e(result["controls"]["shock_bp"])} bp.</p>{table}<p>{e(result["policy"]["scenario"])}</p>'
                f'<details><summary>Audit and source limits</summary><p>{e(result["limitations"])}</p>'
                f'<p>Source SHA-256 <code>{e(result["source_sha256"])}</code></p>'
                f'<p>{len(result["audit"])} linked reviewed rows. Chain end <code>{e(result["audit"][-1]["sha256"])}</code>. Unsigned; source-linked, not source authentication.</p></details>')
        if result.get("retained_context"):
            report+=retained_context_panel(result["retained_context"])
    return f"""<section class="panel" id="session-review"><h2>4 · Session and indicator review</h2>
<p>Select a session and compare a declared watchlist. The historical clock is part of the source, not the current time.
EMA9 uses the supplied contiguous closes; the close-and-volume weighted result is a bar proxy, not trade-level VWAP.</p>
{message}<form method="post" action="/session#session-output" autocomplete="off">
<div class="grid"><label for="session_source">Session source<select id="session_source" name="session_source">{opts}</select></label>
<label for="session_id">Exact session ID<input id="session_id" name="session_id" maxlength="16" value="{e(f["session_id"])}"></label>
<label for="watch">Symbols (comma separated)<input id="watch" name="watch" maxlength="512" value="{e(f["watch"])}"></label>
<label for="shock_bp">Hypothetical midpoint shift (bp)<input id="shock_bp" name="shock_bp" maxlength="4" value="{e(f["shock_bp"])}"></label></div>
<fieldset><legend>Independent retained source context</legend><div class="grid">
<label for="context_mode">Include archived filing and rate evidence<select id="context_mode" name="context_mode">{ctxopts}</select></label>
<label for="context_filing_date">EDGAR filing date cutoff<input type="date" id="context_filing_date" name="context_filing_date" value="{e(f["context_filing_date"])}"></label>
<label for="context_rate_date">Treasury observation date cutoff<input type="date" id="context_rate_date" name="context_rate_date" value="{e(f["context_rate_date"])}"></label></div>
<p>Use the two retained issuers and up to two latest selected 2-year and 10-year observations by the rate cutoff. No fallback, linked event, or scenario applied to these archives.</p></fieldset>
<p>Bundled IDs: <strong>FRIDAY</strong> and <strong>MONDAY</strong>. Leave symbols blank to display that session’s entire watchlist.</p>
<details{" open" if f["session_source"]=="operator" else ""}><summary>Import a local session JSON</summary>
<label for="review_file">Choose session JSON</label><input type="file" id="review_file" accept=".json,application/json">
<small id="review_status" role="status">Choose a file or paste the documented format below.</small>
<label for="session_text">Session source JSON</label><textarea id="session_text" name="session_text" rows="5" maxlength="256000">{e(f["session_text"])}</textarea>
<a href="/session-example.json" download>Fictional session format</a></details>
<button class="primary">Run session review</button><button formaction="/session.json">Export session evidence JSON</button></form>
<div id="session-output" tabindex="-1">{report}</div></section>"""


def retained_context_panel(ctx):
    f=ctx["filings"]; t=ctx["treasury"]
    control=ctx["controls"]
    company=[]
    for row in f["summary"]:
        latest=row["latest"]
        company.append([row["entity"], latest["period_end"] if latest else "Unavailable",latest["filed"] if latest else "Unavailable",
                        number(latest["facts"]["revenue"]) if latest else "Unavailable",
                        row["state"].replace("_"," ")])
    rates=[[show(r["date"]),show(r["short_yield_pct"]),show(r["long_yield_pct"]),show(r["spread_bp"]),
            r["source_status"].replace("_"," ")] for r in t["selection"]["roles"]]
    ctable=wrap("context-filings","Retained EDGAR filing facts — USD billions where shown",
                ["Issuer","Fiscal period","Filing date","Revenue","Evidence state"],company)
    rtable=wrap("context-rates","Retained US Treasury nominal par yields — not prices or returns",
                ["Observation","2y yield %","10y yield %","Spread bp","Evidence state"],rates)
    pins="".join('<li>'+escape(row["entity_name"])+' SHA-256 <code>'+escape(row["source_sha256"])+'</code></li>' for row in f["issuers"])
    ratepin=escape(t["source_sha256"])
    observed="Observed spread change: "+str(t["spread_change_bp"])+" bp." if t["spread_change_bp"] is not None else (
             "Observed spread change withheld: the selected pair is incomplete.")
    return (f'<section aria-labelledby="context-title"><h3 id="context-title">Independent retained source context</h3>'
            f'<p>{escape(ctx["separation"])}</p><p>EDGAR filing cutoff {escape(control["context_filing_date"])}; '
            f'Treasury observation cutoff {escape(control["context_rate_date"])}. Both are inclusive but neither verifies original availability.</p>'
            f'{ctable}{rtable}<p>{escape(observed)}</p><details><summary>Exact archive source fingerprints</summary>'
            f'<ul>{pins}<li>US Treasury SHA-256 <code>{ratepin}</code></li></ul></details></section>')
