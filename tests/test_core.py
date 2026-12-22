import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from dcenergy.cli import main
from dcenergy.core import ValidationError, compute, read_csv, to_json
from dcenergy.report import write_reports

HEADER = ["timestamp", "it_power_kw", "facility_power_kw", "water_liters",
          "renewable_energy_kwh", "reused_heat_kwh", "installed_it_kw"]


def write_csv(path: Path, rows, header=HEADER):
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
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

    def test_column_map_preserves_samples_and_capacity(self):
        source = self.dir / "renamed.csv"
        canonical = self.dir / "canonical.csv"
        mapping = {
            "timestamp": "Time",
            "it_power_kw": "IT kW",
            "facility_power_kw": "Total kW",
            "water_liters": "Water L",
            "installed_it_kw": "Capacity kW",
        }
        rows = [[f"2026-01-01T0{hour}:00:00", 100, 150, 200, 30, 20, 200]
                for hour in range(4)]
        write_csv(source, rows, [mapping.get(key, key) for key in HEADER])
        write_csv(canonical, rows)

        renamed = read_csv(source, column_map=mapping)
        self.assertEqual(renamed, read_csv(canonical))
        self.assertEqual(renamed[1], 200)

    def test_column_map_rejects_missing_or_ambiguous_sources(self):
        path = self.dir / "header.csv"
        row = ["2026-01-01T00:00:00", 100, 150]
        for header, mapping in [
            (HEADER[:3], {"unknown": "timestamp"}),
            (HEADER[:3], {"water_liters": "Missing L"}),
            (HEADER[:3], {"facility_power_kw": "it_power_kw"}),
            (HEADER[:3], {"facility_power_kw": 9}),
            (["timestamp", "Power", "Power"],
             {"it_power_kw": "Power", "facility_power_kw": "Power"}),
            (["timestamp", "Power", "Power", "facility_power_kw"], {"it_power_kw": "Power"}),
        ]:
            with self.subTest(header=header, mapping=mapping):
                write_csv(path, [row + [160] if len(header) > 3 else row], header)
                with self.assertRaises(ValidationError):
                    read_csv(path, column_map=mapping)

    def test_report_accepts_json_column_map(self):
        source = self.dir / "renamed.csv"
        mapping_file = self.dir / "mapping.json"
        out = self.dir / "out"
        write_csv(source, [["2026-01-01T00:00:00", 100, 150],
                           ["2026-01-01T01:00:00", 100, 150]], ["Time", "IT", "Facility"])
        mapping_file.write_text(json.dumps({
            "timestamp": "Time", "it_power_kw": "IT", "facility_power_kw": "Facility",
        }), encoding="utf-8")

        with redirect_stdout(io.StringIO()):
            result = main(["report", "--input", str(source), "--map", str(mapping_file),
                           "--out", str(out)])

        self.assertEqual(result, 0)
        summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["kpi"]["pue"], 1.5)

    def test_report_rejects_bad_json_map_without_output(self):
        source = self.dir / "canonical.csv"
        mapping_file = self.dir / "mapping.json"
        out = self.dir / "invalid-out"
        write_csv(source, [])
        for text in ("{", "[]", '{"timestamp":"Time","timestamp":"Other"}', None):
            with self.subTest(text=text):
                if text is None:
                    mapping_file.unlink()
                else:
                    mapping_file.write_text(text, encoding="utf-8")
                errors = io.StringIO()
                with redirect_stderr(errors):
                    result = main(["report", "--input", str(source), "--map", str(mapping_file),
                                   "--out", str(out)])
                self.assertEqual(result, 2)
                self.assertIn("hata:", errors.getvalue())
                self.assertIn("eşleme", errors.getvalue())
                self.assertFalse(out.exists())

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
