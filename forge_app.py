"""Q04 read-only loopback browser plus local JSON/CSV research CLI."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs

import forge_sources as sources
from forge_ui import DEFAULT, form
import session_review as sessions

HERE=Path(__file__).resolve().parent
LEN_LIMIT=3*(sources.MAX_SEC+sources.MAX_TREASURY)+8192
CSP="default-src 'none'; style-src 'unsafe-inline'; script-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"


def dump(data):
    return json.dumps(data,indent=2,allow_nan=False)+"\n"


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup(); self.request.settimeout(8)
    def log_message(self,*_): pass
    def reply(self,status,text,mime="text/html; charset=utf-8",attachment=False):
        content=text.encode("utf-8")
        self.send_response(status)
        for k,v in {"Content-Type":mime,"Content-Length":str(len(content)),"Cache-Control":"no-store",
                    "Content-Security-Policy":CSP,"Referrer-Policy":"same-origin","X-Content-Type-Options":"nosniff"}.items():
            self.send_header(k,v)
        if attachment:
            filename="q04-research.json" if attachment is True else attachment
            self.send_header("Content-Disposition",f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(content)
    def trusted(self):
        host=f"127.0.0.1:{self.server.server_port}"
        if self.headers.get_all("Host")!=[host] or (self.headers.get_all("Origin") or []) not in ([],[f"http://{host}"]) or self.headers.get("Sec-Fetch-Site")=="cross-site":
            self.reply(403,form(error="Use the exact loopback address shown in the terminal."))
            return False
        return True
    def do_GET(self):
        if not self.trusted():return
        if self.path=="/":self.reply(200,form())
        elif self.path=="/session-example.json":
            try:
                raw=sessions.bundled().decode("utf-8")
            except (ValueError,OSError):
                self.reply(404,form(session_error="The pinned fictional source is unavailable."))
                return
            self.reply(200,raw,"application/json; charset=utf-8",attachment="q04-fictional-sessions.json")
        elif self.path=="/legacy":self.reply(200,(HERE/"evidence/comparison.html").read_text(encoding="utf-8"))
        elif self.path=="/local-files.js":self.reply(200,(HERE/"forge_local_files.js").read_text(encoding="utf-8"),"text/javascript; charset=utf-8")
        else:self.reply(404,form(error="No such research page."))
    def do_POST(self):
        if not self.trusted():return
        if self.path in ("/session","/session.json"):
            self.review_session();return
        if self.path not in ("/run","/report.json"):
            self.reply(404,form(error="No such research action."));return
        if self.headers.get_content_type()!="application/x-www-form-urlencoded" or any(
                self.headers.get(x) for x in ("Content-Encoding","Transfer-Encoding")):
            self.reply(415,form(error="Submit the local form."));return
        sizes=self.headers.get_all("Content-Length") or []
        if len(sizes)!=1 or not re.fullmatch(r"[0-9]{1,8}",sizes[0],re.ASCII):
            self.reply(400,form(error="Invalid form size."));return
        size=int(sizes[0])
        if size>LEN_LIMIT:
            self.reply(413,form(error="The local request exceeds the defined size limits."));return
        try:
            raw=self.rfile.read(size)
            if len(raw)!=size: raise ValueError("Incomplete form.")
            args=parse_qs(raw.decode("ascii"),keep_blank_values=True,strict_parsing=True,errors="strict",max_num_fields=len(DEFAULT))
            if set(args)!=set(DEFAULT) or any(len(v)!=1 for v in args.values()):
                raise ValueError("Missing or repeated fields.")
            fields={k:v[0] for k,v in args.items()}
        except (ValueError,UnicodeError):
            self.reply(400,form(error="Could not read valid form fields."));return
        except OSError:return
        big={"filing_json":sources.MAX_SEC,"rates_csv":sources.MAX_TREASURY}
        if any(len(v.encode("utf-8"))>big.get(k,32) for k,v in fields.items()):
            self.reply(413,form(error="Submitted content exceeds the local limits."));return
        # No needless reflection of large source payloads. Re-select a large file for next run.
        copy={k:"" if k in big and len(v)>48_000 else v for k,v in fields.items()}
        try: report=sources.resolve(fields)
        except ValueError as e:
            self.reply(422,form(copy,error=str(e)));return
        except (OSError,ArithmeticError):
            self.reply(500,form(error="A local source is unavailable. No partial result was exported."));return
        if self.path=="/report.json": self.reply(200,dump(report),"application/json; charset=utf-8",attachment=True)
        else:self.reply(200,form(copy,report))


    def review_session(self):
        fail=lambda code,message:self.reply(code,form(session_error=message))
        if self.headers.get_content_type()!="application/x-www-form-urlencoded" or any(
                self.headers.get(x) for x in ("Content-Encoding","Transfer-Encoding")):
            fail(415,"Submit the local session form.");return
        sizes=self.headers.get_all("Content-Length") or []
        if len(sizes)!=1 or not re.fullmatch(r"[0-9]{1,7}",sizes[0],re.ASCII):
            fail(400,"Invalid session request size.");return
        length=int(sizes[0])
        if not 0<length<=6*sessions.LIMIT+4096:
            fail(413,"The session request exceeds its byte limit.");return
        try:
            raw=self.rfile.read(length)
            if len(raw)!=length:
                raise ValueError("incomplete")
            args=parse_qs(raw.decode("ascii"),keep_blank_values=True,strict_parsing=True,
                          errors="strict",max_num_fields=len(sessions.DEFAULT)+len(sessions.CONTEXT_DEFAULT))
            if set(args) not in (set(sessions.DEFAULT),set(sessions.DEFAULT)|set(sessions.CONTEXT_DEFAULT)) or any(len(v)!=1 for v in args.values()):
                raise ValueError("missing or repeated")
            f={k:v[0] for k,v in args.items()}
            if any(len(v)>512 for k,v in f.items() if k!="session_text"):
                raise ValueError("field too long")
        except (ValueError,UnicodeError):
            fail(400,"Invalid or repeated session inputs.");return
        except OSError:
            return
        display=f|{"session_text":""} if len(f["session_text"])>42000 else f
        try:
            context={k:f[k] for k in sessions.CONTEXT_DEFAULT} if 'context_mode' in f else None
            result=sessions.run(f,context)
        except (ValueError,ArithmeticError) as exc:
            self.reply(422,form(session_fields=display,session_error=str(exc)));return
        except OSError:
            fail(500,"The local source is unavailable. No evidence exported.");return
        if self.path=="/session.json":
            if result["mode"]=="off":
                self.reply(422,form(session_fields=display,session_result=result,
                                    session_error="Enable a session source before exporting evidence."));return
            self.reply(200,dump(result),"application/json; charset=utf-8",attachment="q04-session-evidence.json")
        else:
            self.reply(200,form(session_fields=display,session_result=result))


def file_text(path,limit):
    if not path.is_file() or path.is_symlink(): raise ValueError("Expected a regular local input file.")
    with path.open("rb") as f: raw=f.read(limit+1)
    if len(raw)>limit: raise ValueError("Local input exceeds size limit.")
    return raw.decode("utf-8")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port",type=int,default=8770)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--report",action="store_true",help="print JSON rather than starting the browser application")
    mode.add_argument("--replay-report",type=Path,help="verify a previously exported curated archive report without using launch defaults")
    p.add_argument("--filings-source",choices=("curated","apple","watchlist"),default=DEFAULT["filings_source"])
    mode.add_argument("--verify-session",type=Path,help="verify a saved session review against its exact source")
    p.add_argument("--session-original",type=Path,help="original operator JSON for --verify-session")
    p.add_argument("--filing-json",type=Path);p.add_argument("--rates-csv",type=Path)
    for key in ("filing_cutoff","rate_cutoff","short","long","first","second","shock"):
        p.add_argument("--"+key.replace("_","-"),default=DEFAULT[key])
    a=p.parse_args()
    if a.session_original and not a.verify_session:
        p.error("--session-original requires --verify-session")
    if a.verify_session:
        supplied=sys.argv[1:]
        allowed=("--verify-session","--session-original")
        i=0; seen=set()
        while i<len(supplied):
            flag,sep,_=supplied[i].partition("=")
            if flag not in allowed or flag in seen:
                p.error("Session replay uses saved controls; only the receipt and original source may be supplied.")
            seen.add(flag)
            i+=1 if sep else 2
        try:
            inputs=file_text(a.session_original,2*sessions.LIMIT) if a.session_original else None
            receipt=file_text(a.verify_session,sessions.LIMIT).encode("utf-8")
            print(dump(sessions.verify(receipt,inputs)),end="")
        except (OSError,ValueError,ArithmeticError) as exc:
            p.error(str(exc))
        return
    if a.replay_report:
        supplied=sys.argv[1:]
        just_replay=(len(supplied)==2 and supplied[0]=="--replay-report" or
                     len(supplied)==1 and supplied[0].startswith("--replay-report="))
        if not just_replay:
            p.error("Replay uses only the controls in the exported report; do not supply overrides.")
        try:
            raw=file_text(a.replay_report,256_000).encode()
            print(dump(sources.replay(sources.clean_json(raw))),end="")
        except (OSError,ValueError,TypeError,ArithmeticError) as e:p.error(str(e))
        return
    if a.report:
        try:
            f=DEFAULT | {k:getattr(a,k) for k in ("filing_cutoff","rate_cutoff","short","long","first","second","shock")}
            f["filings_source"]=a.filings_source
            if a.filing_json and a.filings_source!="curated":
                raise ValueError("Choose either one archived source mode or a local filing import.")
            if a.filing_json:f.update(filings_source="operator",filing_json=file_text(a.filing_json,sources.MAX_SEC))
            if a.rates_csv:f.update(rates_source="operator",rates_csv=file_text(a.rates_csv,sources.MAX_TREASURY))
            print(dump(sources.resolve(f)),end="")
        except (OSError,ValueError,ArithmeticError) as e:p.error(str(e))
        return
    if not 0<=a.port<=65535:p.error("Port outside 0–65535.")
    with HTTPServer(("127.0.0.1",a.port),Handler) as s:
        print(f"Open http://127.0.0.1:{s.server_port}/ (Ctrl+C stops)",flush=True)
        try:s.serve_forever()
        except KeyboardInterrupt:pass


if __name__=="__main__": main()
