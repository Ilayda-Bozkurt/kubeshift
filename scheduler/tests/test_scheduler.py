"""İP4 scheduler modülü iskelet birim testleri."""

from datetime import datetime, timezone
import unittest

from carbon_model.forecaster import ProbabilisticCarbonForecaster
from scheduler.annotations import (
    ANNOTATION_DEADLINE,
    ANNOTATION_DELAY_TOLERANT,
    ANNOTATION_ESTIMATED_DURATION_HOURS,
    parse_pod_annotations,
)
from scheduler.kubeshift_scheduler import KubeShiftScheduler
from scheduler.policy import CarbonAwarePolicy


class TestSchedulerSkeleton(unittest.TestCase):
    """İP4 anotasyon ayrıştırma, politika ve zamanlayıcı sözleşmelerini doğrular."""

    def test_parse_pod_annotations_reads_deadline_and_delay_tolerance(self) -> None:
        annotations = {
            ANNOTATION_DELAY_TOLERANT: "true",
            ANNOTATION_DEADLINE: "2026-12-13T08:00:00+03:00",
            ANNOTATION_ESTIMATED_DURATION_HOURS: "3.5",
        }
        constraints = parse_pod_annotations(annotations)
        self.assertTrue(constraints.delay_tolerant)
        self.assertEqual(constraints.estimated_duration_hours, 3.5)
        self.assertIsNotNone(constraints.deadline)
        self.assertEqual(constraints.deadline.hour, 8)

    def test_parse_empty_annotations_defaults_to_non_delay_tolerant(self) -> None:
        constraints = parse_pod_annotations(None)
        self.assertFalse(constraints.delay_tolerant)
        self.assertIsNone(constraints.deadline)
        self.assertEqual(constraints.estimated_duration_hours, 1.0)

    def test_policy_and_scheduler_skeleton_contracts(self) -> None:
        policy = CarbonAwarePolicy(use_worst_case_risk=True)
        forecaster = ProbabilisticCarbonForecaster()
        scheduler = KubeShiftScheduler(
            scheduler_name="kubeshift-scheduler",
            policy=policy,
            forecaster=forecaster,
        )
        constraints = parse_pod_annotations(None)
        now = datetime(2026, 1, 1, tzinfo=timezone.utc)

        with self.assertRaises(NotImplementedError):
            policy.decide(now, constraints, [])
        with self.assertRaises(NotImplementedError):
            scheduler.run_once()


if __name__ == "__main__":
    unittest.main()
