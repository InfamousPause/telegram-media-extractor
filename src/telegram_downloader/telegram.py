from telethon import TelegramClient, errors
from telethon.tl.types import Channel, PeerChannel

from .config import Config


# Telethon sleeps through FloodWait errors shorter than this many seconds
# instead of raising them.
FLOOD_SLEEP_THRESHOLD = 300


def create_client(config: Config) -> TelegramClient:
    return TelegramClient(
        config.session_path,
        config.api_id,
        config.api_hash,
        flood_sleep_threshold=FLOOD_SLEEP_THRESHOLD,
        connection_retries=10,
        retry_delay=2,
        auto_reconnect=True,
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
    try:
        if is_private_id:
            peer = PeerChannel(int(channel))
            try:
                entity = await client.get_entity(peer)
            except ValueError:
                # A fresh session does not know the channel's access hash yet.
                # Loading the dialog list caches every chat the account is in.
                await client.get_dialogs()
                entity = await client.get_entity(peer)
        else:
            entity = await client.get_entity(channel)
    except ValueError:
        raise ValueError(
            f"Could not find channel '{channel}'. Make sure this account is a "
            "member of it and the link is correct."
        ) from None
    except (errors.UsernameNotOccupiedError, errors.UsernameInvalidError):
        raise ValueError(f"No Telegram channel named '{channel}'.") from None
    except (errors.ChannelPrivateError, errors.ChannelInvalidError):
        raise ValueError(
            f"Channel '{channel}' is private or you were removed from it."
        ) from None

    if not isinstance(entity, Channel):
        raise ValueError(
            f"'{channel}' does not resolve to a Telegram channel or group."
        )

    return entity


async def get_messages_in_range(
    client: TelegramClient,
    channel: Channel,
    start_id: int,
    end_id: int,
) -> list:
    """Fetch messages start_id..end_id in that order (backwards if start > end)."""
    step = -1 if start_id > end_id else 1
    # Telethon fetches the IDs in batches of 100 and keeps their order;
    # deleted IDs come back as None.
    messages = await client.get_messages(
        channel,
        ids=list(range(start_id, end_id + step, step)),
    )

    return [message for message in messages if message is not None]
