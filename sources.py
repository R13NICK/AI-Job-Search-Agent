"""Optional public feeds and read-only imports from a dedicated alert folder."""
import email.policy
import imaplib
import os
import re
import time
import xml.etree.ElementTree as ET
from email.parser import BytesParser
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

LIMIT = 4_000_000


def retry(call):
    for attempt in range(3):
        try:
            return call()
        except (URLError, TimeoutError, ConnectionError) as exc:
            if attempt == 2:
                raise
            wait = 2 ** attempt
            if isinstance(exc, HTTPError):
                if exc.code not in (429, 500, 502, 503, 504):
                    raise
                after = exc.headers.get("Retry-After")
                if after:
                    if not after.isdigit() or int(after) > 60:
                        raise
                    wait = max(wait, int(after))
            time.sleep(wait)


def lever(board, fetch, eu=False):
    host = "api.eu.lever.co" if eu else "api.lever.co"
    for page in range(100):
        url = f"https://{host}/v0/postings/{board}?mode=json&limit=100&skip={page*100}"
        batch = fetch(url)
        for job in batch:
            pay = job.get("salaryRange") or {}
            salary = ""
            if all(pay.get(k) is not None for k in ("currency", "min", "max", "interval")):
                interval = {"per-year": "year", "per-month": "month"}.get(pay["interval"], pay["interval"])
                salary = f"{pay['currency']} {pay['min']}-{pay['max']}/{interval}"
            parts = [job.get("descriptionPlain"), job.get("additionalPlain")]
            for item in job.get("lists") or []:
                parts.append(re.sub(r"<[^>]+>", " ", item.get("content") or ""))
            yield dict(company=board, title=job["text"], url=job["hostedUrl"],
                       workplace=job.get("workplaceType"),
                       location=(job.get("categories") or {}).get("location") or "",
                       description=" ".join(filter(None, parts)), salary=salary)
        if len(batch) < 100:
            return
    raise ValueError("Lever pagination limit reached")


def feed(name, url, location):
    if urlsplit(url).scheme != "https":
        raise ValueError("HTTPS feeds only")

    def read():
        with urlopen(Request(url, headers={"User-Agent": "JobSearchAgent/0.2"}), timeout=25) as r:
            return r.read(LIMIT+1)

    data = retry(read)
    if len(data) > LIMIT or b"<!DOCTYPE" in data.upper():
        raise ValueError("Unsupported feed")
    root = ET.fromstring(data)
    for item in root.iter():
        if item.tag.split("}")[-1] not in ("item", "entry"):
            continue
        values = {c.tag.split("}")[-1]: (c.text or "").strip() for c in item}
        link = next((c.get("href") or (c.text or "").strip() for c in item
                     if c.tag.split("}")[-1] == "link" and c.get("rel","alternate") == "alternate"), "")
        if values.get("title") and link.startswith("https://"):
            body = values.get("description") or values.get("summary") or values.get("content", "")
            yield dict(company=name, title=values["title"], url=link,
                       location=values.get("location") or location,
                       description=re.sub("<[^>]+>", " ", body), partial=True)


class Anchors(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.href = ""

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.href = dict(attrs).get("href") or ""
            self.label = []

    def handle_data(self, data):
        if self.href:
            self.label.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.href:
            self.links.append((self.href, " ".join(self.label)))
            self.href = ""


def alerts(raw):
    """Extract only direct, recognized listing links. Never visit mail URLs."""
    msg = BytesParser(policy=email.policy.default).parsebytes(raw)
    seen = set()
    for kind in ("html", "plain"):
        part = msg.get_body(preferencelist=(kind,))
        if not part:
            continue
        text = part.get_content()
        if kind == "html":
            parser = Anchors()
            parser.feed(text)
            links = parser.links
        else:
            links = [(m[2], m[1]) for m in re.finditer(r"(?m)^([^\n]*?)(https://[^\s<>]+)", text)]
        for url, label in links:
            u = urlsplit(url.rstrip(".,)"))
            if u.scheme != "https" or u.username or u.password:
                continue
            host = (u.hostname or "").removeprefix("www.")
            path = u.path.rstrip("/")
            if host in ("linkedin.com","in.linkedin.com","ie.linkedin.com","ae.linkedin.com"):
                match = re.fullmatch(r"/(?:comm/)?jobs/view/(?:.*-)?(\d+)", path)
                if not match:
                    continue
                url = "https://www.linkedin.com/jobs/view/" + match[1]
            elif host == "naukri.com" and path.startswith("/job-listings-"):
                url = "https://www.naukri.com" + path
            elif host == "iimjobs.com" and path.startswith("/j/"):
                url = "https://www.iimjobs.com" + path
            elif host in ("indeed.com", "in.indeed.com", "ie.indeed.com", "ae.indeed.com") and path == "/viewjob":
                key = re.search(r"(?:^|&)jk=([a-zA-Z0-9]+)(?:&|$)", u.query)
                if not key:
                    continue
                url = "https://" + u.hostname + "/viewjob?jk=" + key[1]
            elif host == "foundit.in" and path.startswith("/job/"):
                url = "https://www.foundit.in" + path
            else:
                continue
            if url not in seen:
                seen.add(url)
                title = " ".join(label.split()).strip(" -:")[:180] or "Open listing"
                yield dict(company=host, url=url, title=title, location="",
                           description="", partial=True)


def mailbox(settings):
    with imaplib.IMAP4_SSL(settings["host"], timeout=25) as box:
        box.login(os.environ["ALERT_USER"], os.environ["ALERT_PASSWORD"])
        if box.select(settings["folder"], readonly=True)[0] != "OK":
            raise RuntimeError("Folder unavailable")
        status, ids = box.search(None, "ALL")
        if status != "OK":
            raise RuntimeError("Mailbox search failed")
        for mid in reversed(ids[0].split()[-50:]):
            status, data = box.fetch(mid, "(BODY.PEEK[]<0.4000001>)")
            if status == "OK" and isinstance(data[0], tuple) and len(data[0][1]) <= LIMIT:
                yield from alerts(data[0][1])
