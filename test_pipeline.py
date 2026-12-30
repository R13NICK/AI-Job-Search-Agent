import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import agent
import board
import coaching
import sources


class Pipeline(unittest.TestCase):
    def test_qualification_headings_and_accommodations(self):
        for heading in ("Required Skills & Experience", "What We’re Looking for (Minimum Qualifications)"):
            jd = heading + "\nFictional platform delivery\nWhat Sets You Apart (Preferred Qualifications)\nCloud design"
            self.assertEqual(coaching.mandatory_review("",jd),["Fictional platform delivery"])
        self.assertEqual(coaching.mandatory_review("", "Candidates who require pregnancy-related support."),[])
        self.assertEqual(coaching.mandatory_review("", "We require cloud security experience."),["cloud security experience"])
        self.assertEqual(coaching.mandatory_review("Platform design",
            "Required Skills & Experience\nPlatform design, preferably in automation, analytics or cloud."),[])

    def test_search_settings(self):
        cfg=dict(self.cfg, boards=[["greenhouse","fiction"]], imap={"host":"fiction.invalid"},
                 weights={"results":100},annual_floors={"INR":3600000,"AED":240000,"EUR":75000,"GBP":60000})
        values=board.preferences(cfg)
        self.assertNotIn("imap",values)
        self.assertNotIn("weights",values)
        self.assertEqual(board.validated(cfg,values)["annual_floors"],cfg["annual_floors"])
        for change in [dict(boards=[["greenhouse","../bad"]]),dict(minimum_score=11),
                       dict(model="bad"),dict(annual_floors={}),dict(posted_days=-1)]:
            with self.assertRaises(ValueError):
                board.validated(cfg,{**values,**change})

    def test_reapply_without_network(self):
        from datetime import datetime, timezone
        job=dict(title="Product Lead",company="Fiction",location="Remote",url="https://example.org/replay",
                 description="Product design",posted=datetime.now(timezone.utc).isoformat())
        with patch("agent.collect",return_value=[job]):
            agent.execute(True)
        with agent.history.connect(self.folder/"history.db") as db:
            board.edit(db,dict(url=job["url"],stage="Saved",note="Keep me"))
            stamp=db.execute("SELECT last_seen FROM jobs").fetchone()
        db.close()
        with patch("agent.collect",side_effect=AssertionError("Unexpected fetch")):
            for change in [dict(include_keywords=["cloud"]),dict(exclude_keywords=["design"]),
                           dict(work_mode="hybrid"),dict(include_unknown_experience=False)]:
                result=agent.execute(True,settings={**self.cfg,**change},replay=True)
                self.assertFalse(result["jobs"])
            result=agent.execute(True,settings=dict(self.cfg,posted_days=1,work_mode="remote"),replay=True)
            self.assertEqual(len(result["jobs"]),1)
        with agent.history.connect(self.folder/"history.db") as db:
            self.assertEqual(stamp,db.execute("SELECT last_seen FROM jobs").fetchone())
            self.assertEqual(board.records(db)[0]["note"],"Keep me")
        db.close()
        self.assertTrue(agent.preference_miss(dict(job,posted=None),dict(posted_days=7)))
        self.assertTrue(agent.preference_miss(dict(job,posted="2000-01-01T00:00:00Z"),dict(posted_days=30)))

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

    @patch("sources.urlopen", side_effect=AssertionError("Mail links must stay offline"))
    @patch("agent.urlopen", side_effect=AssertionError("Mail links must stay offline"))
    def test_alert_folder(self, public_fetch, feed_fetch):
        folder = self.folder / "alerts"
        folder.mkdir()
        message = b"""Subject: Fictional job alerts
Content-Type: text/html

<a href="https://www.naukri.com/job-listings-demo-0001?ref=test">Demo A</a>
<a href="https://in.indeed.com/viewjob?jk=demo123&amp;source=email">Demo B</a>
<a href="https://www.foundit.in/job/demo-0003">Demo C</a>
<a href="https://www.iimjobs.com/j/demo-0004.html">Demo D</a>
<a href="https://example.org/redirect">Ignore</a>
"""
        for i in range(2):
            (folder / f"alert{i}.eml").write_bytes(message)
        for _ in range(2):
            result = agent.execute(True)
            self.assertEqual(result["jobs"], [])
            self.assertEqual({r["company"] for r in result["leads"]},
                             {"naukri.com","in.indeed.com","foundit.in","iimjobs.com"})
            self.assertEqual(result["stats"]["duplicates"], 4)
            self.assertEqual(result["stats"]["computed"], 0)
        self.assertEqual(result["stats"]["unchanged"], 4)
        public_fetch.assert_not_called()
        feed_fetch.assert_not_called()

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

    def test_description_floor(self):
        self.cfg.update(experience_floor=8)
        self.save()
        for jd, count in [("5+ years of experience", 0), ("6–9 years experience", 0),
                          ("5+ years in product operations", 0),
                          ("Required 7+ years in Product Management", 0),
                          ("7 years in business since founding", 1),
                          ("5 years in product management preferred", 1),
                          ("8 years of experience", 1), ("Product design", 1),
                          ("5 years of experience preferred", 1),
                          ("10 years of experience, 3 years of experience in AI", 1)]:
            with self.subTest(jd=jd):
                self.assertEqual(len(self.scan(dict(self.job, JD=jd))["jobs"]), count)

    @patch("agent.fetch")
    def test_separate_requirements(self, fetch):
        fetch.return_value = {"jobs":[dict(title="Product", absolute_url="https://example.org/fiction",
            content="&lt;li&gt;7+ years of product management experience&lt;/li&gt;"
                    "&lt;li&gt;Analytics preferred&lt;/li&gt;")]}
        jd = next(agent.discover("greenhouse","fiction"))["description"]
        self.assertEqual(coaching.description_minimum(jd), 7)

    def test_scan_counts_more_than_eight(self):
        self.cfg.update(titles=["staff product manager"], locations=["Demo City"],
                        experience_floor=8, review_uncertain=True, annual_floors={"EUR":97000})
        self.save()
        jobs = [dict(url=f"https://example.org/{i}",company="Demo",title="Staff Product Manager",
                     location="Demo City",description="Product strategy") for i in range(15)]
        jobs[0]["location"]="Other City"
        jobs[1]["title"]="Intern"
        jobs[2]["description"]="5 years in product operations"
        with patch("agent.collect",return_value=jobs + jobs[-1:]):
            for _ in range(2):
                result = agent.execute(True)
                self.assertEqual(len(result["leads"]),12)
                self.assertNotIn("scan",result["stats"])
                scan=json.loads((self.folder/"stats.json").read_text())["scan"]
                self.assertEqual(scan,dict(received=16,location=14,title=13,below_experience=1,
                                           verify=12,shortlisted=0,errors=0))
        with agent.history.connect(self.folder/"history.db") as db:
            self.assertEqual(len(agent.board.records(db)),12)
            db.commit()
        db.close()

    def test_title_punctuation(self):
        self.cfg["titles"] = ["director product"]
        self.save()
        for title, expected in [("Director, Product Management",1),("Director of Sales",0),
                                ("Director, Production",0)]:
            self.assertEqual(len(self.scan(dict(self.job, **{"Job Title":title}))["jobs"]),expected)

    def test_weighted_schema(self):
        fetch = Mock(return_value={"response":json.dumps({
            "mandatory experience and skills":{"score":9,"evidence":"SaaS"}})})
        score = coaching.assess("SaaS","Product","local",{"mandatory experience and skills":100},fetch,"")[0]
        self.assertEqual(score, 0)
        self.assertIsInstance(fetch.call_args.args[1]["format"], dict)

    def test_verification_queue(self):
        self.cfg.update(strict_pay=True, review_uncertain=True, annual_floors={"EUR":97000})
        self.save()
        for salary, jd, expected in [
            ("","Product design","pay"),
            ("EUR 90k-110k/year","Product design","pay"),
            ("EUR 110k-130k/year","Product design","sponsorship"),
            ("EUR 60k-70k/year","Product design",None),
            ("","No visa sponsorship available.",None)]:
            with self.subTest(salary=salary, jd=jd):
                result = self.scan(dict(self.job, Salary=salary, JD=jd))
                self.assertFalse(result["jobs"])
                self.assertEqual(result["stats"]["computed"],0)
                if expected:
                    self.assertTrue(result["leads"])
                    self.assertIn(expected,result["leads"][0]["action"])
                else:
                    self.assertFalse(result["leads"])

    def test_planned_results(self):
        for quote, expected in [("Planned to reduce costs by 15%",0),("Reduced costs by 15%",9)]:
            fetch = Mock(return_value={"response":json.dumps({"results":{"score":9,"evidence":quote}})})
            self.assertEqual(coaching.assess(quote,"Product","local",{"results":100},fetch,"")[0],expected)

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
