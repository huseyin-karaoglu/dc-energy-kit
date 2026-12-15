import csv
import tempfile
import unittest
from pathlib import Path

from dcenergy.core import ValidationError, compute, read_csv, to_json
from dcenergy.report import write_reports

HEADER = ["timestamp", "it_power_kw", "facility_power_kw", "water_liters",
          "renewable_energy_kwh", "reused_heat_kwh", "installed_it_kw"]


def write_csv(path: Path, rows):
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(HEADER)
        w.writerows(rows)


class MetricsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_known_values(self):
        rows = [
            ["2026-01-01T00:00:00", 100, 150, 200, 30, 20, 200],
            ["2026-01-01T01:00:00", 100, 150, 200, 30, 20, 200],
            ["2026-01-01T02:00:00", 100, 150, 200, 30, 20, 200],
            ["2026-01-01T03:00:00", 100, 150, 200, 30, 20, 200],
        ]
        p = self.dir / "ok.csv"
        write_csv(p, rows)
        samples, installed = read_csv(p)
        m = compute(samples, installed)
        self.assertAlmostEqual(m.pue, 1.5, places=6)
        self.assertAlmostEqual(m.wue, 2.0, places=6)      # 600 L / 300 kWh
        self.assertAlmostEqual(m.ref, 0.2, places=6)      # 90 / 450
        self.assertAlmostEqual(m.erf, 0.1333, places=3)   # 60 / 450
        self.assertAlmostEqual(m.utilization, 0.5, places=6)
        self.assertAlmostEqual(m.completeness, 1.0, places=6)
        self.assertEqual(m.warnings, [])

    def test_missing_optional_fields_are_not_invented(self):
        p = self.dir / "sparse.csv"
        write_csv(p, [["2026-02-01T00:00:00", 50, 75, "", "", "", ""],
                      ["2026-02-01T01:00:00", 50, 75, "", "", "", ""]])
        m = compute(*read_csv(p))
        self.assertAlmostEqual(m.pue, 1.5, places=6)
        self.assertIsNone(m.wue)
        self.assertIsNone(m.ref)
        self.assertIsNone(m.erf)

    def test_negative_value_rejected(self):
        p = self.dir / "bad.csv"
        write_csv(p, [["2026-01-01T00:00:00", -1, 150, "", "", "", ""]])
        with self.assertRaises(ValidationError):
            read_csv(p)

    def test_missing_column_rejected(self):
        p = self.dir / "cols.csv"
        with p.open("w", newline="", encoding="utf-8") as fh:
            fh.write("timestamp,it_power_kw\n2026-01-01T00:00:00,10\n")
        with self.assertRaises(ValidationError):
            read_csv(p)

    def test_gap_warns(self):
        p = self.dir / "gap.csv"
        write_csv(p, [["2026-03-01T00:00:00", 100, 150, "", "", "", ""],
                      ["2026-03-01T01:00:00", 100, 150, "", "", "", ""],
                      ["2026-03-01T06:00:00", 100, 150, "", "", "", ""]])
        m = compute(*read_csv(p))
        self.assertTrue(any("veri boşluğu" in w for w in m.warnings))
        self.assertLess(m.completeness, 1.0)

    def test_monthly_split_and_json(self):
        p = self.dir / "months.csv"
        write_csv(p, [["2026-01-31T23:00:00", 100, 150, "", "", "", ""],
                      ["2026-02-01T00:00:00", 120, 180, "", "", "", ""]])
        m = compute(*read_csv(p))
        self.assertEqual([x["month"] for x in m.monthly], ["2026-02"])
        data = to_json(m, {"name": "t"})
        self.assertIn("pue", data["kpi"])

    def test_reports_written(self):
        p = self.dir / "ok.csv"
        write_csv(p, [["2026-01-01T00:00:00", 100, 150, 200, 30, 20, 200],
                      ["2026-01-01T01:00:00", 100, 150, 200, 30, 20, 200]])
        m = compute(*read_csv(p))
        md, html = write_reports(m, {"name": "Test DC"}, self.dir / "out")
        self.assertTrue(md.exists() and html.exists())
        self.assertIn("PUE", html.read_text(encoding="utf-8"))
        self.assertIn("1.50", md.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
