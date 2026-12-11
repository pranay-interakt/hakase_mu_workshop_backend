"""Settings, from the environment (or a .env file next to the backend)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_env_file() -> None:
    """KEY=value lines from backend/.env, without overriding the environment."""
    path = ROOT / ".env"
    if not path.is_file():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass
class Settings:
    db_path: str = ""
    host: str = "127.0.0.1"
    port: int = 8040
    #: Where the pages are served from: allowed to call the API from the browser.
    origins: list[str] = field(default_factory=list)
    #: The pages' address, for the QR code when the projector does not say.
    public_url: str = ""

    @classmethod
    def from_env(cls) -> Settings:
        _load_env_file()
        origins = [o.strip().rstrip("/") for o in os.environ.get("WORKSHOP_ORIGINS", "").split(",") if o.strip()]
        db_path = os.environ.get("WORKSHOP_DB") or str(ROOT / "data" / "workshop.db")
        if not os.path.isabs(db_path):
            db_path = str((ROOT / db_path).resolve())
        return cls(
            db_path=db_path,
            host=os.environ.get("WORKSHOP_HOST", "127.0.0.1"),
            port=int(os.environ.get("WORKSHOP_PORT", "8040")),
            origins=origins,
            public_url=os.environ.get("WORKSHOP_PUBLIC_URL", "").rstrip("/"),
        )
