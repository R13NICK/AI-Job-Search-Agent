import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import closing

import agent
import board
import history


class BoardTests(unittest.TestCase):
    def test_example_settings_round_trip(self):
        import json
        cfg = json.loads(Path("example/config.json").read_text())
        saved = board.validated(cfg, board.preferences(cfg))
        self.assertEqual(saved["annual_floors"], cfg["annual_floors"])

    def test_screening_and_persistence(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(agent, "DATA", Path(folder)):
            result=agent.execute(False)
            url=result["jobs"][0]["url"]
            path=Path(folder)/"demo.db"
            with closing(history.connect(path)) as db, db:
                board.edit(db,dict(url=url,stage="Submitted",note="Review Thursday"))
            agent.execute(False)
            with closing(history.connect(path)) as db, db:
                board.publish_rows(db,[dict(url=url,title="Partial")])
                rows=board.records(db)
                self.assertEqual(len(rows),2)
                saved=next(r for r in rows if r["url"]==url)
                self.assertEqual((saved["stage"],saved["note"],saved["score"]),("Submitted","Review Thursday",10))
                with self.assertRaises(ValueError):
                    board.edit(db,dict(url=url,stage="Other",note=""))
                with self.assertRaises(KeyError):
                    board.edit(db,dict(url="https://example.org/missing",stage="Closed",note=""))
            self.assertFalse((Path(folder)/"history.db").exists())

    def test_experience_filter(self):
        with closing(history.connect(":memory:")) as db:
            from collections import Counter
            cfg=dict(titles=[],locations=[],require_visa_in=[],annual_floors={},
                     skills=["design"],minimum_score=0,experience_floor=8)
            rows=[agent.coaching.tracker({"Job URL":f"https://example.org/{i}",
                  "Minimum Experience":years,"Job Description":"design"}) for i,years in enumerate([5,8,""])]
            results=agent.rank(rows,cfg,"design",db,Counter(),[])
            self.assertEqual(len(results),2)

class ServerTests(unittest.TestCase):
    def test_board_restart(self):
        import subprocess
        import sys
        import os
        import json
        import urllib.request as req
        import urllib.error
        from contextlib import contextmanager

        @contextmanager
        def running(folder):
            proc=subprocess.Popen([sys.executable,"board.py","--demo"],
                                  env=dict(os.environ, JOB_DATA=folder, BOARD_BIND="127.0.0.1"),
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            try:
                self.assertIn(b"8765",proc.stdout.readline())
                yield
            finally:
                proc.terminate()
                proc.wait(timeout=5)
                proc.stdout.close()

        root="http://127.0.0.1:8765"
        def read(path):
            with req.urlopen(root+path,timeout=3) as response:
                return response.read()

        with tempfile.TemporaryDirectory() as folder:
            with running(folder):
                for path in ["/","/app.js","/style.css"]:
                    self.assertTrue(read(path))
                with self.assertRaises(urllib.error.HTTPError) as denied:
                    read("/private/demo.db")
                self.assertEqual(denied.exception.code,404)
                data=json.loads(read("/jobs"))
                change=dict(url=data["jobs"][0]["url"],stage="Submitted",note="Follow up")
                request=req.Request(root+"/status",data=json.dumps(change).encode())
                with self.assertRaises(urllib.error.HTTPError) as denied:
                    req.urlopen(request,timeout=3)
                self.assertEqual(denied.exception.code,403)
                request.add_header("X-Board",data["token"])
                with req.urlopen(request,timeout=3) as r:
                    self.assertTrue(json.load(r)["saved"])
            with running(folder):
                rows=json.loads(read("/jobs"))["jobs"]
                row=next(x for x in rows if x["url"]==change["url"])
                self.assertEqual((row["stage"],row["note"]),("Submitted","Follow up"))
