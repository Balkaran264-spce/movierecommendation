"""Application configuration.

Everything works with zero configuration. Optional overrides can be placed in a `.env`
file (see `.env.example`) or in real environment variables.
"""
from __future__ import annotations

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def load_dotenv(path: Path | None = None) -> None:
    """Tiny .env reader (KEY=VALUE per line) so we don't need an extra dependency."""
    path = path or BASE_DIR / ".env"
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _persistent_secret_key(instance_dir: Path) -> str:
    """Use SECRET_KEY if given; otherwise create one once and reuse it across restarts."""
    env_key = os.environ.get("SECRET_KEY")
    if env_key:
        return env_key
    instance_dir.mkdir(parents=True, exist_ok=True)
    key_file = instance_dir / "secret_key"
    if key_file.is_file():
        return key_file.read_text(encoding="utf-8").strip()
    key = secrets.token_hex(32)
    key_file.write_text(key, encoding="utf-8")
    return key


load_dotenv()


class Config:
    INSTANCE_DIR = BASE_DIR / "instance"
    DATA_DIR = BASE_DIR / "data"
    ARTIFACT_DIR = BASE_DIR / "data" / "processed"
    SECRET_KEY = _persistent_secret_key(INSTANCE_DIR)
    SQLALCHEMY_DATABASE_URI = f"sqlite:///{(INSTANCE_DIR / 'cinematch.db').as_posix()}"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_HTTPONLY = True
    CSRF_ENABLED = True
    TMDB_API_KEY = os.environ.get("TMDB_API_KEY", "")
    # Ranking defaults shared by the web app and the evaluation script.
    MIN_VOTES_PERSONALIZED = 5
    QUALITY_WEIGHT = 0.1
