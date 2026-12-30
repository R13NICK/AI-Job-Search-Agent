"""Fictional end-to-end cases for issue #1."""
import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import agent
import board
import history


class ScreeningRegression(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        swap = patch.object(agent, "DATA", self.path)
        swap.start()
        self.addCleanup(swap.stop)
        self.cfg = dict(titles=[], locations=[], require_visa_in=["Example City"],
                        annual_floors={"EUR": 90000}, require_base=True,
                        skills=["product"], minimum_score=8, experience_floor=8)
        (self.path/"resume.txt").write_text("Product")
        self.row = {"Job URL":"https://example.org/jobs/10", "Company":"Demo",
                    "Job Title":"Product", "Location":"Example City",
                    "JD":"Visa sponsorship available.", "Salary":"Base salary EUR 100k-115k/year"}

    def scan(self, *rows):
        (self.path/"config.json").write_text(json.dumps(self.cfg))
        return agent.execute(True, list(rows or [self.row]))

    def records(self):
        with closing(history.connect(self.path/"history.db")) as db:
            return board.records(db)

    def test_prefer_complete(self):
        partial = dict(self.row, JD="", **{"Job URL":self.row["Job URL"]+"?utm_source=demo"})
        for pair in [(partial,self.row), (self.row,partial)]:
            scan = self.scan(*pair)
            self.assertEqual(len(scan["jobs"]), 1)
            self.assertEqual(scan["leads"], [])
            self.assertEqual(scan["stats"]["duplicates"], 1)

    def test_relocation_is_not_sponsorship(self):
        self.row["JD"] = "No relocation needed, visa sponsorship available."
        self.assertEqual([r["visa"] for r in self.scan()["jobs"]], ["yes"])

    def test_numeric_zero(self):
        for value in (0, 0.0, "0", "7", "7.0"):
            self.assertFalse(self.scan(dict(self.row, **{"Minimum Experience":value}))["jobs"])
        for value in ("", None, 8, "12"):
            self.assertTrue(self.scan(dict(self.row, **{"Minimum Experience":value}))["jobs"])

    def test_base_below_total(self):
        self.row["Salary"] = "Total compensation EUR 105k-125k/year. Base salary EUR 65k-75k/year"
        self.assertFalse(self.scan()["jobs"])

    def test_unsupported_mandatory(self):
        self.row["JD"] += " Requires a medical degree and 10 years in oncology."
        result = self.scan()
        self.assertEqual(result["jobs"], [])
        self.assertIn("medical degree",result["leads"][0]["action"].lower())
        self.assertNotIn("score",self.records()[0])

    def test_reconcile_board(self):
        self.scan()
        with closing(history.connect(self.path/"history.db")) as db, db:
            board.edit(db,dict(url=self.row["Job URL"],stage="Submitted",note="Call back"))
        failed = dict(self.row, Salary="Base salary EUR 45k-50k/year")
        self.assertFalse(self.scan(failed)["jobs"])
        record, = self.records()
        self.assertIn("Ineligible",record["action"])
        self.assertIsNone(record.get("score"))
        self.assertEqual(record["salary"],failed["Salary"])
        self.scan()
        record, = self.records()
        self.assertEqual((record["stage"],record["note"],record["action"]),
                         ("Submitted","Call back","Shortlist"))

    def test_mixed_sponsorship_language(self):
        for sentence, expected in [
            ("No relocation, but we can sponsor visas.", "yes"),
            ("Visa sponsorship will not be provided.", "no"),
            ("Visa sponsorship isn't available.", "no"),
            ("No visa sponsorship required.", "review"),
            ("No event sponsorship. Visa sponsorship available.", "yes"),
            ("Visa sponsorship available only to existing employees.", "review"),
            ("Visa sponsorship is available, subject to approval.", "review"),
            ("We offer visa sponsorship only in London.", "review"),
            ("Sponsorship may be possible.", "review"),
            ("No sponsorship. Visa sponsorship available.", "review"),
            ("We cannot offer visa sponsorship.", "no")]:
            with self.subTest(sentence=sentence):
                self.assertEqual(agent.sponsorship(sentence)[0],expected)

    def test_required_word_order(self):
        for text in ("A medical degree is required for this role.",
                     "No relocation required, medical degree required.",
                     "Requirements:\n- a medical degree\n- 10 years in oncology"):
            with self.subTest(text=text):
                gaps = agent.coaching.mandatory_review("Product",text)
                self.assertTrue(any("medical degree" in g.lower() for g in gaps))
        for text in ("Requires a medical degree, Python preferred.",
                     "Must hold a medical degree and have 10 years in oncology.",
                     "A medical degree is required for this role.",
                     "No license required.", "Optional: medical license."):
            with self.subTest(text=text):
                self.assertEqual(agent.coaching.mandatory_review(
                    "Medical degree. 10 years in oncology.",text),[])

    def test_base_outside_visa_region(self):
        self.cfg["require_visa_in"] = []
        self.row["Salary"]="Total compensation EUR 120k-155k/year"
        self.assertEqual(self.scan()["jobs"][0]["action"],"Verify")
        self.row["JD"]="Base pay EUR 70k-80k/year."
        self.assertEqual(self.scan()["jobs"],[])
        self.row["JD"]="Base pay EUR 91k-98k/year. Bonus EUR 1k-3k/year."
        self.assertEqual(self.scan()["jobs"][0]["action"],"Shortlist")
        self.row["JD"]+=" Base pay EUR 60k-65k/year."
        self.assertEqual(self.scan()["jobs"][0]["action"],"Verify")

    def test_missing_or_partial_does_not_erase_saved(self):
        self.scan()
        self.scan(dict(self.row,JD=""))
        self.scan(dict(self.row,**{"Job URL":"https://example.org/other"}))
        self.assertEqual(len(self.records()),2)
        self.scan(dict(self.row,JD="No visa sponsorship."))
        self.assertEqual([r["url"] for r in self.records()],["https://example.org/other"])
        self.scan()
        self.assertEqual(len(self.records()),2)

    def test_model_cannot_override_review(self):
        self.cfg["model"]="example"
        with patch("agent.fetch") as fetch:
            result=self.scan(dict(self.row,JD="Must hold a clinical licence."))
            fetch.assert_not_called()
            self.assertEqual(len(result["leads"]),1)
