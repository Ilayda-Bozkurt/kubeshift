"""İP1: EPİAŞ Şeffaflık Platformu (eptr2) istemcisi ve veri doğrulama katmanı."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import logging
import math
import re
from typing import Any, Callable, Mapping

import pandas as pd

from data_collector.config import EpiasConfig

logger = logging.getLogger(__name__)

TR_TIMEZONE = timezone(timedelta(hours=3))

EPIAS_SOURCE_MAP: dict[str, str] = {
    "sun": "solar",
    "wind": "wind",
    "dammedHydro": "dammed_hydro",
    "river": "run_of_river_hydro",
    "geothermal": "geothermal",
    "biomass": "biomass",
    "naturalGas": "natural_gas",
    "importCoal": "import_coal",
    "lignite": "lignite",
    "blackCoal": "hard_coal",
    "asphaltiteCoal": "asphaltite_coal",
    "fueloil": "fuel_oil",
    "naphta": "naphtha",
    "lng": "lng",
    "wasteheat": "waste_heat",
    "importExport": "import_export",
}

_NON_SOURCE_COLUMNS = frozenset({"date", "hour", "time", "dt", "total", "contract"})


class EpiasClientError(RuntimeError):
    """EPİAŞ API istemcisi için temel hata sınıfı."""


class EpiasAuthenticationError(EpiasClientError):
    """EPİAŞ kimlik doğrulama / TGT oturum hatası."""


class EpiasConnectionError(EpiasClientError):
    """EPİAŞ API ağ, zaman aşımı veya sunucu erişim hatası."""


@dataclass(frozen=True)
class GenerationSnapshot:
    """Tek bir saatlik dilim için kaynak bazlı elektrik üretim ve piyasa verisi."""

    timestamp: datetime
    generation_mwh_by_source: Mapping[str, float]
    mcp_try_mwh: float | None = None
    is_imputed: bool = False
    is_fallback: bool = False

    @property
    def total_generation_mwh(self) -> float:
        """Saatlik toplam net üretimi (MWh) döndürür."""
        return float(sum(self.generation_mwh_by_source.values()))


@dataclass(frozen=True)
class DataQualityReport:
    """Çekilen saatlik veri setinin eksik saat ve NaN temizleme raporu."""

    expected_hours: int
    received_hours: int
    duplicate_hours_removed: int
    missing_timestamps: list[datetime]
    nan_cells_repaired: int
    imputed_hours: int


def _camel_to_snake(name: str) -> str:
    """Beklenmeyen EPİAŞ alan adlarını tutarlı snake_case anahtarlara dönüştürür."""
    s1 = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", name)
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s1).lower()


def normalize_hour_timestamp(value: datetime | str) -> datetime:
    """Zaman damgasını saat hassasiyetinde UTC+3 (Türkiye saati) biçimine normalleştirir."""
    dt = datetime.fromisoformat(value) if isinstance(value, str) else value
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TR_TIMEZONE)
    else:
        dt = dt.astimezone(TR_TIMEZONE)
    return dt.replace(minute=0, second=0, microsecond=0)


def _is_nan_or_none(value: Any) -> bool:
    if value is None:
        return True
    try:
        num = float(value)
    except (TypeError, ValueError):
        return True
    return math.isnan(num) or math.isinf(num)


def _format_epias_date(dt: datetime) -> str:
    """eptr2 çağrıları için YYYY-MM-DD tarih dizesi üretir."""
    return normalize_hour_timestamp(dt).strftime("%Y-%m-%d")


def _extract_timestamp_from_row(row: Mapping[str, Any]) -> datetime:
    raw_dt = row.get("date") or row.get("dt")
    if raw_dt is None:
        raise EpiasClientError("EPİAŞ yanıt satırında 'date' alanı bulunamadı.")
    dt = normalize_hour_timestamp(raw_dt)
    # EPİAŞ bazen date alanını gün başlangıcında verip saati ayrı "hour" sütununda tutabilir.
    if "hour" in row and not _is_nan_or_none(row["hour"]) and isinstance(raw_dt, str) and "T" not in raw_dt:
        hour_val = int(float(row["hour"]))
        if 0 <= hour_val <= 23:
            dt = dt.replace(hour=hour_val)
    return dt


def clean_and_validate_snapshots(
    snapshots: list[GenerationSnapshot],
    start: datetime,
    end: datetime,
    fill_missing: bool = True,
) -> tuple[list[GenerationSnapshot], DataQualityReport]:
    """Tekrarlayan saatleri temizler, NaN değerleri onarır ve eksik saatleri tespit edip doldurur."""
    start_hour = normalize_hour_timestamp(start)
    end_hour = normalize_hour_timestamp(end)
    if end_hour < start_hour:
        raise ValueError("Bitiş zamanı başlangıç zamanından önce olamaz.")

    deduped: dict[datetime, GenerationSnapshot] = {}
    duplicates = 0
    nan_repaired = 0

    all_sources: set[str] = set()
    for snap in snapshots:
        all_sources.update(snap.generation_mwh_by_source.keys())

    for snap in snapshots:
        ts = normalize_hour_timestamp(snap.timestamp)
        if ts in deduped:
            duplicates += 1
            logger.warning("Tekrarlayan saatlik kayıt tespit edildi ve güncellendi: %s", ts.isoformat())

        cleaned_sources: dict[str, float] = {}
        for source in sorted(all_sources | set(snap.generation_mwh_by_source.keys())):
            raw_val = snap.generation_mwh_by_source.get(source)
            if _is_nan_or_none(raw_val):
                nan_repaired += 1
                logger.warning(
                    "NaN/eksik üretim değeri sıfırlandı: timestamp=%s, source=%s",
                    ts.isoformat(),
                    source,
                )
                cleaned_sources[source] = 0.0
            else:
                cleaned_sources[source] = float(raw_val)

        mcp_val = snap.mcp_try_mwh
        if mcp_val is not None and _is_nan_or_none(mcp_val):
            nan_repaired += 1
            logger.warning("NaN PTF (MCP) değeri temizlendi: timestamp=%s", ts.isoformat())
            mcp_val = None

        deduped[ts] = GenerationSnapshot(
            timestamp=ts,
            generation_mwh_by_source=cleaned_sources,
            mcp_try_mwh=float(mcp_val) if mcp_val is not None else None,
            is_imputed=snap.is_imputed,
            is_fallback=snap.is_fallback,
        )

    expected_hours_list: list[datetime] = []
    cursor = start_hour
    while cursor <= end_hour:
        expected_hours_list.append(cursor)
        cursor += timedelta(hours=1)

    missing_timestamps = [ts for ts in expected_hours_list if ts not in deduped]
    if missing_timestamps:
        logger.warning(
            "Veri doğrulama: %d eksik saat tespit edildi (%s ... %s).",
            len(missing_timestamps),
            missing_timestamps[0].isoformat(),
            missing_timestamps[-1].isoformat(),
        )

    imputed_hours = 0
    ordered: list[GenerationSnapshot] = []
    available_sorted = sorted(deduped.keys())

    for ts in expected_hours_list:
        if ts in deduped:
            ordered.append(deduped[ts])
        elif fill_missing and available_sorted:
            # En yakın önceki (yoksa sonraki) geçerli saati kullanarak deterministik doldurma
            prev_candidates = [t for t in available_sorted if t < ts]
            ref_ts = prev_candidates[-1] if prev_candidates else available_sorted[0]
            ref = deduped[ref_ts]
            ordered.append(
                GenerationSnapshot(
                    timestamp=ts,
                    generation_mwh_by_source=dict(ref.generation_mwh_by_source),
                    mcp_try_mwh=ref.mcp_try_mwh,
                    is_imputed=True,
                    is_fallback=ref.is_fallback,
                )
            )
            imputed_hours += 1
            logger.info(
                "Eksik saat dolduruldu (referans=%s): %s",
                ref_ts.isoformat(),
                ts.isoformat(),
            )

    # Eğer MCP bazı saatlerde None kaldıysa komşu değerden ileri/geri doldur
    if ordered:
        last_mcp: float | None = next((s.mcp_try_mwh for s in ordered if s.mcp_try_mwh is not None), None)
        filled_ordered: list[GenerationSnapshot] = []
        for snap in ordered:
            if snap.mcp_try_mwh is not None:
                last_mcp = snap.mcp_try_mwh
                filled_ordered.append(snap)
            elif last_mcp is not None and fill_missing:
                filled_ordered.append(
                    GenerationSnapshot(
                        timestamp=snap.timestamp,
                        generation_mwh_by_source=snap.generation_mwh_by_source,
                        mcp_try_mwh=last_mcp,
                        is_imputed=True,
                        is_fallback=snap.is_fallback,
                    )
                )
            else:
                filled_ordered.append(snap)
        ordered = filled_ordered

    report = DataQualityReport(
        expected_hours=len(expected_hours_list),
        received_hours=len(deduped),
        duplicate_hours_removed=duplicates,
        missing_timestamps=missing_timestamps,
        nan_cells_repaired=nan_repaired,
        imputed_hours=imputed_hours,
    )
    return ordered, report


class EpiasClient:
    """EPİAŞ Şeffaflık Platformu'ndan eptr2 ile veri çeken istemci."""

    def __init__(
        self,
        config: EpiasConfig,
        eptr_factory: Callable[..., Any] | None = None,
    ) -> None:
        self.config = config
        self._eptr_factory = eptr_factory
        self._client: Any = None
        self.last_quality_report: DataQualityReport | None = None

    def connect(self) -> Any:
        """eptr2 istemci oturumunu başlatır ve auth/bağlantı hatalarını sınıflandırır."""
        if not self.config.has_credentials():
            raise EpiasAuthenticationError(
                "EPİAŞ kimlik bilgileri eksik. EPIAS_USERNAME ve EPIAS_PASSWORD değerlerini .env içine tanımlayın."
            )

        if self._client is not None:
            return self._client

        try:
            if self._eptr_factory is not None:
                self._client = self._eptr_factory(
                    username=self.config.username,
                    password=self.config.password,
                    recycle_tgt=self.config.recycle_tgt,
                    use_dotenv=False,
                )
            else:
                from eptr2 import EPTR2

                self._client = EPTR2(
                    username=self.config.username,
                    password=self.config.password,
                    recycle_tgt=self.config.recycle_tgt,
                    use_dotenv=False,
                    connect_timeout=self.config.request_timeout_seconds,
                    read_timeout=self.config.request_timeout_seconds,
                )
            return self._client
        except EpiasClientError:
            raise
        except Exception as exc:
            msg = str(exc)
            lowered = msg.lower()
            if any(token in lowered for token in ("username", "password", "tgt", "login failed", "401", "403")):
                raise EpiasAuthenticationError(f"EPİAŞ kimlik doğrulama hatası: {msg}") from exc
            raise EpiasConnectionError(f"EPİAŞ API bağlantı hatası: {msg}") from exc

    def _call_eptr(self, key: str, start: datetime, end: datetime) -> pd.DataFrame:
        """eptr2 çağrısını güvenli şekilde yürütür ve ağ/API hatalarını yakalar."""
        client = self.connect()
        start_str = _format_epias_date(start)
        end_str = _format_epias_date(end)
        try:
            result = client.call(key, start_date=start_str, end_date=end_str)
        except Exception as exc:
            msg = str(exc)
            lowered = msg.lower()
            if any(token in lowered for token in ("401", "403", "tgt", "unauthorized", "login")):
                raise EpiasAuthenticationError(f"EPİAŞ oturum/yetki hatası ({key}): {msg}") from exc
            raise EpiasConnectionError(f"EPİAŞ API çağrı hatası ({key}): {msg}") from exc

        if isinstance(result, pd.DataFrame):
            return result
        if isinstance(result, Mapping) and "items" in result:
            return pd.DataFrame(result["items"])
        if isinstance(result, list):
            return pd.DataFrame(result)
        raise EpiasClientError(f"Beklenmeyen eptr2 yanıt tipi ({key}): {type(result).__name__}")

    def fetch_market_clearing_prices(
        self, start: datetime, end: datetime
    ) -> dict[datetime, float]:
        """İP5 ve İP1 için saatlik PTF (MCP - TRY/MWh) verilerini çeker."""
        df = self._call_eptr("mcp", start=start, end=end)
        if df.empty:
            logger.warning("EPİAŞ MCP (PTF) yanıtı boş döndü (%s - %s).", start, end)
            return {}

        prices: dict[datetime, float] = {}
        for record in df.to_dict(orient="records"):
            ts = _extract_timestamp_from_row(record)
            raw_price = (
                record.get("price")
                if "price" in record
                else record.get("ptf", record.get("mcp"))
            )
            if _is_nan_or_none(raw_price):
                logger.warning("NaN/eksik PTF değeri atlandı: timestamp=%s", ts.isoformat())
                continue
            prices[ts] = float(raw_price)
        return prices

    def fetch_hourly_generation(
        self,
        start: datetime,
        end: datetime,
        include_mcp: bool = True,
        fill_missing: bool = True,
    ) -> list[GenerationSnapshot]:
        """Belirtilen aralık için kaynak bazlı üretim ve opsiyonel PTF verilerini çeker."""
        gen_df = self._call_eptr("rt-gen", start=start, end=end)
        if gen_df.empty:
            logger.warning("EPİAŞ rt-gen yanıtı boş döndü (%s - %s).", start, end)
            self.last_quality_report = DataQualityReport(
                expected_hours=0,
                received_hours=0,
                duplicate_hours_removed=0,
                missing_timestamps=[],
                nan_cells_repaired=0,
                imputed_hours=0,
            )
            return []

        mcp_by_hour: dict[datetime, float] = {}
        if include_mcp:
            try:
                mcp_by_hour = self.fetch_market_clearing_prices(start=start, end=end)
            except EpiasClientError as exc:
                logger.warning("PTF (MCP) verisi alınamadı, sadece üretim verisi işlenecek: %s", exc)

        raw_snapshots: list[GenerationSnapshot] = []
        for record in gen_df.to_dict(orient="records"):
            ts = _extract_timestamp_from_row(record)
            sources: dict[str, float] = {}
            for col, val in record.items():
                if col in _NON_SOURCE_COLUMNS:
                    continue
                canonical = EPIAS_SOURCE_MAP.get(col, _camel_to_snake(col))
                if _is_nan_or_none(val):
                    sources[canonical] = float("nan")
                else:
                    sources[canonical] = float(val)

            raw_snapshots.append(
                GenerationSnapshot(
                    timestamp=ts,
                    generation_mwh_by_source=sources,
                    mcp_try_mwh=mcp_by_hour.get(ts),
                )
            )

        cleaned, report = clean_and_validate_snapshots(
            raw_snapshots,
            start=start,
            end=end,
            fill_missing=fill_missing,
        )
        self.last_quality_report = report
        return cleaned
