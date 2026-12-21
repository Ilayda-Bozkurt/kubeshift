"""İP1: Toplanan saatlik üretim ve fiyat verileri için SQLite veritabanı deposu."""

from contextlib import contextmanager
from datetime import datetime, timedelta
import json
from pathlib import Path
import sqlite3
from typing import Iterable, Iterator

from data_collector.epias_client import GenerationSnapshot, normalize_hour_timestamp

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS hourly_generation (
    timestamp_iso TEXT PRIMARY KEY,
    timestamp_epoch INTEGER NOT NULL,
    weekday INTEGER NOT NULL,
    hour_of_day INTEGER NOT NULL,
    sources_json TEXT NOT NULL,
    total_generation_mwh REAL NOT NULL,
    mcp_try_mwh REAL,
    is_imputed INTEGER NOT NULL DEFAULT 0,
    is_fallback INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_hourly_generation_epoch
    ON hourly_generation (timestamp_epoch);
CREATE INDEX IF NOT EXISTS idx_hourly_generation_weekday_hour
    ON hourly_generation (weekday, hour_of_day, timestamp_epoch);
"""

_UPSERT_SQL = """
INSERT INTO hourly_generation (
    timestamp_iso,
    timestamp_epoch,
    weekday,
    hour_of_day,
    sources_json,
    total_generation_mwh,
    mcp_try_mwh,
    is_imputed,
    is_fallback
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(timestamp_iso) DO UPDATE SET
    timestamp_epoch = excluded.timestamp_epoch,
    weekday = excluded.weekday,
    hour_of_day = excluded.hour_of_day,
    sources_json = excluded.sources_json,
    total_generation_mwh = excluded.total_generation_mwh,
    mcp_try_mwh = excluded.mcp_try_mwh,
    is_imputed = excluded.is_imputed,
    is_fallback = excluded.is_fallback;
"""


def _parse_sqlite_path(db_url: str) -> str:
    """sqlite:/// URL veya dosya yolunu sqlite3 bağlantı yoluna dönüştürür."""
    if db_url == "sqlite:///:memory:" or db_url == ":memory:":
        return ":memory:"
    if db_url.startswith("sqlite:///"):
        path_str = db_url[len("sqlite:///") :]
        return path_str
    if "://" in db_url:
        raise ValueError(
            f"Desteklenmeyen veritabanı URL şeması: {db_url}. "
            "Şu anda sqlite:/// URL'leri desteklenmektedir."
        )
    return db_url


def _row_to_snapshot(row: sqlite3.Row) -> GenerationSnapshot:
    return GenerationSnapshot(
        timestamp=datetime.fromisoformat(row["timestamp_iso"]),
        generation_mwh_by_source=json.loads(row["sources_json"]),
        mcp_try_mwh=row["mcp_try_mwh"],
        is_imputed=bool(row["is_imputed"]),
        is_fallback=bool(row["is_fallback"]),
    )


class CarbonDataStore:
    """Saatlik EPİAŞ verilerinin upsert mantığıyla saklandığı kalıcı SQLite deposu."""

    def __init__(self, db_url: str) -> None:
        self.db_url = db_url
        self._db_path = _parse_sqlite_path(db_url)
        self._memory_conn: sqlite3.Connection | None = None
        if self._db_path == ":memory:":
            self._memory_conn = sqlite3.connect(":memory:")
            self._memory_conn.row_factory = sqlite3.Row

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        if self._memory_conn is not None:
            yield self._memory_conn
            return

        db_file = Path(self._db_path)
        if db_file.parent and str(db_file.parent) != ".":
            db_file.parent.mkdir(parents=True, exist_ok=True)

        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def close(self) -> None:
        """Bellek içi SQLite kullanılıyorsa açık bağlantıyı kapatır."""
        if self._memory_conn is not None:
            self._memory_conn.close()
            self._memory_conn = None

    def initialize_schema(self) -> None:
        """Veritabanı tablolarını ve indekslerini idempotent biçimde oluşturur."""
        with self._connection() as conn:
            conn.executescript(_SCHEMA_SQL)
            conn.commit()

    def save_snapshots(self, snapshots: Iterable[GenerationSnapshot]) -> int:
        """Saatlik kayıtları aynı zaman damgasında güncelleyerek (upsert) kaydeder."""
        params: list[tuple[object, ...]] = []
        for snap in snapshots:
            ts = normalize_hour_timestamp(snap.timestamp)
            params.append(
                (
                    ts.isoformat(),
                    int(ts.timestamp()),
                    ts.weekday(),
                    ts.hour,
                    json.dumps(dict(snap.generation_mwh_by_source), sort_keys=True),
                    snap.total_generation_mwh,
                    snap.mcp_try_mwh,
                    int(snap.is_imputed),
                    int(snap.is_fallback),
                )
            )

        if not params:
            return 0

        with self._connection() as conn:
            conn.executemany(_UPSERT_SQL, params)
            conn.commit()
        return len(params)

    def load_snapshots(
        self, start: datetime, end: datetime
    ) -> list[GenerationSnapshot]:
        """Belirtilen tarih/saat aralığındaki kayıtları kronolojik sırayla döndürür."""
        start_epoch = int(normalize_hour_timestamp(start).timestamp())
        end_epoch = int(normalize_hour_timestamp(end).timestamp())

        sql = """
        SELECT timestamp_iso, sources_json, mcp_try_mwh, is_imputed, is_fallback
        FROM hourly_generation
        WHERE timestamp_epoch >= ? AND timestamp_epoch <= ?
        ORDER BY timestamp_epoch ASC
        """
        with self._connection() as conn:
            rows = conn.execute(sql, (start_epoch, end_epoch)).fetchall()
        return [_row_to_snapshot(row) for row in rows]

    def load_same_weekday_snapshots(
        self, target_timestamp: datetime, lookback_weeks: int = 4
    ) -> list[GenerationSnapshot]:
        """Risk 1 B Planı için önceki haftaların aynı gün ve saatindeki kayıtları döndürür."""
        target = normalize_hour_timestamp(target_timestamp)
        min_epoch = int((target - timedelta(weeks=lookback_weeks)).timestamp())
        max_epoch = int((target - timedelta(hours=1)).timestamp())

        sql = """
        SELECT timestamp_iso, sources_json, mcp_try_mwh, is_imputed, is_fallback
        FROM hourly_generation
        WHERE weekday = ? AND hour_of_day = ?
          AND timestamp_epoch >= ? AND timestamp_epoch <= ?
        ORDER BY timestamp_epoch ASC
        """
        with self._connection() as conn:
            rows = conn.execute(
                sql, (target.weekday(), target.hour, min_epoch, max_epoch)
            ).fetchall()
        return [_row_to_snapshot(row) for row in rows]

    def count_snapshots(self) -> int:
        """Veritabanındaki toplam saatlik kayıt sayısını döndürür."""
        with self._connection() as conn:
            row = conn.execute("SELECT COUNT(*) FROM hourly_generation").fetchone()
        return int(row[0]) if row is not None else 0
