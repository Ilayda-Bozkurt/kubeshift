"""İP3: 24-48 saatlik olasılıksal karbon yoğunluğu tahmini ve Risk 1 B Planı iskeleti."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime

from carbon_model.intensity import HourlyCarbonRecord


@dataclass(frozen=True)
class ProbabilisticForecastPoint:
    """Belirli bir saat için olasılıksal tahmin (nokta tahmini + güven aralığı)."""

    timestamp: datetime
    mean_gco2_kwh: float
    lower_bound_gco2_kwh: float
    upper_bound_gco2_kwh: float
    confidence_level: float = 0.90

    @property
    def worst_case_gco2_kwh(self) -> float:
        """Risk 2 B Planı için hata payının üst sınırını (en kötü senaryo) döndürür."""
        return self.upper_bound_gco2_kwh


class BaseCarbonForecaster(ABC):
    """Tüm tahmin modelleri (LSTM ve Sezgisel B Planı) için ortak arayüz."""

    @abstractmethod
    def predict(
        self, history: list[HourlyCarbonRecord], horizon_hours: int = 48
    ) -> list[ProbabilisticForecastPoint]:
        """Önümüzdeki horizon_hours (24-48 saat) için olasılıksal tahmin üretir."""


class ProbabilisticCarbonForecaster(BaseCarbonForecaster):
    """İP3: Zaman serisi (ör. LSTM) tabanlı olasılıksal karbon yoğunluğu tahmin iskeleti."""

    def __init__(self, confidence_level: float = 0.90) -> None:
        self.confidence_level = confidence_level

    def fit(self, training_data: list[HourlyCarbonRecord]) -> None:
        """Modeli eğitim veri seti ve hiperparametre optimizasyonu ile eğitir."""
        raise NotImplementedError("İP3: Olasılıksal ML modeli eğitimi henüz uygulanmadı.")

    def predict(
        self, history: list[HourlyCarbonRecord], horizon_hours: int = 48
    ) -> list[ProbabilisticForecastPoint]:
        """Güven aralığı ile 24-48 saatlik tahmin üretir."""
        raise NotImplementedError("İP3: Olasılıksal tahmin çıkarımı henüz uygulanmadı.")


class HeuristicFallbackForecaster(BaseCarbonForecaster):
    """Risk 1 B Planı: EPİAŞ API kesintisinde önceki haftaların aynı gününü baz alan sezgisel tahmin."""

    def predict(
        self, history: list[HourlyCarbonRecord], horizon_hours: int = 48
    ) -> list[ProbabilisticForecastPoint]:
        """Önceki haftaların aynı gün ortalamasına göre yedek tahmin üretir."""
        raise NotImplementedError(
            "Risk 1 B Planı: Sezgisel (heuristic) yedek tahmin henüz uygulanmadı."
        )
