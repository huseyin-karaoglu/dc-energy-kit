"""Markdown + HTML rapor üretimi (bağımlılıksız)."""
from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path

from .core import Metrics, to_json


def _fmt(v, nd=2, suffix=""):
    if v is None:
        return "n/a"
    if isinstance(v, float):
        return f"{v:.{nd}f}{suffix}"
    return f"{v}{suffix}"


def _svg_bars(monthly: list[dict], width: int = 720, height: int = 180) -> str:
    points = [m for m in monthly if m["pue"]]
    if not points:
        return ""
    pad, bar_gap = 34, 8
    lo = min(p["pue"] for p in points) - 0.05
    hi = max(p["pue"] for p in points) + 0.05
    span = max(hi - lo, 0.01)
    inner_w = width - pad * 2
    bar_w = max(6, (inner_w - bar_gap * (len(points) - 1)) / len(points))
    esc = html.escape
    parts = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Aylık PUE" '
             f'style="width:100%;height:auto;max-width:{width}px">']
    parts.append(f'<line x1="{pad}" y1="{height - 28}" x2="{width - pad}" y2="{height - 28}" '
                 f'stroke="currentColor" stroke-opacity=".25"/>')
    for i, p in enumerate(points):
        h = (p["pue"] - lo) / span * (height - 64)
        x = pad + i * (bar_w + bar_gap)
        y = height - 28 - h
        parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{h:.1f}" '
                     f'rx="2" fill="currentColor" fill-opacity=".55"><title>{esc(p["month"])}: '
                     f'PUE {p["pue"]:.3f}</title></rect>')
        parts.append(f'<text x="{x + bar_w / 2:.1f}" y="{height - 12}" font-size="10" '
                     f'text-anchor="middle" fill="currentColor" fill-opacity=".7">{esc(p["month"][2:])}</text>')
        parts.append(f'<text x="{x + bar_w / 2:.1f}" y="{y - 5:.1f}" font-size="10" '
                     f'text-anchor="middle" fill="currentColor" fill-opacity=".85">{p["pue"]:.2f}</text>')
    parts.append("</svg>")
    return "".join(parts)


def render_markdown(m: Metrics, meta: dict) -> str:
    lines = [
        f"# Veri merkezi enerji raporu — {meta.get('name', 'isimsiz tesis')}",
        "",
        f"- Konum: {meta.get('location', 'n/a')}",
        f"- Tesis tipi: {meta.get('type', 'n/a')}",
        f"- Raporlama dönemi: {meta.get('period', 'n/a')}",
        f"- Üretim zamanı: {meta.get('generated_at', '')}",
        f"- Kurulu IT gücü: {_fmt(m.installed_it_kw, 1, ' kW')}",
        "",
        "## KPI özeti",
        "",
        "| Metrik | Değer | Formül |",
        "|---|---|---|",
        f"| PUE (yıllık) | {_fmt(m.pue)} | Σ tesis enerjisi / Σ IT enerjisi |",
        f"| PUE (aylık min–maks) | {_fmt(m.pue_min)} – {_fmt(m.pue_max)} | aylık ağırlıklı oran |",
        f"| WUE | {_fmt(m.wue, 2, ' L/kWh')} | toplam su (L) / IT enerjisi (kWh) |",
        f"| REF | {_fmt(m.ref)} | yenilenebilir enerji / tesis enerjisi |",
        f"| ERF | {_fmt(m.erf)} | geri kazanılan ısı / tesis enerjisi |",
        f"| Kullanım | {_fmt(m.utilization)} | ortalama IT yükü / kurulu IT gücü |",
        f"| Veri bütünlüğü | {_fmt(m.completeness, 3)} | örnek sayısı / beklenen örnek |",
        "",
        "## Aylık kırılım",
        "",
        "| Ay | IT enerjisi (kWh) | Tesis enerjisi (kWh) | PUE |",
        "|---|---|---|---|",
    ]
    for row in m.monthly:
        lines.append(f"| {row['month']} | {row['e_it_kwh']:,.0f} | {row['e_fac_kwh']:,.0f} | "
                     f"{row['pue'] if row['pue'] is not None else 'n/a'} |")
    if m.warnings:
        lines += ["", "## Uyarılar", ""] + [f"- {w}" for w in m.warnings]
    lines += [
        "",
        "## Yöntem ve sınırlar",
        "",
        "- PUE, EN 50600-4 serisindeki tanıma göre **ağırlıklı enerji oranı** olarak hesaplanır;",
        "  güç örneklerinin aritmetik ortalaması değildir.",
        "- Her örnekleme aralığında enerji = aralık başındaki güç × aralık süresi (sol Riemann).",
        "  Örnekleme aralığı düzensizse sonuç yaklaşıktır; `completeness` ve uyarılar bunu gösterir.",
        "- Su ve ısı geri kazanımı yalnız veri varsa raporlanır; eksikse `n/a` yazılır, tahmin edilmez.",
        "- Bu rapor bir uyum beyanı değildir; EED m.12 bildiriminin **veri hazırlık** adımıdır.",
    ]
    return "\n".join(lines) + "\n"


def render_html(m: Metrics, meta: dict) -> str:
    esc = html.escape
    rows = "".join(
        f"<tr><td>{esc(r['month'])}</td><td>{r['e_it_kwh']:,.0f}</td>"
        f"<td>{r['e_fac_kwh']:,.0f}</td><td>{r['pue'] if r['pue'] is not None else 'n/a'}</td></tr>"
        for r in m.monthly
    )
    warn = "".join(f"<li>{esc(w)}</li>" for w in m.warnings) or "<li>Uyarı yok.</li>"
    return f"""<!DOCTYPE html>
<html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Enerji raporu — {esc(meta.get('name',''))}</title>
<style>
:root{{color-scheme:light dark}}
body{{margin:0;padding:32px;font:15px/1.55 ui-sans-serif,-apple-system,"Segoe UI",Roboto,sans-serif;
max-width:900px;margin:0 auto;color:#1b2430;background:#fff}}
h1{{font-size:26px;letter-spacing:-.4px;margin:0 0 4px}} .sub{{color:#5c6775;margin:0 0 24px}}
h2{{font-size:13px;text-transform:uppercase;letter-spacing:.9px;color:#5c6775;margin:32px 0 10px;
border-bottom:1px solid #e2e6ec;padding-bottom:6px}}
table{{width:100%;border-collapse:collapse;font-size:14px}}
th,td{{text-align:left;padding:7px 9px;border-bottom:1px solid #eef1f5}}
th{{font-size:11px;text-transform:uppercase;letter-spacing:.5px;color:#5c6775}}
.kpi{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}}
.kpi div{{border:1px solid #e2e6ec;border-radius:10px;padding:12px}}
.kpi b{{display:block;font-size:24px;letter-spacing:-.5px}} .kpi span{{font-size:11.5px;color:#5c6775}}
ul.warn{{background:#fff8e8;border-left:3px solid #c9860f;padding:10px 10px 10px 28px;border-radius:0 8px 8px 0}}
footer{{margin-top:36px;color:#5c6775;font-size:12px}}
@media (prefers-color-scheme:dark){{body{{background:#0f1115;color:#e7e9ee}}
th,td{{border-color:#242a33}} .kpi div{{border-color:#242a33}} h2{{border-color:#242a33}}
ul.warn{{background:#1e1a10}}}}
</style></head><body>
<h1>{esc(meta.get('name','Veri merkezi'))}</h1>
<p class="sub">{esc(meta.get('location','n/a'))} · {esc(str(meta.get('type','n/a')))} · dönem: {esc(str(meta.get('period','n/a')))}</p>
<div class="kpi">
  <div><b>{_fmt(m.pue)}</b><span>PUE (yıllık)</span></div>
  <div><b>{_fmt(m.wue,2)}</b><span>WUE, L/kWh</span></div>
  <div><b>{_fmt(m.ref)}</b><span>REF</span></div>
  <div><b>{_fmt(m.erf)}</b><span>ERF</span></div>
  <div><b>{_fmt(m.utilization)}</b><span>kullanım</span></div>
  <div><b>{_fmt(m.completeness,3)}</b><span>veri bütünlüğü</span></div>
</div>
<h2>Aylık PUE</h2>{_svg_bars(m.monthly)}
<h2>Aylık kırılım</h2>
<table><thead><tr><th>Ay</th><th>IT kWh</th><th>Tesis kWh</th><th>PUE</th></tr></thead><tbody>{rows}</tbody></table>
<h2>Uyarılar</h2><ul class="warn">{warn}</ul>
<footer>dc-energy-kit · örnek veri üzerinde üretildi · uyum beyanı değildir<br>
Üretim: {esc(meta.get('generated_at',''))}</footer>
</body></html>"""


def write_reports(m: Metrics, meta: dict, out_dir: str | Path) -> tuple[Path, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    meta = dict(meta)
    meta.setdefault("generated_at", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
    (out / "summary.json").write_text(json.dumps(to_json(m, meta), ensure_ascii=False, indent=1),
                                      encoding="utf-8")
    md = out / "report.md"
    md.write_text(render_markdown(m, meta), encoding="utf-8")
    html_path = out / "index.html"
    html_path.write_text(render_html(m, meta), encoding="utf-8")
    return md, html_path
