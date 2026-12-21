"""İP5: 'Ucuz elektrik her zaman temiz elektrik midir?' Pearson korelasyon analizi iskeleti."""

from dataclasses import dataclass


@dataclass(frozen=True)
class CorrelationResult:
    """Elektrik piyasa fiyatı (PTF) ile karbon yoğunluğu arasındaki Pearson korelasyon sonucu."""

    pearson_r: float
    p_value: float
    sample_size: int


class PriceCarbonCorrelationAnalyzer:
    """EPİAŞ PTF (TRY/MWh) ve karbon yoğunluğu (gCO2/kWh) serilerini analiz eder."""

    def compute_pearson(
        self,
        prices_try_mwh: list[float],
        carbon_intensities_gco2_kwh: list[float],
    ) -> CorrelationResult:
        """İki zaman serisi arasındaki Pearson korelasyon katsayısını ve p-değerini hesaplar."""
        raise NotImplementedError(
            "İP5: Fiyat-karbon Pearson korelasyon analizi henüz uygulanmadı."
        )
