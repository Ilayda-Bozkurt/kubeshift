"""İP1 veri toplama, doğrulama, depolama, fallback ve CLI birim testleri."""

from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import pandas as pd

from carbon_model.intensity import HourlyCarbonRecord
from data_collector.config import EpiasConfig, load_config
from data_collector.epias_client import (
    EpiasAuthenticationError,
    EpiasClient,
    EpiasClientError,
    EpiasConnectionError,
    GenerationSnapshot,
    clean_and_validate_snapshots,
)
from data_collector.fallback import (
    build_heuristic_forecaster_history,
    fetch_with_fallback,
)
from data_collector.fetch import main as fetch_cli_main
from data_collector.storage import CarbonDataStore

TR_TIMEZONE = timezone(timedelta(hours=3))


class TestDataCollector(unittest.TestCase):
    """EPİAŞ istemcisi, doğrulama, SQLite upsert, Risk 1 B Planı ve CLI akışını doğrular."""

    def test_load_config_reads_env_without_hardcoded_secrets(self) -> None:
        env_overrides = {
            "EPIAS_USERNAME": "test-user",
            "EPIAS_PASSWORD": "test-password",
            "KUBESHIFT_DB_URL": "sqlite:///./test.db",
            "KUBESHIFT_FETCH_INTERVAL_MINUTES": "30",
        }
        with patch.dict(os.environ, env_overrides, clear=False):
            cfg = load_config(env_file=None)

        self.assertTrue(cfg.has_credentials())
        self.assertEqual(cfg.username, "test-user")
        self.assertEqual(cfg.db_url, "sqlite:///./test.db")
        self.assertEqual(cfg.fetch_interval_minutes, 30)

    def test_load_config_supports_eptr_env_fallback(self) -> None:
        env_overrides = {
            "EPTR_USERNAME": "eptr-user",
            "EPTR_PASSWORD": "eptr-password",
        }
        with patch.dict(os.environ, env_overrides, clear=True):
            cfg = load_config(env_file=None)

        self.assertTrue(cfg.has_credentials())
        self.assertEqual(cfg.username, "eptr-user")
        self.assertEqual(cfg.password, "eptr-password")

    def test_config_reports_missing_credentials(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            cfg = load_config(env_file=None)

        self.assertFalse(cfg.has_credentials())

    def test_client_mock_maps_sources_and_repairs_missing_hour_and_nan(self) -> None:
        mock_eptr = Mock()
        mock_eptr.call.side_effect = [
            pd.DataFrame(
                [
                    {
                        "date": "2026-01-01T00:00:00+03:00",
                        "sun": 100.0,
                        "wind": float("nan"),
                        "dammedHydro": 2500.0,
                        "river": 600.0,
                        "naturalGas": 4000.0,
                        "importCoal": 3000.0,
                        "lignite": 2200.0,
                        "blackCoal": 400.0,
                        "geothermal": 900.0,
                        "biomass": 350.0,
                    },
                    {
                        "date": "2026-01-01T02:00:00+03:00",
                        "sun": 300.0,
                        "wind": 200.0,
                        "dammedHydro": 2400.0,
                        "river": 650.0,
                        "naturalGas": 3800.0,
                        "importCoal": 2900.0,
                        "lignite": 2100.0,
                        "blackCoal": 410.0,
                        "geothermal": 910.0,
                        "biomass": 360.0,
                    },
                ]
            ),
            pd.DataFrame(
                [
                    {"date": "2026-01-01T00:00:00+03:00", "price": 2500.0},
                    {"date": "2026-01-01T02:00:00+03:00", "price": 2700.0},
                ]
            ),
        ]
        cfg = EpiasConfig(
            username="u",
            password="p",
            db_url="sqlite:///:memory:",
            fetch_interval_minutes=60,
        )
        client = EpiasClient(cfg, eptr_factory=lambda **_: mock_eptr)

        snapshots = client.fetch_hourly_generation(
            datetime(2026, 1, 1, 0, tzinfo=TR_TIMEZONE),
            datetime(2026, 1, 1, 2, tzinfo=TR_TIMEZONE),
        )

        self.assertEqual([snap.timestamp.hour for snap in snapshots], [0, 1, 2])
        self.assertTrue(snapshots[1].is_imputed)
        self.assertEqual(snapshots[1].mcp_try_mwh, 2500.0)
        self.assertEqual(snapshots[0].generation_mwh_by_source["solar"], 100.0)
        self.assertEqual(snapshots[0].generation_mwh_by_source["wind"], 0.0)
        self.assertEqual(snapshots[0].generation_mwh_by_source["dammed_hydro"], 2500.0)
        self.assertEqual(snapshots[0].generation_mwh_by_source["run_of_river_hydro"], 600.0)
        self.assertEqual(snapshots[0].generation_mwh_by_source["hard_coal"], 400.0)
        self.assertEqual(mock_eptr.call.call_args_list[0].args[0], "rt-gen")
        self.assertEqual(mock_eptr.call.call_args_list[1].args[0], "mcp")
        self.assertEqual(client.last_quality_report.imputed_hours, 1)
        self.assertGreater(client.last_quality_report.nan_cells_repaired, 0)

    def test_client_classifies_auth_and_connection_errors(self) -> None:
        cfg_no_creds = EpiasConfig(
            username=None,
            password=None,
            db_url="sqlite:///:memory:",
            fetch_interval_minutes=60,
        )
        with self.assertRaises(EpiasAuthenticationError):
            EpiasClient(cfg_no_creds).connect()

        cfg = EpiasConfig(
            username="u",
            password="p",
            db_url="sqlite:///:memory:",
            fetch_interval_minutes=60,
        )
        failing_eptr = Mock()
        failing_eptr.call.side_effect = TimeoutError("Connection timed out")
        client = EpiasClient(cfg, eptr_factory=lambda **_: failing_eptr)
        with self.assertRaises(EpiasConnectionError):
            client.fetch_hourly_generation(
                datetime(2026, 1, 1, 0, tzinfo=TR_TIMEZONE),
                datetime(2026, 1, 1, 2, tzinfo=TR_TIMEZONE),
            )

    def test_clean_and_validate_snapshots_deduplicates_and_fills_missing(self) -> None:
        start = datetime(2026, 1, 1, 0, tzinfo=TR_TIMEZONE)
        snapshots = [
            GenerationSnapshot(
                timestamp=start,
                generation_mwh_by_source={"wind": 100.0},
                mcp_try_mwh=2000.0,
            ),
            GenerationSnapshot(
                timestamp=start,
                generation_mwh_by_source={"wind": 110.0},
                mcp_try_mwh=2100.0,
            ),
            GenerationSnapshot(
                timestamp=start + timedelta(hours=2),
                generation_mwh_by_source={"wind": 300.0},
                mcp_try_mwh=2300.0,
            ),
        ]

        cleaned, report = clean_and_validate_snapshots(
            snapshots,
            start=start,
            end=start + timedelta(hours=2),
        )

        self.assertEqual([snap.timestamp.hour for snap in cleaned], [0, 1, 2])
        self.assertEqual(cleaned[0].generation_mwh_by_source["wind"], 110.0)
        self.assertTrue(cleaned[1].is_imputed)
        self.assertEqual(report.duplicate_hours_removed, 1)
        self.assertEqual(report.missing_timestamps, [start + timedelta(hours=1)])

    def test_store_upserts_and_queries_date_range(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            db_url = f"sqlite:///{Path(tmp_dir) / 'collector.db'}"
            store = CarbonDataStore(db_url)
            try:
                store.initialize_schema()
                ts = datetime(2026, 1, 1, 12, tzinfo=TR_TIMEZONE)

                store.save_snapshots(
                    [
                        GenerationSnapshot(
                            timestamp=ts,
                            generation_mwh_by_source={"wind": 100.0},
                            mcp_try_mwh=2000.0,
                        )
                    ]
                )
                store.save_snapshots(
                    [
                        GenerationSnapshot(
                            timestamp=ts,
                            generation_mwh_by_source={"wind": 150.0},
                            mcp_try_mwh=2100.0,
                        )
                    ]
                )

                loaded = store.load_snapshots(ts, ts)
                self.assertEqual(store.count_snapshots(), 1)
                self.assertEqual(loaded[0].generation_mwh_by_source["wind"], 150.0)
                self.assertEqual(loaded[0].mcp_try_mwh, 2100.0)
            finally:
                store.close()

    def test_fallback_uses_same_weekday_history_and_builds_forecaster_inputs(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            db_url = f"sqlite:///{Path(tmp_dir) / 'fallback.db'}"
            store = CarbonDataStore(db_url)
            try:
                store.initialize_schema()
                target = datetime(2026, 1, 8, 12, tzinfo=TR_TIMEZONE)
                for weeks in (1, 2):
                    store.save_snapshots(
                        [
                            GenerationSnapshot(
                                timestamp=target - timedelta(weeks=weeks),
                                generation_mwh_by_source={
                                    "wind": float(weeks * 100),
                                    "natural_gas": 200.0,
                                },
                                mcp_try_mwh=float(weeks * 1000),
                            )
                        ]
                    )

                client = Mock(spec=EpiasClient)
                client.fetch_hourly_generation.side_effect = EpiasClientError(
                    "API unavailable"
                )
                result = fetch_with_fallback(
                    client=client,
                    store=store,
                    start=target,
                    end=target,
                )

                self.assertTrue(result.used_fallback)
                self.assertEqual(len(result.snapshots), 1)
                self.assertEqual(
                    result.snapshots[0].generation_mwh_by_source["wind"], 150.0
                )
                self.assertEqual(result.snapshots[0].mcp_try_mwh, 1500.0)
                self.assertTrue(result.snapshots[0].is_fallback)

                history = build_heuristic_forecaster_history(
                    store=store,
                    reference_time=target,
                    intensity_fn=lambda s: 250.0,
                    lookback_weeks=4,
                )
                self.assertEqual(len(history), 2)
                self.assertIsInstance(history[0], HourlyCarbonRecord)
                self.assertAlmostEqual(history[0].renewable_share, 200.0 / 400.0)
                self.assertAlmostEqual(history[1].renewable_share, 100.0 / 300.0)
            finally:
                store.close()

    def test_fetch_cli_persists_snapshots_with_mocked_client(self) -> None:
        with TemporaryDirectory() as tmp_dir:
            db_path = Path(tmp_dir) / "cli_test.db"
            db_url = f"sqlite:///{db_path}"
            sample = [
                GenerationSnapshot(
                    timestamp=datetime(2026, 12, 9, 0, tzinfo=TR_TIMEZONE),
                    generation_mwh_by_source={"solar": 0.0, "wind": 4200.0},
                    mcp_try_mwh=2350.0,
                ),
                GenerationSnapshot(
                    timestamp=datetime(2026, 12, 9, 1, tzinfo=TR_TIMEZONE),
                    generation_mwh_by_source={"solar": 0.0, "wind": 4100.0},
                    mcp_try_mwh=2250.0,
                ),
            ]

            with patch("data_collector.fetch.EpiasClient") as mock_client_cls:
                instance = mock_client_cls.return_value
                instance.fetch_hourly_generation.return_value = sample
                instance.last_quality_report = None

                exit_code = fetch_cli_main(
                    [
                        "--start",
                        "2026-12-09",
                        "--end",
                        "2026-12-09",
                        "--db-url",
                        db_url,
                        "--env-file",
                        str(Path(tmp_dir) / "missing.env"),
                    ]
                )

            self.assertEqual(exit_code, 0)
            store = CarbonDataStore(db_url)
            try:
                self.assertEqual(store.count_snapshots(), 2)
            finally:
                store.close()


if __name__ == "__main__":
    unittest.main()
