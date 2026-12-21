# KubeShift: Karbon-Farkında Kubernetes Zamanlayıcısı

Türkiye ulusal elektrik şebekesinden (**EPİAŞ Şeffaflık Platformu**, `eptr2`) anlık üretim verilerini çeken, önümüzdeki 24–48 saatin karbon yoğunluğunu (`gCO2/kWh`) olasılıksal olarak (güven aralığı / hata payı ile) tahmin eden ve acil olmayan (*delay-tolerant*) Kubernetes iş yüklerini kullanıcının belirttiği son teslim süresini (*deadline*) aşmadan en temiz enerji saatlerine kaydıran açık kaynaklı zamanlayıcı iskeleti.

## Proje Yapısı (İP1–İP5)

```text
├── data_collector/      # İP1: EPİAŞ eptr2 veri çekimi ve veritabanı katmanı
├── carbon_model/        # İP2 & İP3: Karbon yoğunluğu hesabı, açık veri seti ve olasılıksal ML modeli
├── scheduler/           # İP4: Kubernetes Custom Scheduler / Controller (KubeShift)
├── benchmark/           # İP5: Simülasyon, karbon tasarrufu ve Pearson korelasyon analizleri
├── manifests/           # Örnek Kubernetes Pod/Job YAML dosyaları (deadline anotasyonlu)
├── docs/                # Mimari tasarım ve açık kaynak veri seti dokümantasyonu
├── .env.example         # Ortam değişkenleri şablonu (EPİAŞ kimlik bilgileri vb.)
├── pyproject.toml       # Python proje ve test yapılandırması
└── requirements.txt     # Temel Python bağımlılıkları
```

## Kurulum ve Doğrulama

1. Ortam değişkenleri şablonunu kopyalayın (gerçek değerleri `.env` içine girin, repoya eklemeyin):
   ```bash
   cp .env.example .env
   ```
2. İsteğe bağlı sanal ortam oluşturup bağımlılıkları yükleyin:
   ```bash
   python -m venv .venv
   # Windows PowerShell:
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
3. Tüm modüllerin birim testlerini standart kütüphane (`unittest`) veya `pytest` ile çalıştırın:
   ```bash
   python -m unittest discover -s data_collector/tests -v
   python -m unittest discover -s carbon_model/tests -v
   python -m unittest discover -s scheduler/tests -v
   python -m unittest discover -s benchmark/tests -v
   ```
