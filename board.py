"""Loopback-only application board. Shares SQLite with the screening agent."""
import argparse
import json
import os
import secrets
from contextlib import closing
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import history

STAGES = ("Saved", "Submitted", "Closed")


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
        if self.path != "/jobs":
            return self.send_error(404)
        with closing(history.connect(self.server.db)) as db, db:
            self.reply(dict(jobs=records(db), token=self.server.token, demo=self.server.demo))

    def do_POST(self):
        if not self.local() or self.headers.get("X-Board") != self.server.token:
            return self.send_error(403)
        if self.path != "/status":
            return self.send_error(404)
        try:
            size=int(self.headers.get("Content-Length","0"))
            if not 0 < size <= 32000:
                raise ValueError
            change=json.loads(self.rfile.read(size))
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
