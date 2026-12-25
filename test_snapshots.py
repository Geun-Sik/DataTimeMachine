import json, unittest
from pathlib import Path
from query import query
from build import canon_population
ROOT=Path(__file__).parent
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.data=json.loads((ROOT/"public"/"data.json").read_text(encoding="utf8"))
    def test_population_time_travel(self):
        for s in self.data["population"]:
            x=query("population",int(s["id"]),ROOT/"runtime")["metrics"]
            self.assertEqual(x["total"],s["total"])
            self.assertEqual(x["rows"],s["rows"])
            self.assertEqual(x["regions"],s["comparable"])
    def test_electricity_time_travel(self):
        for s in self.data["electricity"]:
            x=query("electricity",int(s["id"]),ROOT/"runtime")["metrics"]
            self.assertEqual(x["rows"],s["rows"])
            self.assertEqual(x["average_mw"],s["average_mw"])
            self.assertEqual(x["missing_intervals"],s["missing_intervals"])
    def test_merger(self):
        for s in self.data["population"]:
            self.assertEqual(sum(r["population"] for r in s["comparable"]),s["total"])
            self.assertEqual(len(s["comparable"]),16)
    def test_rollback(self):
        r=self.data["rollback"]
        self.assertTrue(r["production_unchanged"])
        self.assertEqual(r["before_total"],r["newer_still_readable"])
        self.assertEqual(r["restored_total"],self.data["population"][0]["total"])
    def test_immutable_latest_counts(self):
        for key in ("population","electricity"):
            self.assertEqual(query(key,None,ROOT/"runtime")["metrics"]["rows"],self.data[key][-1]["rows"])
if __name__=="__main__":unittest.main()
