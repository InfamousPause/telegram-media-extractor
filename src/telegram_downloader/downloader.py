from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from telethon.tl.custom.message import Message
from telethon.tl.types import MessageMediaDocument, MessageMediaPhoto

from .progress import DownloadProgress


@dataclass
class DownloadStats:
    requested: int = 0
    media_found: int = 0
    downloaded: int = 0
    skipped: int = 0
    failed: int = 0


def has_media(message: Message) -> bool:
    return isinstance(
        message.media,
        (MessageMediaDocument, MessageMediaPhoto),
    )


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


async def download_media(
    message: Message,
    output_dir: str | Path,
    progress_callback: Callable[[int, int], None] | None = None,
) -> Path | None:
    if not has_media(message):
        return None

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    downloaded_path = await message.download_media(
        file=str(output_path),
        progress_callback=progress_callback,
    )

    if downloaded_path is None:
        return None

    return Path(downloaded_path)


async def download_messages(
    messages: list[Message],
    output_dir: str | Path,
) -> DownloadStats:
    media_messages = [
        message for message in messages if has_media(message)
    ]

    stats = DownloadStats(
        requested=len(messages),
        media_found=len(media_messages),
        skipped=len(messages) - len(media_messages),
    )

    for idx, message in enumerate(media_messages, 1):
        filename = get_media_filename(message)
        total_size = message.file.size if message.file else None

        progress = DownloadProgress(
            current_item=idx,
            total_items=len(media_messages),
            message_id=message.id,
            filename=filename,
            total_bytes=total_size,
        )

        try:
            downloaded = await download_media(
                message,
                output_dir,
                progress_callback=progress.update,
            )

            if downloaded is None:
                stats.failed += 1
                progress.fail("download returned no file")
                continue

            stats.downloaded += 1
            file_size = downloaded.stat().st_size if downloaded.exists() else total_size
            progress.complete(downloaded.name, file_size)

        except Exception as exc:
            stats.failed += 1
            progress.fail(f"{type(exc).__name__}: {exc}")

    return stats