import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_FILENAME = ".env.local"


class ConfigError(Exception):
    """Raised when credentials or settings are missing or invalid."""


@dataclass(frozen=True)
class Config:
    api_id: int
    api_hash: str
    session_path: str
    download_dir: str


def find_env_file() -> Path | None:
    """Look for .env.local in the current directory, then the project root."""
    for base in (Path.cwd(), PROJECT_ROOT):
        candidate = base / ENV_FILENAME
        if candidate.is_file():
            return candidate
    return None


def load_config() -> Config:
    env_file = find_env_file()
    if env_file is not None:
        load_dotenv(env_file)
        base_dir = env_file.parent
    else:
        base_dir = Path.cwd()

    api_id = os.getenv("TELEGRAM_API_ID", "").strip()
    api_hash = os.getenv("TELEGRAM_API_HASH", "").strip()
    session_path = os.getenv("TELEGRAM_SESSION", "").strip() or "data/telegram"
    download_dir = os.getenv("TELEGRAM_DOWNLOAD_DIR", "").strip() or "downloads"

    hint = (
        f"Copy .env.example to {ENV_FILENAME} (in the project folder or the "
        "folder you run the tool from) and fill in your credentials from "
        "https://my.telegram.org/apps."
    )

    if not api_id:
        raise ConfigError(f"TELEGRAM_API_ID is not set. {hint}")

    if not api_hash:
        raise ConfigError(f"TELEGRAM_API_HASH is not set. {hint}")

    try:
        api_id_int = int(api_id)
    except ValueError:
        raise ConfigError("TELEGRAM_API_ID must be an integer.") from None

    session = Path(session_path).expanduser()
    if not session.is_absolute():
        session = base_dir / session
    session.parent.mkdir(parents=True, exist_ok=True)

    downloads = Path(download_dir).expanduser()
    if not downloads.is_absolute():
        downloads = base_dir / downloads

    return Config(
        api_id=api_id_int,
        api_hash=api_hash,
        session_path=str(session),
        download_dir=str(downloads),
    )
