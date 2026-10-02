import re

from .utils import TelegramInput


PRIVATE_LINK_PATTERN = re.compile(
    r"^https?://t\.me/c/"
    r"(?P<channel_id>\d+)"
    r"/(?P<message_start>\d+)"
    r"(?:-(?P<message_end>\d+))?"
    r"/?$"
)

PUBLIC_LINK_PATTERN = re.compile(
    r"^https?://t\.me/"
    r"(?P<username>[A-Za-z0-9_]+)"
    r"/(?P<message_start>\d+)"
    r"(?:-(?P<message_end>\d+))?"
    r"/?$"
)


def parse_telegram_input(value: str) -> TelegramInput:
    value = value.strip()

    match = PRIVATE_LINK_PATTERN.match(value)

    if match:
        channel = match.group("channel_id")
        is_private_id = True
    else:
        match = PUBLIC_LINK_PATTERN.match(value)

        if not match:
            raise ValueError(
                "Invalid Telegram message link. "
                "Expected a Telegram message link such as "
                "'https://t.me/c/123456789/100'."
            )

        channel = match.group("username")
        is_private_id = False

    start_id = int(match.group("message_start"))
    end_id = match.group("message_end")

    if end_id is None:
        end_id = start_id
    else:
        end_id = int(end_id)

    if start_id > end_id:
        raise ValueError(
            "Start message ID cannot be greater than end message ID."
        )

    return TelegramInput(
        channel=channel,
        start_id=start_id,
        end_id=end_id,
        is_private_id=is_private_id,
    )