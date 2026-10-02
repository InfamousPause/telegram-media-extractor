import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(PROJECT_ROOT / ".env.local")


@dataclass(frozen=True)
class Config:
    api_id: int
    api_hash: str
    session_path: str


def load_config() -> Config:
    api_id = os.getenv("TELEGRAM_API_ID")
    api_hash = os.getenv("TELEGRAM_API_HASH")
    session_path = os.getenv("TELEGRAM_SESSION", "data/telegram")

    if not api_id:
        raise ValueError("TELEGRAM_API_ID is not set")

    if not api_hash:
        raise ValueError("TELEGRAM_API_HASH is not set")

    try:
        api_id = int(api_id)
    except ValueError:
        raise ValueError("TELEGRAM_API_ID must be an integer")

    return Config(
        api_id=api_id,
        api_hash=api_hash,
        session_path=str(PROJECT_ROOT / session_path),
    )