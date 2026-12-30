"""Loopback-only application board. Shares SQLite with the screening agent."""
import argparse
import json
import os
import re
import secrets
from contextlib import closing
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import history

STAGES = ("Saved", "Submitted", "Closed")
LISTS = ("titles","locations","include_keywords","exclude_keywords","require_visa_in","require_base_in")


def preferences(cfg):
    # Only expose search controls. Mail, private credentials and model settings stay local.
    return {**{k:cfg.get(k,[]) for k in LISTS},
            "boards":cfg.get("boards",[]), "minimum_score":cfg.get("minimum_score",0),
            "experience_floor":cfg.get("experience_floor",0),
            "include_unknown_experience":cfg.get("include_unknown_experience",True),
            "work_mode":cfg.get("work_mode",""), "posted_days":cfg.get("posted_days",0),
            "annual_floors":{k:cfg.get("annual_floors",{}).get(k,0) for k in ("INR","AED","EUR")}}


def validated(cfg, values):
    if not isinstance(values,dict) or values.keys()!=preferences(cfg).keys():
        raise ValueError
    for k in LISTS:
        items=values[k]
        if not isinstance(items,list) or len(items)>150 or any(
                not isinstance(v,str) or not 0<len(v.strip())<=120 for v in items):
            raise ValueError
    boards=values["boards"]
    if not isinstance(boards,list) or not 1<=len(boards)<=60:
        raise ValueError
    for pair in boards:
        if (not isinstance(pair,list) or len(pair)!=2 or pair[0] not in ("greenhouse","lever","lever-eu","ashby")
                or not isinstance(pair[1],str) or not re.fullmatch(r"[\w-][\w.-]{0,79}",pair[1])):
            raise ValueError
    if len(set(map(tuple,boards)))!=len(boards):
        raise ValueError
    if (values["work_mode"] not in ("","remote","hybrid","onsite")
            or type(values["posted_days"]) is not int or values["posted_days"] not in (0,1,7,30)
            or type(values["include_unknown_experience"]) is not bool):
        raise ValueError
    for key,limit in (("minimum_score",10),("experience_floor",60)):
        if type(values[key]) not in (float,int) or not 0<=values[key]<=limit:
            raise ValueError
    floors=values["annual_floors"]
    if not isinstance(floors,dict) or set(floors)!={"INR","AED","EUR"} or any(
            type(v) is not int or not 0<=v<=10**10 or (v==0 and k in cfg.get("annual_floors",{}))
            for k,v in floors.items()):
        raise ValueError
    enabled = {k:v for k,v in floors.items() if v}
    return {**cfg, **values, "annual_floors":{**cfg.get("annual_floors",{}),**enabled}}


def setup(db):
    db.execute("""CREATE TABLE IF NOT EXISTS applications(
        url TEXT PRIMARY KEY, payload TEXT NOT NULL, stage TEXT DEFAULT 'Saved',
        note TEXT DEFAULT '', updated TEXT DEFAULT CURRENT_TIMESTAMP)""")


def publish_rows(db, rows):
    setup(db)
    for row in rows:
        db.execute("""INSERT INTO applications(url,payload) VALUES (?,?)
            ON CONFLICT(url) DO UPDATE SET payload=excluded.payload, updated=CURRENT_TIMESTAMP
            WHERE json_extract(excluded.payload,'$.score') IS NOT NULL
            OR json_extract(applications.payload,'$.score') IS NULL""",
                   (row["url"], json.dumps(row)))


def recheck(db, job, url, first, event, reason, failed=True):
    """Revise observed records only. Never change the applicant's stage or notes."""
    setup(db)
    payload = {key: job.get(key, "") for key in ("company","title","location","salary","origin")}
    payload.update(url=url, first_seen=first, event=event, ineligible=failed,
                   action=("Ineligible: " if failed else "Verify: ") + reason)
    db.execute("UPDATE applications SET payload=?, updated=CURRENT_TIMESTAMP WHERE url=?",
               (json.dumps(payload), url))


def records(db):
    setup(db)
    return [dict(json.loads(data), stage=stage, note=note, updated=stamp)
            for data, stage, note, stamp in db.execute("""
                SELECT payload,stage,note,updated FROM applications a
                JOIN jobs j ON a.url=j.url WHERE j.rejected=0
                AND (stage != 'Saved' OR COALESCE(json_extract(payload,'$.ineligible'),0)=0)
                ORDER BY updated DESC""")]


def edit(db, change):
    if not isinstance(change, dict):
        raise ValueError
    stage, note, url = (change[k] for k in ("stage","note","url"))
    if stage not in STAGES or not isinstance(note,str) or len(note)>3000 or not isinstance(url,str):
        raise ValueError
    if not db.execute("UPDATE applications SET stage=?,note=? WHERE url=?",
                      (stage,note,url)).rowcount:
        raise KeyError


class Board(BaseHTTPRequestHandler):
    def reply(self, obj, mime="application/json"):
        data = obj if isinstance(obj,bytes) else json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type",mime+"; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Security-Policy","default-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def local(self):
        return self.headers.get("Host") in (f"127.0.0.1:{self.server.server_port}",
                                             f"localhost:{self.server.server_port}")

    def do_GET(self):
        if not self.local():
            return self.send_error(403)
        assets = {"/":("index.html","text/html"),"/app.js":("app.js","text/javascript"),
                  "/style.css":("style.css","text/css")}
        if self.path in assets:
            name, mime = assets[self.path]
            return self.reply((Path(__file__).parent/"web"/name).read_bytes(),mime)
        if self.path == "/settings" and not self.server.demo:
            if self.headers.get("X-Board") != self.server.token:
                return self.send_error(403)
            try:
                return self.reply(preferences(json.loads(self.server.db.with_name("config.json").read_text(encoding="utf8"))))
            except (OSError,ValueError):
                return self.send_error(400)
        if self.path == "/listings" and not self.server.demo:
            with closing(history.connect(self.server.db)) as db:
                rows=db.execute("""SELECT url,json_extract(payload,'$.company'),json_extract(payload,'$.title'),
                    json_extract(payload,'$.location'),reason FROM listings ORDER BY 2,3""")
                return self.reply([dict(url=u,company=c,title=t,location=l,action=r) for u,c,t,l,r in rows])
        if self.path != "/jobs":
            return self.send_error(404)
        scan = None
        if not self.server.demo:
            try:
                scan = json.loads(self.server.db.with_name("stats.json").read_text()).get("scan")
            except (OSError, ValueError):
                pass
        with closing(history.connect(self.server.db)) as db, db:
            self.reply(dict(jobs=records(db), token=self.server.token, demo=self.server.demo, scan=scan))

    def do_POST(self):
        if not self.local() or self.headers.get("X-Board") != self.server.token:
            return self.send_error(403)
        search = self.path in ("/apply","/search") and not self.server.demo
        if self.path != "/status" and not search:
            return self.send_error(404)
        try:
            size=int(self.headers.get("Content-Length","0"))
            if not 0 < size <= 32000:
                raise ValueError
            change=json.loads(self.rfile.read(size))
            if search:
                import agent
                path=self.server.db.with_name("config.json")
                cfg=json.loads(path.read_text(encoding="utf8"))
                updated=validated(cfg,change)
                replay=self.path=="/apply"
                if replay and updated["boards"]!=cfg["boards"]:
                    return self.reply({"error":"Use Search new jobs after changing employers."})
                try:
                    result=agent.execute(True, settings=updated, replay=replay)
                except (RuntimeError,OSError,ValueError):
                    return self.reply({"error":"Search unavailable. Check employer names or run Search new jobs first."})
                tmp=path.with_suffix(".tmp")
                tmp.write_text(json.dumps(updated,indent=2,ensure_ascii=False),encoding="utf8")
                tmp.replace(path)
                return self.reply({"saved":True,"errors":result["stats"]["source_errors"]})
            with closing(history.connect(self.server.db)) as db, db:
                edit(db,change)
        except (KeyError, ValueError, TypeError):
            return self.send_error(400)
        self.reply({"saved":True})


def serve(demo=False):
    import agent
    agent.DATA.mkdir(exist_ok=True)
    if demo:
        agent.execute(False)
    server=HTTPServer((os.environ.get("BOARD_BIND","127.0.0.1"),8765),Board)
    server.db=agent.DATA/("demo.db" if demo else "history.db")
    server.token=secrets.token_urlsafe()
    server.demo=demo
    print("Open http://127.0.0.1:8765",flush=True)
    server.serve_forever()


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--demo",action="store_true")
    serve(parser.parse_args().demo)
