"""Risk 1 B Planı: EPİAŞ API erişilemediğinde devreye giren sezgisel yedek veri akışı."""

from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
from typing import Callable

from carbon_model.intensity import HourlyCarbonRecord
from data_collector.epias_client import (
    EpiasClient,
    EpiasClientError,
    GenerationSnapshot,
    normalize_hour_timestamp,
)
from data_collector.storage import CarbonDataStore

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class FetchResult:
    """Canlı API veya Risk 1 B Planı yedek akışı sonucu."""

    snapshots: list[GenerationSnapshot]
    used_fallback: bool
    error_message: str | None = None


def _average_snapshots(
    target_ts: datetime, samples: list[GenerationSnapshot]
) -> GenerationSnapshot:
    """Aynı gün ve saate ait geçmiş örneklerin kaynak bazlı ortalamasını hesaplar."""
    all_sources: set[str] = set()
    for sample in samples:
        all_sources.update(sample.generation_mwh_by_source.keys())

    avg_sources: dict[str, float] = {}
    for source in sorted(all_sources):
        values = [s.generation_mwh_by_source.get(source, 0.0) for s in samples]
        avg_sources[source] = sum(values) / len(values)

    mcp_values = [s.mcp_try_mwh for s in samples if s.mcp_try_mwh is not None]
    avg_mcp = (sum(mcp_values) / len(mcp_values)) if mcp_values else None

    return GenerationSnapshot(
        timestamp=target_ts,
        generation_mwh_by_source=avg_sources,
        mcp_try_mwh=avg_mcp,
        is_imputed=True,
        is_fallback=True,
    )


def estimate_snapshots_from_history(
    store: CarbonDataStore,
    start: datetime,
    end: datetime,
    lookback_weeks: int = 4,
) -> list[GenerationSnapshot]:
    """Önceki haftaların aynı gün ve saatindeki verilerden yedek saatlik seriler üretir."""
    start_hour = normalize_hour_timestamp(start)
    end_hour = normalize_hour_timestamp(end)
    if end_hour < start_hour:
        raise ValueError("Bitiş zamanı başlangıç zamanından önce olamaz.")

    estimated: list[GenerationSnapshot] = []
    cursor = start_hour
    while cursor <= end_hour:
        samples = store.load_same_weekday_snapshots(cursor, lookback_weeks=lookback_weeks)
        if samples:
            estimated.append(_average_snapshots(cursor, samples))
        else:
            logger.warning(
                "Risk 1 B Planı: %s için önceki %d haftada aynı gün/saat kaydı bulunamadı.",
                cursor.isoformat(),
                lookback_weeks,
            )
        cursor += timedelta(hours=1)

    return estimated


def fetch_with_fallback(
    client: EpiasClient,
    store: CarbonDataStore,
    start: datetime,
    end: datetime,
    include_mcp: bool = True,
    lookback_weeks: int = 4,
) -> FetchResult:
    """Canlı EPİAŞ çekimini dener; ağ/auth/API hatasında Risk 1 B Planına geçer."""
    try:
        snapshots = client.fetch_hourly_generation(
            start=start,
            end=end,
            include_mcp=include_mcp,
        )
        return FetchResult(snapshots=snapshots, used_fallback=False, error_message=None)
    except EpiasClientError as exc:
        logger.warning(
            "EPİAŞ API erişim/kimlik hatası (%s). Risk 1 B Planı (geçmiş hafta ortalaması) devrede.",
            exc,
        )
        fallback_snapshots = estimate_snapshots_from_history(
            store=store,
            start=start,
            end=end,
            lookback_weeks=lookback_weeks,
        )
        return FetchResult(
            snapshots=fallback_snapshots,
            used_fallback=True,
            error_message=str(exc),
        )


def build_heuristic_forecaster_history(
    store: CarbonDataStore,
    reference_time: datetime,
    intensity_fn: Callable[[GenerationSnapshot], float],
    lookback_weeks: int = 4,
) -> list[HourlyCarbonRecord]:
    """Veritabanındaki son haftaların kayıtlarını HeuristicFallbackForecaster girdisine çevirir."""
    end_hour = normalize_hour_timestamp(reference_time)
    start_hour = end_hour - timedelta(weeks=lookback_weeks)
    snapshots = store.load_snapshots(start_hour, end_hour)

    records: list[HourlyCarbonRecord] = []
    renewable_keys = {
        "solar",
        "wind",
        "dammed_hydro",
        "run_of_river_hydro",
        "geothermal",
        "biomass",
    }
    for snap in snapshots:
        total = snap.total_generation_mwh
        renewable_total = sum(
            snap.generation_mwh_by_source.get(k, 0.0) for k in renewable_keys
        )
        renewable_share = (renewable_total / total) if total > 0 else 0.0
        records.append(
            HourlyCarbonRecord(
                timestamp=snap.timestamp,
                carbon_intensity_gco2_kwh=float(intensity_fn(snap)),
                total_generation_mwh=total,
                renewable_share=renewable_share,
            )
        )
    return records
