import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import agent
import coaching
import sources


class Pipeline(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        switch = patch.object(agent, "DATA", self.folder)
        switch.start()
        self.addCleanup(switch.stop)
        self.cfg = dict(titles=[], locations=[], boards=[], annual_floors={}, skills=["product","design"],
                        minimum_score=0, require_visa_in=["Example City"])
        self.save()
        (self.folder/"resume.txt").write_text("Product design")
        self.job = {"Job URL":"https://example.org/jobs/1", "Company":"Demo", "Job Title":"Product",
                    "Location":"Example City", "JD":"Product design. We sponsor visas.", "Search Title":"Product"}

    def save(self):
        (self.folder/"config.json").write_text(json.dumps(self.cfg))

    def scan(self, *rows):
        return agent.execute(True, list(rows or [self.job]))

    def test_repeat_update_repost(self):
        self.assertEqual(self.scan()["stats"]["new"],1)
        self.assertEqual(self.scan()["stats"]["cache_hits"],1)
        self.job["JD"] += " Leadership."
        self.assertEqual(self.scan()["stats"]["computed"],1)
        self.job["Job URL"] += "2"
        self.assertEqual(self.scan()["jobs"][0]["event"],"possible repost")
        (self.folder/"resume.txt").write_text("Other")
        self.assertEqual(self.scan()["stats"]["computed"],1)

    def test_rejections(self):
        self.scan()
        agent.decision(self.job["Job URL"],True)
        self.assertFalse(self.scan()["jobs"])
        agent.decision(self.job["Job URL"],False)
        self.assertEqual(self.scan()["jobs"][0]["origin"],"Product")

    def test_authorization(self):
        self.job["JD"] = "Must already have the right to work."
        self.assertFalse(self.scan()["jobs"])

    def test_missing_jd(self):
        self.job.pop("JD")
        self.assertEqual(len(self.scan()["leads"]),1)

    def test_evidence(self):
        fetch = Mock(return_value={"response":json.dumps({
            "technical":{"score":10,"evidence":"fabrication"},
            "delivery":{"score":8,"evidence":"design"}})})
        self.assertEqual(coaching.assess("design","job","local",dict(technical=20,delivery=80),fetch,"")[0],6.4)

    @patch("agent.fetch")
    def test_budget(self,fetch):
        self.cfg.update(model="test",max_model_calls=1)
        self.save()
        fetch.return_value={"response":json.dumps(dict(score=8,matched="",gaps=""))}
        rows = [self.job,dict(self.job,JD="Different",**{"Job URL":"https://example.org/2"})]
        self.assertEqual(self.scan(*rows)["stats"]["deferred"],1)
        self.assertEqual(self.scan(*rows)["stats"]["deferred"],0)
        self.assertEqual(self.scan(*rows)["stats"]["cache_hits"],2)
        self.assertEqual(fetch.call_count,2)

    def test_mail(self):
        raw = b'Content-Type: text/html\n\n<a href="https://www.linkedin.com/jobs/view/123?token=drop">Demo</a><a href="https://example.org">Other</a>'
        self.assertEqual([r["url"] for r in sources.alerts(raw)],["https://www.linkedin.com/jobs/view/123"])

    @patch("sources.urlopen")
    def test_rss(self,opener):
        opener.return_value.__enter__.return_value.read.return_value=b'<rss><item><title>Demo</title><link>https://example.org/1</link></item></rss>'
        self.assertTrue(next(sources.feed("Demo","https://example.org",""))["partial"])

    @patch("sources.time.sleep")
    def test_retry(self,sleep):
        call=Mock(side_effect=[HTTPError("test",429,"limit",{"Retry-After":"2"},None),42])
        self.assertEqual(sources.retry(call),42)
        sleep.assert_called_once_with(2)

    def test_lever(self):
        fetch=Mock(return_value=[dict(text="Demo",hostedUrl="https://example.org",descriptionPlain="Text")])
        self.assertEqual(next(sources.lever("demo",fetch))["title"],"Demo")

    def test_http(self):
        with agent.HTTPServer(("127.0.0.1",0),agent.Handler) as srv:
            t=threading.Thread(target=srv.handle_request,daemon=True)
            t.start()
            req=Request(f"http://127.0.0.1:{srv.server_port}/screen",data=json.dumps([self.job]).encode())
            with urlopen(req,timeout=5) as response:
                self.assertEqual(json.load(response)["jobs"][0]["Job URL"],self.job["Job URL"])
            t.join()
