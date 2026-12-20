import asyncio
import json
import os
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from telethon import errors
from telethon.tl.custom.message import Message
from telethon.tl.types import (
    Document,
    DocumentAttributeVideo,
    MessageMediaDocument,
    MessageMediaPhoto,
)

from .progress import DownloadProgress, format_size
from .utils import sanitize_filename


MEDIA_TYPES = ("all", "video", "photo", "document")
MANIFEST_NAME = ".telegram-downloader.json"
PART_SUFFIX = ".part"
# iter_download offsets must be a multiple of 4 KiB; requests of 512 KiB
# are the largest Telegram accepts.
OFFSET_ALIGN = 4096
REQUEST_SIZE = 512 * 1024
MAX_BACKOFF_SECONDS = 60

ProgressCallback = Callable[[int, int], None]


class IncompleteDownloadError(Exception):
    """The connection ended before the whole file arrived."""


@dataclass
class DownloadStats:
    requested: int = 0
    media_found: int = 0
    downloaded: int = 0
    already_present: int = 0
    skipped: int = 0
    filtered: int = 0
    failed: int = 0

    def add(self, other: "DownloadStats") -> None:
        for field in self.__dataclass_fields__:
            setattr(self, field, getattr(self, field) + getattr(other, field))


# --------------------------------------------------------------------------
# Media inspection
# --------------------------------------------------------------------------

def has_media(message: Message) -> bool:
    return isinstance(
        message.media,
        (MessageMediaDocument, MessageMediaPhoto),
    )


def _video_attribute(document: Document) -> DocumentAttributeVideo | None:
    for attribute in getattr(document, "attributes", None) or []:
        if isinstance(attribute, DocumentAttributeVideo):
            return attribute
    return None


def video_height(document: Document) -> int | None:
    """Return the video's quality in "p" (the shorter side), if it is a video."""
    attribute = _video_attribute(document)
    if attribute is None:
        return None
    sides = [side for side in (attribute.w, attribute.h) if side]
    return min(sides) if sides else None


def media_kind(message: Message) -> str | None:
    if isinstance(message.media, MessageMediaPhoto):
        return "photo"
    if isinstance(message.media, MessageMediaDocument):
        document = message.media.document
        if isinstance(document, Document) and _video_attribute(document):
            return "video"
        return "document"
    return None


def matches_type(message: Message, media_type: str) -> bool:
    return media_type == "all" or media_kind(message) == media_type


def parse_quality(value: str) -> str | int:
    """Validate a --quality value: 'best', 'worst' or a height such as 720 / 720p."""
    value = value.strip().lower()
    if value in ("best", "worst"):
        return value
    match = re.fullmatch(r"(\d{3,4})p?", value)
    if match:
        return int(match.group(1))
    raise ValueError(
        f"Invalid quality {value!r}: use 'best', 'worst' or a height like 720."
    )


def video_candidates(message: Message) -> list[Document]:
    """The original document plus any alternative qualities Telegram offers."""
    media = message.media
    if not isinstance(media, MessageMediaDocument):
        return []
    documents = [media.document, *(getattr(media, "alt_documents", None) or [])]
    return [d for d in documents if isinstance(d, Document)]


def select_document(message: Message, quality: str | int = "best") -> Document | None:
    """Pick which version of a document to download.

    Telegram can attach lower-quality transcodes of a video in
    ``alt_documents``. 'best' takes the highest resolution, 'worst' the
    lowest, and a number takes the highest resolution not above it (or the
    lowest available if all are higher).
    """
    candidates = video_candidates(message)
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0]

    def rank(document: Document) -> tuple[int, int]:
        return (video_height(document) or 0, document.size or 0)

    if quality == "best":
        return max(candidates, key=rank)
    if quality == "worst":
        return min(candidates, key=rank)

    fitting = [d for d in candidates if (video_height(d) or 0) <= quality]
    return max(fitting, key=rank) if fitting else min(candidates, key=rank)


def get_media_filename(message: Message) -> str:
    """Determine the expected filename before downloading."""
    if message.file and message.file.name:
        return message.file.name

    ext = message.file.ext if (message.file and message.file.ext) else ""
    if ext and not ext.startswith("."):
        ext = f".{ext}"

    date_str = ""
    if message.date:
        date_str = message.date.strftime("%Y-%m-%d_%H-%M-%S")

    if isinstance(message.media, MessageMediaPhoto):
        return f"photo_{date_str}{ext or '.jpg'}"

    if date_str:
        return f"document_{date_str}{ext}"

    return f"media_{message.id}{ext}"


def build_filename(message: Message, document: Document | None) -> str:
    name = sanitize_filename(
        get_media_filename(message), fallback=f"media_{message.id}"
    )
    main = message.media.document if isinstance(message.media, MessageMediaDocument) else None
    if document is not None and main is not None and document.id != main.id:
        height = video_height(document)
        if height:
            stem, dot, ext = name.rpartition(".")
            name = f"{stem}_{height}p.{ext}" if dot else f"{name}_{height}p"
    return name


# --------------------------------------------------------------------------
# Output folder bookkeeping
# --------------------------------------------------------------------------

class Manifest:
    """Remembers which messages were fully downloaded into a folder."""

    def __init__(self, folder: Path) -> None:
        self.path = folder / MANIFEST_NAME
        self.entries: dict[str, str] = {}
        if self.path.is_file():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    self.entries = {str(k): str(v) for k, v in data.items()}
            except (OSError, ValueError):
                self.entries = {}

    def existing_file(self, key: str) -> Path | None:
        name = self.entries.get(key)
        if name and (self.path.parent / name).is_file():
            return self.path.parent / name
        return None

    def record(self, key: str, path: Path) -> None:
        self.entries[key] = path.name
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(self.entries, indent=1, sort_keys=True), encoding="utf-8")
        os.replace(tmp, self.path)


def media_key(message: Message, document: Document | None) -> str:
    media_id = document.id if document is not None else getattr(
        getattr(message.media, "photo", None), "id", 0
    )
    return f"{message.chat_id}:{message.id}:{media_id}"


def resolve_target(folder: Path, name: str, expected_size: int | None) -> tuple[Path, bool]:
    """Find where to save ``name``.

    Returns (path, already_complete). A file of the same name and the
    expected size counts as already downloaded; any other file of that name
    is kept and the new one gets a " (n)" suffix.
    """
    candidate = folder / name
    stem, dot, ext = name.rpartition(".")
    if not dot:
        stem, ext = name, ""
    counter = 1
    while candidate.exists():
        if expected_size and candidate.is_file() and candidate.stat().st_size == expected_size:
            return candidate, True
        candidate = folder / (f"{stem} ({counter}).{ext}" if ext else f"{stem} ({counter})")
        counter += 1
    return candidate, False


# --------------------------------------------------------------------------
# Downloading
# --------------------------------------------------------------------------

async def _download_document(
    client,
    document: Document,
    target: Path,
    progress_callback: ProgressCallback | None,
) -> Path:
    """Download into ``target.part``, resuming from what is already there."""
    part = target.with_name(target.name + PART_SUFFIX)
    size = document.size

    offset = part.stat().st_size if part.exists() else 0
    if size and offset > size:
        offset = 0
    offset -= offset % OFFSET_ALIGN

    with open(part, "r+b" if part.exists() else "wb") as handle:
        handle.truncate(offset)
        handle.seek(offset)
        received = offset
        if progress_callback:
            progress_callback(received, size)
        async for chunk in client.iter_download(
            document,
            offset=offset,
            request_size=REQUEST_SIZE,
            file_size=size,
        ):
            handle.write(chunk)
            received += len(chunk)
            if progress_callback:
                progress_callback(received, size)

    if size and part.stat().st_size != size:
        raise IncompleteDownloadError(
            f"got {format_size(part.stat().st_size)} of {format_size(size)}"
        )

    os.replace(part, target)
    return target


async def _download_photo(
    message: Message,
    target: Path,
    progress_callback: ProgressCallback | None,
) -> Path:
    data = await message.download_media(file=bytes, progress_callback=progress_callback)
    if not data:
        raise IncompleteDownloadError("Telegram returned no data for this photo")
    part = target.with_name(target.name + PART_SUFFIX)
    part.write_bytes(data)
    os.replace(part, target)
    return target


async def download_media(
    message: Message,
    output_dir: str | Path,
    progress_callback: ProgressCallback | None = None,
    *,
    quality: str | int = "best",
) -> Path | None:
    """Download one message's media (no retries). Returns the saved path."""
    if not has_media(message):
        return None

    folder = Path(output_dir)
    folder.mkdir(parents=True, exist_ok=True)

    document = select_document(message, quality)
    name = build_filename(message, document)
    expected = document.size if document is not None else None
    target, done = resolve_target(folder, name, expected)
    if done:
        return target

    if document is not None:
        return await _download_document(message.client, document, target, progress_callback)
    return await _download_photo(message, target, progress_callback)


RETRYABLE_ERRORS = (
    ConnectionError,
    TimeoutError,
    asyncio.TimeoutError,
    IncompleteDownloadError,
    errors.ServerError,
    errors.TimedOutError,
)


class ConsoleReporter:
    """Reports progress in the terminal. Other front ends (the web app)
    supply an object with the same three methods."""

    def start_item(
        self,
        current_item: int,
        total_items: int,
        message_id: int,
        filename: str,
        total_bytes: int | None,
    ) -> DownloadProgress:
        """Return an object with update(), info(), complete() and fail()."""
        return DownloadProgress(
            current_item=current_item,
            total_items=total_items,
            message_id=message_id,
            filename=filename,
            total_bytes=total_bytes,
        )

    def already_downloaded(self, message_id: int, filename: str) -> None:
        print(f"\u2022 Message {message_id}: already downloaded ({filename})")

    def unavailable(self, message_id: int) -> None:
        print(f"\u2717 Message {message_id}: media is no longer available")


async def download_messages(
    messages: list[Message],
    output_dir: str | Path,
    *,
    media_type: str = "all",
    quality: str | int = "best",
    retries: int = 3,
    reporter=None,
) -> DownloadStats:
    reporter = reporter or ConsoleReporter()
    folder = Path(output_dir)
    folder.mkdir(parents=True, exist_ok=True)
    manifest = Manifest(folder)

    media_messages = [message for message in messages if has_media(message)]
    wanted = [message for message in media_messages if matches_type(message, media_type)]

    stats = DownloadStats(
        requested=len(messages),
        media_found=len(media_messages),
        skipped=len(messages) - len(media_messages),
        filtered=len(media_messages) - len(wanted),
    )

    for idx, message in enumerate(wanted, 1):
        document = select_document(message, quality)
        if isinstance(message.media, MessageMediaDocument) and document is None:
            stats.failed += 1
            reporter.unavailable(message.id)
            continue

        key = media_key(message, document)
        existing = manifest.existing_file(key)
        if existing is not None:
            stats.already_present += 1
            reporter.already_downloaded(message.id, existing.name)
            continue

        filename = build_filename(message, document)
        total_size = document.size if document is not None else (
            message.file.size if message.file else None
        )

        progress = reporter.start_item(idx, len(wanted), message.id, filename, total_size)

        attempt = 0
        while True:
            try:
                target, done = resolve_target(folder, filename, document.size if document else None)
                if done:
                    manifest.record(key, target)
                    stats.already_present += 1
                    progress.complete(target.name, target.stat().st_size, note="already on disk")
                    break

                if document is not None:
                    saved = await _download_document(
                        message.client, document, target, progress.update
                    )
                else:
                    saved = await _download_photo(message, target, progress.update)

                manifest.record(key, saved)
                stats.downloaded += 1
                progress.complete(saved.name, saved.stat().st_size)
                break

            except errors.FloodWaitError as exc:
                wait = int(getattr(exc, "seconds", 0) or 0) + 1
                progress.info(f"Telegram asked to wait {wait}s (flood limit), waiting…")
                await asyncio.sleep(wait)

            except errors.FileReferenceExpiredError:
                attempt += 1
                if attempt > retries:
                    stats.failed += 1
                    progress.fail("file reference expired and could not be refreshed")
                    break
                progress.info("file reference expired, refreshing the message…")
                fresh = await message.client.get_messages(message.peer_id, ids=message.id)
                if fresh is None or not has_media(fresh):
                    stats.failed += 1
                    progress.fail("message was deleted or its media removed")
                    break
                message = fresh
                document = select_document(message, quality)

            except RETRYABLE_ERRORS as exc:
                attempt += 1
                if attempt > retries:
                    stats.failed += 1
                    progress.fail(
                        f"{type(exc).__name__}: {exc} (gave up after {retries} retries; "
                        "run again to resume)"
                    )
                    break
                delay = min(2 ** attempt, MAX_BACKOFF_SECONDS)
                progress.info(
                    f"{type(exc).__name__}: {exc} — retry {attempt}/{retries} in {delay}s"
                )
                await asyncio.sleep(delay)

            except (KeyboardInterrupt, asyncio.CancelledError):
                raise

            except Exception as exc:
                stats.failed += 1
                progress.fail(f"{type(exc).__name__}: {exc}")
                break

    return stats
