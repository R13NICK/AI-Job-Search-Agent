"""Persistent local state. One active search profile per data folder."""
import hashlib
import json
import sqlite3
from datetime import datetime, timezone


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def connect(path):
    db = sqlite3.connect(path, timeout=10)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS jobs (
        url TEXT PRIMARY KEY, identity TEXT, content TEXT, first_seen TEXT,
        last_seen TEXT, rejected INTEGER DEFAULT 0);
    CREATE INDEX IF NOT EXISTS identity_idx ON jobs(identity);
    CREATE TABLE IF NOT EXISTS scores (key TEXT PRIMARY KEY, result TEXT);
    CREATE TABLE IF NOT EXISTS listings (url TEXT PRIMARY KEY, payload TEXT NOT NULL, reason TEXT);
    CREATE TABLE IF NOT EXISTS events (url TEXT, observed TEXT, event TEXT);
    """)
    return db


def observe(db, job):
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    identity = digest([" ".join(job[k].lower().split()) for k in ("company","title","location")])
    content = digest(job)
    url = job["url"]
    prior = db.execute("SELECT content, first_seen, rejected FROM jobs WHERE url=?", (url,)).fetchone()
    if prior:
        event = "unchanged" if content == prior[0] else "updated"
        first, rejected = prior[1:]
    else:
        similar = db.execute("SELECT 1 FROM jobs WHERE identity=?", (identity,)).fetchone()
        event = "possible repost" if similar and not job.get("partial") else "new"
        first, rejected = stamp, 0
    db.execute("INSERT OR REPLACE INTO jobs VALUES (?,?,?,?,?,?)",
               (url, identity, content, first, stamp, rejected))
    if event != "unchanged":
        db.execute("INSERT INTO events VALUES (?,?,?)", (url, stamp, event))
    return event, first, rejected


def cached(db, inputs, compute):
    key = digest(["scoring-v2", inputs])
    prior = db.execute("SELECT result FROM scores WHERE key=?", (key,)).fetchone()
    if prior:
        return json.loads(prior[0]), True
    result = compute()
    db.execute("INSERT INTO scores VALUES (?,?)", (key, json.dumps(result)))
    return result, False
