"""İP4: Kubernetes Custom Scheduler / Controller ana döngü iskeleti."""

from carbon_model.forecaster import BaseCarbonForecaster
from scheduler.policy import CarbonAwarePolicy


class KubeShiftScheduler:
    """Bekleyen Pod'ları izleyen ve uygun düğüme bağlayan (bind) özel zamanlayıcı iskeleti."""

    def __init__(
        self,
        scheduler_name: str,
        policy: CarbonAwarePolicy,
        forecaster: BaseCarbonForecaster,
    ) -> None:
        self.scheduler_name = scheduler_name
        self.policy = policy
        self.forecaster = forecaster

    def filter_feasible_nodes(self, pod_name: str, namespace: str) -> list[str]:
        """CPU/bellek ve küme kısıtlarına göre uygun Kubernetes düğümlerini filtreler."""
        raise NotImplementedError("İP4: Düğüm filtreleme henüz uygulanmadı.")

    def bind_pod(self, pod_name: str, namespace: str, node_name: str) -> None:
        """Seçilen Pod'u Kubernetes API üzerinden hedef düğüme bağlar."""
        raise NotImplementedError("İP4: Pod bağlama (binding) henüz uygulanmadı.")

    def run_once(self) -> int:
        """Tek bir zamanlama döngüsü çalıştırır ve işlenen Pod sayısını döndürür."""
        raise NotImplementedError("İP4: Zamanlayıcı döngüsü henüz uygulanmadı.")
