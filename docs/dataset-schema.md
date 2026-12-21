# Türkiye Şebekesi Saatlik Karbon Yoğunluğu Açık Veri Seti Şeması (İP2 / Hedef 4)

`carbon_model.dataset_builder.CarbonDatasetBuilder` tarafından üretilecek açık kaynak veri seti için planlanan temel sütunlar:

| Sütun | Tip | Birim / Format | Açıklama |
| --- | --- | --- | --- |
| `timestamp` | `datetime` | ISO-8601 (`+03:00` / UTC) | Saatlik ölçüm zaman damgası |
| `carbon_intensity_gco2_kwh` | `float` | `gCO2/kWh` | Kaynak ağırlıklı saatlik şebeke karbon yoğunluğu |
| `total_generation_mwh` | `float` | `MWh` | Toplam saatlik elektrik üretimi |
| `renewable_share` | `float` | `[0.0, 1.0]` | Yenilenebilir kaynakların (güneş, rüzgar, hidro, jeotermal, biyokütle) toplam üretimdeki payı |
| `mcp_try_mwh` | `float` | `TRY/MWh` | EPİAŞ Piyasa Takas Fiyatı (İP5 korelasyon analizi için opsiyonel) |
