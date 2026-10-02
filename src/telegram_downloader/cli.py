import asyncio

from .config import load_config
from .downloader import download_messages, has_media
from .input_parser import parse_telegram_input
from .telegram import (
    authenticate,
    create_client,
    get_messages_in_range,
    resolve_channel,
)


async def main() -> None:
    config = load_config()
    client = create_client(config)

    try:
        await authenticate(client)

        user_input = input(
            "\nEnter Telegram message link or range:\n> "
        ).strip()

        parsed = parse_telegram_input(user_input)

        print(f"\nChannel: {parsed.channel}")
        print(f"Message range: {parsed.start_id}-{parsed.end_id}")

        channel = await resolve_channel(
            client,
            parsed.channel,
            parsed.is_private_id,
        )

        print(f"Resolved channel: {channel.title}")
        print(f"Channel ID: {channel.id}")

        messages = await get_messages_in_range(
            client,
            channel,
            parsed.start_id,
            parsed.end_id,
        )

        print(f"Messages found: {len(messages)}")

        media_count = sum(
            1
            for message in messages
            if has_media(message)
        )

        print(f"Messages containing media: {media_count}\n")

        output_dir = "downloads"

        stats = await download_messages(
            messages,
            output_dir,
        )

        print("\nDownload summary:")
        print(f"Requested: {stats.requested}")
        print(f"Media found: {stats.media_found}")
        print(f"Downloaded: {stats.downloaded}")
        print(f"Skipped: {stats.skipped}")
        print(f"Failed: {stats.failed}")

    finally:
        await client.disconnect()


def run() -> None:
    asyncio.run(main())