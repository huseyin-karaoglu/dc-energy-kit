"""dcenergy — veri merkezi enerji/verimlilik metrikleri.

Formüller açıkça yazılmıştır; hiçbir değer varsayılmaz, eksik veri 'n/a' döner.
Referanslar: AB EED Delegated Regulation (EU) 2024/1364 (raporlama alanları),
EN 50600-4 serisi (PUE/WUE/REF/ERF tanımları).
"""
from __future__ import annotations

import csv
import json
import statistics
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Iterable, Sequence

REQUIRED = ("timestamp", "it_power_kw", "facility_power_kw")
COLUMNS = REQUIRED + ("water_liters", "renewable_energy_kwh", "reused_heat_kwh", "installed_it_kw")


class ValidationError(ValueError):
    """Girdi verisi raporlanamayacak kadar bozuksa fırlatılır."""


@dataclass
class Sample:
    ts: datetime
    it_kw: float
    fac_kw: float
    water_l: float | None = None
    renew_kwh: float | None = None
    reuse_kwh: float | None = None


@dataclass
class Metrics:
    samples: int = 0
    expected_samples: int = 0
    e_it_kwh: float = 0.0
    e_fac_kwh: float = 0.0
    water_l: float = 0.0
    renew_kwh: float = 0.0
    reuse_kwh: float = 0.0
    peak_it_kw: float = 0.0
    mean_it_kw: float = 0.0
    installed_it_kw: float | None = None
    pue: float | None = None
    pue_min: float | None = None
    pue_max: float | None = None
    wue: float | None = None
    ref: float | None = None
    erf: float | None = None
    utilization: float | None = None
    completeness: float | None = None
    monthly: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _num(row: dict, key: str, *, required: bool) -> float | None:
    raw = (row.get(key) or "").strip().replace(",", ".")
    if raw == "":
        if required:
            raise ValidationError(f"zorunlu alan boş: {key}")
        return None
    try:
        val = float(raw)
    except ValueError as exc:
        raise ValidationError(f"sayı değil ({key}={raw!r})") from exc
    if val < 0:
        raise ValidationError(f"negatif değer ({key}={val})")
    return val


def _column_sources(headers: list[str], mapping: Mapping[str, str]) -> dict[str, str]:
    for column, source in mapping.items():
        if column not in COLUMNS:
            raise ValidationError(f"eşleme: bilinmeyen şema kolonu {column!r}")
        if not isinstance(source, str) or not source.strip():
            raise ValidationError(f"eşleme: {column!r} için boş olmayan bir başlık gerekli")
        if source not in headers:
            raise ValidationError(f"eşleme: CSV başlığı bulunamadı: {source!r}")

    sources: dict[str, str] = {}
    used: set[str] = set()
    for column in COLUMNS:
        source = mapping.get(column, column)
        if source not in headers:
            continue
        if source in used or headers.count(source) > 1:
            raise ValidationError(f"eşleme: CSV başlığı birden fazla kez kullanılıyor: {source!r}")
        sources[column] = source
        used.add(source)
    return sources


def read_csv(
    path: str | Path,
    installed_it_kw: float | None = None,
    *,
    column_map: Mapping[str, str] | None = None,
) -> tuple[list[Sample], float | None]:
    path = Path(path)
    if not path.exists():
        raise ValidationError(f"dosya yok: {path}")
    samples: list[Sample] = []
    with path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        headers = reader.fieldnames or []
        sources = _column_sources(headers, column_map) if column_map is not None else None
        missing = [c for c in REQUIRED if c not in (sources if sources is not None else headers)]
        if missing:
            raise ValidationError(f"eksik kolon(lar): {', '.join(missing)}")
        for i, row in enumerate(reader, start=2):
            if sources is not None:
                row = {column: row[source] for column, source in sources.items()}
            raw_ts = (row.get("timestamp") or "").strip()
            try:
                ts = datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
            except ValueError as exc:
                raise ValidationError(f"satır {i}: geçersiz timestamp {raw_ts!r}") from exc
            inst = _num(row, "installed_it_kw", required=False)
            if inst:
                installed_it_kw = inst
            samples.append(
                Sample(
                    ts=ts,
                    it_kw=_num(row, "it_power_kw", required=True) or 0.0,
                    fac_kw=_num(row, "facility_power_kw", required=True) or 0.0,
                    water_l=_num(row, "water_liters", required=False),
                    renew_kwh=_num(row, "renewable_energy_kwh", required=False),
                    reuse_kwh=_num(row, "reused_heat_kwh", required=False),
                )
            )
    if not samples:
        raise ValidationError("veri yok")
    before = [s.ts for s in samples]
    samples.sort(key=lambda s: s.ts)
    if before != [s.ts for s in samples]:
        # Sessiz düzeltme yok: sıralama yapıldıysa kullanıcı görsün.
        print("uyarı: girdi zaman sırası bozuk; kronolojik sıralandı", file=sys.stderr)
    return samples, installed_it_kw


def compute(samples: Sequence[Sample], installed_it_kw: float | None = None,
            expected_step_h: float | None = None) -> Metrics:
    m = Metrics(samples=len(samples), installed_it_kw=installed_it_kw)
    it_total = sum(s.it_kw for s in samples)
    m.mean_it_kw = it_total / len(samples)
    m.peak_it_kw = max(s.it_kw for s in samples)

    steps: list[float] = []
    monthly: dict[str, dict[str, float]] = {}

    for prev, cur in zip(samples, samples[1:]):
        step_h = (cur.ts - prev.ts).total_seconds() / 3600.0
        if step_h <= 0:
            m.warnings.append(f"zaman sırası bozuk: {prev.ts} → {cur.ts}")
            continue
        if step_h > 2.0:
            m.warnings.append(f"veri boşluğu: {prev.ts} → {cur.ts} ({step_h:.1f} saat)")
        steps.append(step_h)
        bucket = monthly.setdefault(cur.ts.strftime("%Y-%m"), {"e_it": 0.0, "e_fac": 0.0, "h": 0.0})
        e_it = prev.it_kw * step_h
        e_fac = prev.fac_kw * step_h
        bucket["e_it"] += e_it
        bucket["e_fac"] += e_fac
        bucket["h"] += step_h

    if not steps:
        raise ValidationError("en az iki zaman damgası gerekir")
    # Nominal örnekleme aralığı: tipik (alt medyan) aralık. Boşluklar paydaya katılmaz.
    steps_sorted = sorted(steps)
    step = expected_step_h or (steps_sorted[0] if len(steps_sorted) < 3
                               else statistics.median_low(steps_sorted))
    # Enerji: her örnekleme aralığının başındaki güç × süre
    for prev, cur in zip(samples, samples[1:]):
        h = (cur.ts - prev.ts).total_seconds() / 3600.0
        if h <= 0:
            continue
        m.e_it_kwh += prev.it_kw * h
        m.e_fac_kwh += prev.fac_kw * h
        if prev.water_l is not None:
            m.water_l += prev.water_l
        if prev.renew_kwh is not None:
            m.renew_kwh += prev.renew_kwh
        if prev.reuse_kwh is not None:
            m.reuse_kwh += prev.reuse_kwh

    span_h = (samples[-1].ts - samples[0].ts).total_seconds() / 3600.0 + step
    m.expected_samples = max(1, round(span_h / step))
    m.completeness = min(1.0, len(samples) / m.expected_samples)

    if m.e_it_kwh > 0:
        m.pue = m.e_fac_kwh / m.e_it_kwh
        if m.water_l:
            m.wue = m.water_l / m.e_it_kwh
        if installed_it_kw:
            m.utilization = m.mean_it_kw / installed_it_kw
    if m.e_fac_kwh > 0:
        if m.renew_kwh:
            m.ref = m.renew_kwh / m.e_fac_kwh
        if m.reuse_kwh:
            m.erf = m.reuse_kwh / m.e_fac_kwh

    for key in sorted(monthly):
        b = monthly[key]
        m.monthly.append({
            "month": key,
            "pue": round(b["e_fac"] / b["e_it"], 3) if b["e_it"] else None,
            "e_it_kwh": round(b["e_it"], 1),
            "e_fac_kwh": round(b["e_fac"], 1),
        })
    if m.monthly:
        pues = [x["pue"] for x in m.monthly if x["pue"]]
        if pues:
            m.pue_min, m.pue_max = min(pues), max(pues)
    if m.completeness is not None and m.completeness < 0.95:
        m.warnings.append(f"veri bütünlüğü %{m.completeness * 100:.1f} — rapor öncesi doğrula")
    return m


def to_json(m: Metrics, meta: dict) -> dict:
    def r(v, nd=3):
        return None if v is None else round(v, nd)

    return {
        "meta": meta,
        "kpi": {
            "pue": r(m.pue), "pue_monthly_min": r(m.pue_min), "pue_monthly_max": r(m.pue_max),
            "wue_l_per_kwh": r(m.wue), "ref": r(m.ref), "erf": r(m.erf),
            "utilization": r(m.utilization), "completeness": r(m.completeness, 4),
            "energy_it_kwh": r(m.e_it_kwh, 1), "energy_facility_kwh": r(m.e_fac_kwh, 1),
            "peak_it_kw": r(m.peak_it_kw, 1), "mean_it_kw": r(m.mean_it_kw, 1),
            "installed_it_kw": m.installed_it_kw,
        },
        "monthly": m.monthly,
        "warnings": m.warnings,
    }
