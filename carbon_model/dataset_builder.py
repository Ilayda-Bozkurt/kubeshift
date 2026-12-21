"""İP2: Açık Kaynak Türkiye Şebeke Karbon Yoğunluğu Veri Seti oluşturucu iskeleti."""

from pathlib import Path

from carbon_model.intensity import HourlyCarbonRecord


class CarbonDatasetBuilder:
    """Etiketlenmiş saatlik karbon yoğunluğu kayıtlarını açık kaynak formatında dışa aktarır."""

    def build_and_export(
        self, records: list[HourlyCarbonRecord], output_path: Path
    ) -> Path:
        """Kayıtları standart şemaya göre CSV/Parquet olarak yazar."""
        raise NotImplementedError(
            "İP2: Açık kaynak veri seti oluşturma henüz uygulanmadı."
        )
