# dc-energy-kit

Veri merkezi enerji ve verimlilik metriklerini (PUE, WUE, REF, ERF) ölçüm verisinden hesaplayan,
**bağımlılıksız** ve tek komutla Markdown + HTML rapor üreten küçük bir araç.

Amaç: AB Enerji Verimliliği Direktifi (EED) m.12 kapsamında ≥500 kW veri merkezlerinden istenen
yıllık bildirimin **veri hazırlık** adımını şeffaf hale getirmek. Rapor bir uyum beyanı değildir;
hangi sayının nereden geldiğini gösteren denetlenebilir bir özettir.

> **Örnek çıktı:** [`docs/index.html`](docs/index.html) — sentetik 59 günlük veriyle üretilmiş demo rapor.
> Demo verisi açıkça sentetiktir; gerçek bir tesise ait değildir.

## Neden

2024'ten beri EED m.12, ≥500 kW kurulu IT gücü olan veri merkezlerinde enerji tüketimi, PUE, WUE,
atık ısı geri kazanımı ve yenilenebilir payının yıllık raporlanmasını istiyor (Delegated Regulation
(EU) 2024/1364). Sahadaki tipik sorun ölçümün olmaması değil, **ölçümün rapora dönüşememesi**:
hangi aralık, hangi formül, eksik veri ne olacak?

Bu araç o boşluğu doldurur: CSV alır, metrikleri hesaplar, eksik veriyi **tahmin etmez**, uyarır.

## Hızlı başlangıç

```bash
git clone https://github.com/huseyin-karaoglu/dc-energy-kit.git
cd dc-energy-kit
python3 -m dcenergy demo --out examples/demo_facility.csv --days 59
python3 -m dcenergy report --input examples/demo_facility.csv --out docs \
    --name "Demo Veri Merkezi (sentetik veri)" --location "Örnek konum" --type colocation \
    --period "Ocak–Şubat 2026 (59 gün, saatlik)"
```

Çıktı: `docs/report.md`, `docs/index.html`, `docs/summary.json`.
Python 3.10+; harici paket yok.

## Girdi şeması

| Kolon | Zorunlu | Birim | Not |
|---|---|---|---|
| `timestamp` | ✅ | ISO 8601 | düzensiz aralık olabilir; uyarılır |
| `it_power_kw` | ✅ | kW | IT yükü (sunucu + depolama + ağ) |
| `facility_power_kw` | ✅ | kW | tesis toplamı (IT + soğutma + kayıplar) |
| `water_liters` | — | L | aralık tüketimi |
| `renewable_energy_kwh` | — | kWh | aralık yenilenebilir enerji |
| `reused_heat_kwh` | — | kWh | aralık geri kazanılan ısı |
| `installed_it_kw` | — | kW | kurulu IT gücü (kullanım oranı için) |

Eksik opsiyonel kolon `n/a` üretir; **tahmin edilmez**.

CSV başlıkları farklıysa, şema kolonlarını CSV'deki başlıklara eşleyen bir
`mapping.json` dosyası verilebilir:

```json
{
  "timestamp": "Time",
  "it_power_kw": "IT Load",
  "facility_power_kw": "Total Load"
}
```

```bash
python3 -m dcenergy report --input export.csv --map mapping.json
```

Listelenmeyen kolonlar şemadaki adlarıyla okunur. Açıkça eşlenen başlıklar
CSV'de bulunmalı ve birden fazla kolona eşlenmemelidir. Eşleme yalnızca
başlıkları değiştirir; veriler tablodaki birimlerde olmalıdır.

## Hesaplar

| Metrik | Formül | Not |
|---|---|---|
| PUE | Σ tesis enerjisi / Σ IT enerjisi | enerji ağırlıklı; güç ortalaması değil |
| WUE | toplam su (L) / IT enerjisi (kWh) | EN 50600-4 serisi tanımı |
| REF | yenilenebilir enerji / tesis enerjisi | |
| ERF | geri kazanılan ısı / tesis enerjisi | |
| kullanım | ortalama IT yükü / kurulu IT gücü | |
| bütünlük | örnek sayısı / beklenen örnek | nominal aralık = alt medyan |

Enerji entegrasyonu: her aralıkta `aralık başındaki güç × süre` (sol Riemann). Düzensiz örneklemede
sonuç yaklaşıktır ve araç bunu `warnings` + `completeness` ile bildirir.

## Tasarım kararları

1. **Uydurma yok.** Su/ısı verisi yoksa metrik `null` döner; sıfır varsayılmaz.
2. **Sessiz düzeltme yok.** Negatif değer, bozuk timestamp, eksik kolon → hata (çıkış kodu 2).
3. **Boşluk görünür.** >2 saatlik aralık uyarı üretir ve bütünlük oranını düşürür.
4. **Tek dosya çıktı.** HTML kendi kendine yeterli; harici CSS/JS/font yok.

## Testler

```bash
python3 -m unittest discover -s tests -t . -v
```

Bilinen değerlerle (PUE 1,5 / WUE 2,0 / REF 0,2), eksik veri, negatif değer, boşluk ve ay kırılımı
senaryoları test edilir. CI: GitHub Actions, Python 3.11–3.13.

## Sınırlar

- DCIM/SNMP/Modbus bağlayıcısı yok; CSV ile çalışır (yol haritasında).
- Soğutma alt sistemleri için pPUE ayrıştırması yok.
- Emisyon (karbon) hesabı yok; yalnız enerji/su metrikleri.
- EED bildirim formatı ülkeye göre değişir; bu araç **veri hazırlığı** üretir, resmî formu doldurmaz.

## Yol haritası

- [x] DCIM CSV varyantları için kolon eşleme (`--map`)
- [ ] pPUE / soğutma ayrıştırması
- [ ] Yıllık EED özet şablonu (ülke bazlı alan seti)
- [ ] NIS2 olay kaydı ile aynı depoda raporlama

## Lisans

MIT — bkz. [LICENSE](LICENSE).

Yazan: **Hüseyin Karaoğlu** — Kritik Altyapı ve Veri Merkezi Yöneticisi · 20+ yıl BT altyapı; 2018'den beri test ve devreye alma.
Bu araç, 2025–2026 dönemindeki bağımsız çalışmanın parçası olarak açık kaynak yayımlanmıştır.
