"""İP1 CLI: Belirli tarih aralığındaki EPİAŞ üretim/PTF verilerini çekip veritabanına kaydeder."""

import argparse
from datetime import datetime, timedelta
import logging
import sys

from data_collector.config import load_config
from data_collector.epias_client import (
    EpiasClient,
    EpiasClientError,
    TR_TIMEZONE,
    normalize_hour_timestamp,
)
from data_collector.fallback import fetch_with_fallback
from data_collector.storage import CarbonDataStore

logger = logging.getLogger("data_collector.fetch")


def _parse_cli_bound(raw: str, is_end: bool) -> datetime:
    """YYYY-MM-DD veya ISO tarih dizesini Türkiye saatine (UTC+3) çevirir."""
    dt = datetime.fromisoformat(raw)
    if len(raw.strip()) == 10:
        dt = dt.replace(hour=23 if is_end else 0, minute=0, second=0, microsecond=0)
    dt = normalize_hour_timestamp(dt)

    if is_end:
        current_tr_hour = normalize_hour_timestamp(datetime.now(TR_TIMEZONE))
        if dt > current_tr_hour:
            dt = current_tr_hour
    return dt


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m data_collector.fetch",
        description="EPİAŞ Şeffaflık Platformu'ndan saatlik üretim ve PTF verilerini çekip kaydeder.",
    )
    parser.add_argument(
        "--start",
        type=str,
        default=None,
        help="Başlangıç tarihi (YYYY-MM-DD veya ISO-8601). Varsayılan: 2 gün önce.",
    )
    parser.add_argument(
        "--end",
        type=str,
        default=None,
        help="Bitiş tarihi (YYYY-MM-DD veya ISO-8601). Varsayılan: bugün.",
    )
    parser.add_argument(
        "--env-file",
        type=str,
        default=".env",
        help="Ortam değişkenleri dosyası yolu (varsayılan: .env).",
    )
    parser.add_argument(
        "--db-url",
        type=str,
        default=None,
        help="Veritabanı URL'si (belirtilmezse KUBESHIFT_DB_URL kullanılır).",
    )
    parser.add_argument(
        "--no-mcp",
        action="store_true",
        help="Piyasa Takas Fiyatı (PTF/MCP) çekimini atlar.",
    )
    parser.add_argument(
        "--fallback-on-error",
        action="store_true",
        help="EPİAŞ API hatası durumunda Risk 1 B Planı (geçmiş hafta ortalaması) kullanır.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    args = build_parser().parse_args(argv)

    now_tr = normalize_hour_timestamp(datetime.now(TR_TIMEZONE))
    start_dt = (
        _parse_cli_bound(args.start, is_end=False)
        if args.start
        else (now_tr - timedelta(days=2)).replace(hour=0)
    )
    end_dt = _parse_cli_bound(args.end, is_end=True) if args.end else now_tr

    if end_dt < start_dt:
        logger.error("Geçersiz tarih aralığı: bitiş (%s) başlangıçtan (%s) önce.", end_dt, start_dt)
        return 1

    config = load_config(env_file=args.env_file)
    db_url = args.db_url or config.db_url

    store = CarbonDataStore(db_url)
    store.initialize_schema()

    client = EpiasClient(config)
    include_mcp = not args.no_mcp

    try:
        if args.fallback_on_error:
            result = fetch_with_fallback(
                client=client,
                store=store,
                start=start_dt,
                end=end_dt,
                include_mcp=include_mcp,
            )
            snapshots = result.snapshots
            used_fallback = result.used_fallback
        else:
            snapshots = client.fetch_hourly_generation(
                start=start_dt,
                end=end_dt,
                include_mcp=include_mcp,
            )
            used_fallback = False
    except EpiasClientError as exc:
        logger.error("Veri çekme başarısız: %s", exc)
        return 1

    saved = store.save_snapshots(snapshots)
    total_rows = store.count_snapshots()
    report = client.last_quality_report

    print(
        f"KubeShift İP1 Özeti | Aralık: {start_dt.isoformat()} -> {end_dt.isoformat()} | "
        f"Kaydedilen: {saved} saat | Toplam DB Kaydı: {total_rows} | "
        f"Yedek Mod (B Planı): {used_fallback}"
    )
    if report is not None:
        print(
            f"Veri Kalitesi | Beklenen: {report.expected_hours}, Gelen: {report.received_hours}, "
            f"Tekrar Temizlenen: {report.duplicate_hours_removed}, "
            f"NaN Onarılan: {report.nan_cells_repaired}, "
            f"Doldurulan Eksik Saat: {report.imputed_hours}"
        )
    if snapshots:
        first, last = snapshots[0], snapshots[-1]
        print(
            f"İlk Saat: {first.timestamp.isoformat()} (Toplam={first.total_generation_mwh:.1f} MWh, PTF={first.mcp_try_mwh})"
        )
        print(
            f"Son Saat: {last.timestamp.isoformat()} (Toplam={last.total_generation_mwh:.1f} MWh, PTF={last.mcp_try_mwh})"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
