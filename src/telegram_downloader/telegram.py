from telethon import TelegramClient
from telethon.tl.types import Channel, PeerChannel

from .config import Config


def create_client(config: Config) -> TelegramClient:
    return TelegramClient(
        config.session_path,
        config.api_id,
        config.api_hash,
    )


async def authenticate(client: TelegramClient) -> None:
    await client.start()

    if await client.is_user_authorized():
        print("Telegram session authorized.")


async def resolve_channel(
    client: TelegramClient,
    channel: str,
    is_private_id: bool,
) -> Channel:
    if is_private_id:
        entity = await client.get_entity(
            PeerChannel(int(channel))
        )
    else:
        entity = await client.get_entity(channel)

    if not isinstance(entity, Channel):
        raise ValueError(
            f"'{channel}' does not resolve to a Telegram channel."
        )

    return entity


async def get_messages_in_range(
    client: TelegramClient,
    channel: Channel,
    start_id: int,
    end_id: int,
) -> list:
    message_ids = range(start_id, end_id + 1)

    messages = await client.get_messages(
        channel,
        ids=list(message_ids),
    )

    return [
        message
        for message in messages
        if message is not None
    ]