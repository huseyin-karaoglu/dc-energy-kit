"""Komut satırı arayüzü."""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

from .core import ValidationError, compute, read_csv, to_json
from .report import write_reports


def _demo(path: Path, days: int = 30) -> Path:
    """Sentetik ama gerçekçi örnek veri üretir (uydurma tesis değil, açıkça örnek)."""
    rng = random.Random(42)
    path.parent.mkdir(parents=True, exist_ok=True)
    start = datetime(2026, 1, 1, 0, 0)
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["timestamp", "it_power_kw", "facility_power_kw", "water_liters",
                    "renewable_energy_kwh", "reused_heat_kwh", "installed_it_kw"])
        for h in range(days * 24):
            ts = start + timedelta(hours=h)
            hod = ts.hour
            weekday = ts.weekday()
            demand = 0.78 if weekday < 5 else 0.55
            daily = 0.86 + 0.14 * math.sin((hod - 8) / 24 * 2 * math.pi)
            it = 700 * demand * daily + rng.uniform(-18, 18)
            pue = 1.46 + 0.06 * math.sin(h / 24 / 3) + rng.uniform(-0.01, 0.01)
            fac = it * pue
            water = it * (2.0 + rng.uniform(-0.1, 0.1))
            renew = fac * (0.32 + 0.05 * math.sin(h / 24 / 7))
            reuse = fac * 0.04
            w.writerow([ts.isoformat(), f"{it:.2f}", f"{fac:.2f}", f"{water:.1f}",
                        f"{renew:.2f}", f"{reuse:.2f}", "900"])
    return path


def _read_column_map(path: Path) -> dict[str, str]:
    def unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
        values: dict[str, object] = {}
        for key, value in pairs:
            if key in values:
                raise ValidationError(f"eşleme: yinelenen kolon {key!r}")
            values[key] = value
        return values

    try:
        mapping = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValidationError(f"eşleme dosyası okunamadı: {path} ({exc})") from exc
    if not isinstance(mapping, dict):
        raise ValidationError("eşleme dosyası bir JSON nesnesi içermeli")
    return mapping


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="dcenergy",
                                 description="Veri merkezi enerji/verimlilik raporu (PUE, WUE, REF, ERF)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("report", help="CSV'den Markdown + HTML rapor üret")
    r.add_argument("--input", required=True, help="ölçüm CSV'si")
    r.add_argument("--map", dest="column_map", type=Path, help="kolon eşleme JSON dosyası")
    r.add_argument("--out", default="out", help="çıktı klasörü (varsayılan: out)")
    r.add_argument("--name", default="Örnek veri merkezi")
    r.add_argument("--location", default="n/a")
    r.add_argument("--type", dest="kind", default="n/a", help="enterprise | colocation | n/a")
    r.add_argument("--installed-it-kw", type=float, default=None)
    r.add_argument("--period", default=None, help="rapor dönemi (verilmezse veriden)")

    d = sub.add_parser("demo", help="örnek CSV üret")
    d.add_argument("--out", default="examples/demo_facility.csv")
    d.add_argument("--days", type=int, default=30)

    a = ap.parse_args(argv)

    try:
        if a.cmd == "demo":
            p = _demo(Path(a.out), a.days)
            print(f"örnek veri yazıldı: {p}")
            return 0

        column_map = _read_column_map(a.column_map) if a.column_map is not None else None
        samples, installed = read_csv(a.input, a.installed_it_kw, column_map=column_map)
        m = compute(samples, installed)
        period = a.period or f"{samples[0].ts:%Y-%m-%d} → {samples[-1].ts:%Y-%m-%d}"
        meta = {"name": a.name, "location": a.location, "type": a.kind, "period": period,
                "source": str(a.input), "records": len(samples)}
        md, html_path = write_reports(m, meta, a.out)
        summary = to_json(m, meta)["kpi"]
        print(f"PUE {summary['pue']} · WUE {summary['wue_l_per_kwh']} · REF {summary['ref']} "
              f"· bütünlük {summary['completeness']}")
        print(f"rapor: {md}")
        print(f"html:  {html_path}")
        for w in m.warnings:
            print(f"uyarı: {w}", file=sys.stderr)
        return 0
    except ValidationError as exc:
        print(f"hata: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
