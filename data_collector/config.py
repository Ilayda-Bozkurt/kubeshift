"""Ortam değişkenlerinden güvenli yapılandırma yükleme (İP1)."""

from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class EpiasConfig:
    """EPİAŞ API ve veritabanı bağlantı ayarları (gizli bilgiler ortamdan okunur)."""

    username: str | None
    password: str | None
    db_url: str
    fetch_interval_minutes: int
    request_timeout_seconds: int = 30
    recycle_tgt: bool = True

    def has_credentials(self) -> bool:
        """EPİAŞ kimlik bilgilerinin tanımlı olup olmadığını döndürür."""
        return bool(self.username and self.password)


def load_config(env_file: str | Path | None = ".env") -> EpiasConfig:
    """Yapılandırmayı .env ve ortam değişkenlerinden yükler; gizli bilgi barındırmaz."""
    if env_file is not None:
        env_path = Path(env_file)
        if env_path.exists():
            load_dotenv(dotenv_path=env_path, override=False)

    username = os.getenv("EPIAS_USERNAME") or os.getenv("EPTR_USERNAME")
    password = os.getenv("EPIAS_PASSWORD") or os.getenv("EPTR_PASSWORD")

    return EpiasConfig(
        username=username,
        password=password,
        db_url=os.getenv("KUBESHIFT_DB_URL", "sqlite:///./kubeshift.db"),
        fetch_interval_minutes=int(os.getenv("KUBESHIFT_FETCH_INTERVAL_MINUTES", "60")),
        request_timeout_seconds=int(os.getenv("KUBESHIFT_API_TIMEOUT_SECONDS", "30")),
        recycle_tgt=os.getenv("KUBESHIFT_RECYCLE_TGT", "true").strip().lower()
        in {"true", "1", "yes"},
    )
