# Veri merkezi enerji raporu — Demo Veri Merkezi (sentetik veri)

- Konum: Örnek konum
- Tesis tipi: colocation
- Raporlama dönemi: Ocak–Şubat 2026 (59 gün, saatlik)
- Üretim zamanı: 2026-12-15 15:01 UTC
- Kurulu IT gücü: 900.0 kW

## KPI özeti

| Metrik | Değer | Formül |
|---|---|---|
| PUE (yıllık) | 1.46 | Σ tesis enerjisi / Σ IT enerjisi |
| PUE (aylık min–maks) | 1.45 – 1.47 | aylık ağırlıklı oran |
| WUE | 2.00 L/kWh | toplam su (L) / IT enerjisi (kWh) |
| REF | 0.33 | yenilenebilir enerji / tesis enerjisi |
| ERF | 0.04 | geri kazanılan ısı / tesis enerjisi |
| Kullanım | 0.48 | ortalama IT yükü / kurulu IT gücü |
| Veri bütünlüğü | 1.000 | örnek sayısı / beklenen örnek |

## Aylık kırılım

| Ay | IT enerjisi (kWh) | Tesis enerjisi (kWh) | PUE |
|---|---|---|---|
| 2026-01 | 319,598 | 469,616 | 1.469 |
| 2026-02 | 289,280 | 419,817 | 1.451 |

## Yöntem ve sınırlar

- PUE, EN 50600-4 serisindeki tanıma göre **ağırlıklı enerji oranı** olarak hesaplanır;
  güç örneklerinin aritmetik ortalaması değildir.
- Her örnekleme aralığında enerji = aralık başındaki güç × aralık süresi (sol Riemann).
  Örnekleme aralığı düzensizse sonuç yaklaşıktır; `completeness` ve uyarılar bunu gösterir.
- Su ve ısı geri kazanımı yalnız veri varsa raporlanır; eksikse `n/a` yazılır, tahmin edilmez.
- Bu rapor bir uyum beyanı değildir; EED m.12 bildiriminin **veri hazırlık** adımıdır.
