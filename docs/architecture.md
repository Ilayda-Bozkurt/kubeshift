# KubeShift Mimari Tasarım Özeti (İP1–İP5)

Bu doküman, TÜBİTAK proje önerisindeki beş iş paketinin (**İP1–İP5**) modüler yazılım mimarisini, veri akışını ve risk yönetimi B planlarını özetler.

## 1. Sistem Akışı (İP1 → İP5)

```mermaid
flowchart TD
    IP1["İP1: data_collector (EPİAŞ eptr2 + Veritabanı)"] --> IP2["İP2: carbon_model.intensity & dataset_builder (gCO2/kWh + Açık Veri Seti)"]
    IP2 --> IP3["İP3: carbon_model.forecaster (24-48s Olasılıksal LSTM Tahmini)"]
    IP3 --> IP4["İP4: scheduler (KubeShift Custom Scheduler + Deadline Anotasyonları)"]
    IP1 --> IP5["İP5: benchmark.correlation (PTF Fiyat-Karbon Pearson Analizi)"]
    IP4 --> IP5["İP5: benchmark.simulator (kube-scheduler vs KubeShift Kıyaslama)"]
```

## 2. İş Paketleri ve Modül Sorumlulukları

- **İP1 (`data_collector/`)**: EPİAŞ Şeffaflık Platformu ile `eptr2` üzerinden kalıcı entegrasyon sağlar; saatlik yenilenebilir/fosil üretim verilerini ve PTF (MCP) fiyatlarını çeker, yerel SQLite/PostgreSQL veritabanına yazar. Kimlik bilgileri yalnızca `.env` / ortam değişkenlerinden okunur.
- **İP2 (`carbon_model/intensity.py`, `dataset_builder.py`)**: Ham üretim verilerinden Türkiye şebekesinin saatlik karbon yoğunluğunu (`gCO2/kWh`) matematiksel olarak hesaplar ve "Açık Kaynak Şebeke Karbon Yoğunluğu Veri Seti"ni üretir.
- **İP3 (`carbon_model/forecaster.py`)**: Etiketlenmiş karbon veri seti üzerinde 24–48 saatlik zaman serisi tahmini (örn. LSTM) yapar; yalnızca nokta tahmini değil, güven aralığı (`lower_bound`, `mean`, `upper_bound`) üretir.
- **İP4 (`scheduler/`, `manifests/`)**: Kubernetes `kube-scheduler` akışına alternatif olarak `schedulerName: kubeshift-scheduler` atanan Pod/Job nesnelerini izler. `kubeshift.io/delay-tolerant`, `kubeshift.io/deadline` ve `kubeshift.io/estimated-duration-hours` anotasyonlarını okuyarak acil olmayan işleri son teslim süresini aşmadan en düşük karbonlu saatlere kaydırır.
- **İP5 (`benchmark/`)**: Minikube / kind / DevOps Lab simülasyon ortamında standart `kube-scheduler` ile `KubeShift` arasındaki karbon tasarrufu (`%`) farkını ölçer ve *"Ucuz elektrik her zaman temiz elektrik midir?"* hipotezini Pearson korelasyonuyla test eder.

## 3. Risk Yönetimi ve B Planı Entegrasyonu

1. **Risk 1 (EPİAŞ API Kesintisi)**: `HeuristicFallbackForecaster`, API erişilemediğinde önceki haftaların aynı gününe ait ortalama karbon yoğunluğunu baz alan sezgisel (*heuristic*) yedek algoritmaya geçiş için ortak `BaseCarbonForecaster` arayüzünü uygular.
2. **Risk 2 (Tahmin Hatası / Deadline Aşımı)**: `CarbonAwarePolicy`, `use_worst_case_risk=True` modunda `ProbabilisticForecastPoint.worst_case_gco2_kwh` (`upper_bound_gco2_kwh`) değerini esas alarak hata payının en kötü senaryosuna göre güvenli zaman penceresi seçer.
