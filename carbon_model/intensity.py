"""İP2: Türkiye elektrik şebekesi için saatlik karbon yoğunluğu (gCO2/kWh) modeli iskeleti."""

from dataclasses import dataclass
from datetime import datetime
from typing import Mapping


@dataclass(frozen=True)
class HourlyCarbonRecord:
    """Etiketlenmiş saatlik karbon yoğunluğu veri noktası (gCO2/kWh)."""

    timestamp: datetime
    carbon_intensity_gco2_kwh: float
    total_generation_mwh: float
    renewable_share: float


class CarbonIntensityCalculator:
    """Kaynak bazlı üretim verilerinden ağırlıklı karbon yoğunluğu hesaplama iskeleti."""

    def __init__(self, emission_factors_gco2_kwh: Mapping[str, float]) -> None:
        self.emission_factors = dict(emission_factors_gco2_kwh)

    def calculate(self, generation_mwh_by_source: Mapping[str, float]) -> float:
        """Verilen saatlik üretim dağılımından gCO2/kWh cinsinden yoğunluk hesaplar."""
        raise NotImplementedError(
            "İP2: Karbon yoğunluğu matematiksel modeli henüz uygulanmadı."
        )
