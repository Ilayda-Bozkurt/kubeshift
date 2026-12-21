"""İP4: Kubernetes Pod/Job manifest anotasyonlarını (deadline vb.) ayrıştırma iskeleti."""

from dataclasses import dataclass
from datetime import datetime
from typing import Mapping

ANNOTATION_DELAY_TOLERANT = "kubeshift.io/delay-tolerant"
ANNOTATION_DEADLINE = "kubeshift.io/deadline"
ANNOTATION_ESTIMATED_DURATION_HOURS = "kubeshift.io/estimated-duration-hours"


@dataclass(frozen=True)
class WorkloadConstraints:
    """Kullanıcı manifestinden okunan zamanlama ve son teslim süresi kısıtları."""

    delay_tolerant: bool
    deadline: datetime | None
    estimated_duration_hours: float


def parse_pod_annotations(annotations: Mapping[str, str] | None) -> WorkloadConstraints:
    """Pod anotasyonlarından KubeShift zamanlama kısıtlarını ayrıştırır."""
    if not annotations:
        return WorkloadConstraints(
            delay_tolerant=False,
            deadline=None,
            estimated_duration_hours=1.0,
        )

    raw_delay = annotations.get(ANNOTATION_DELAY_TOLERANT, "false").strip().lower()
    delay_tolerant = raw_delay in {"true", "1", "yes"}

    raw_deadline = annotations.get(ANNOTATION_DEADLINE)
    deadline = datetime.fromisoformat(raw_deadline) if raw_deadline else None

    raw_duration = annotations.get(ANNOTATION_ESTIMATED_DURATION_HOURS, "1.0")
    estimated_duration_hours = float(raw_duration)

    return WorkloadConstraints(
        delay_tolerant=delay_tolerant,
        deadline=deadline,
        estimated_duration_hours=estimated_duration_hours,
    )
