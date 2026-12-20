import re
from dataclasses import dataclass


@dataclass(frozen=True)
class TelegramInput:
    channel: str
    start_id: int
    end_id: int
    is_private_id: bool

    @property
    def is_reversed(self) -> bool:
        return self.start_id > self.end_id

    @property
    def message_ids(self) -> list[int]:
        """IDs in download order: 511-658 goes up, 658-511 goes down."""
        step = -1 if self.is_reversed else 1
        return list(range(self.start_id, self.end_id + step, step))


# Characters Windows refuses in file names, plus ASCII control characters.
_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
MAX_NAME_LENGTH = 200


def sanitize_filename(name: str, fallback: str = "file") -> str:
    """Return a file name that is safe on Windows, macOS and Linux.

    Strips directory parts and illegal characters, avoids reserved device
    names and trailing dots/spaces, and limits the length while keeping
    the extension.
    """
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    name = _INVALID_CHARS.sub("_", name).strip().rstrip(". ")

    if not name or name in {".", ".."}:
        name = fallback

    stem, dot, ext = name.rpartition(".")
    if not dot:
        stem, ext = name, ""
    if stem.upper() in _RESERVED_NAMES or name.upper() in _RESERVED_NAMES:
        name = f"_{name}"

    if len(name) > MAX_NAME_LENGTH:
        suffix = f".{ext}" if dot and len(ext) <= 16 else ""
        name = name[: MAX_NAME_LENGTH - len(suffix)].rstrip(". ") + suffix

    return name
