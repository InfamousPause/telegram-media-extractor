import re
from urllib.parse import urlsplit

from .utils import TelegramInput


HOSTS = {"t.me", "www.t.me", "telegram.me", "www.telegram.me", "telegram.dog"}

MESSAGE_PART = re.compile(r"^(?P<start>\d+)(?:-(?P<end>\d+))?$")
USERNAME = re.compile(r"^[A-Za-z0-9_]{4,32}$")

EXAMPLE = "'https://t.me/c/123456789/100' or 'https://t.me/channelname/100-200'"


def _invalid(value: str, reason: str) -> ValueError:
    return ValueError(
        f"Invalid Telegram message link {value!r}: {reason}. "
        f"Expected a link such as {EXAMPLE}."
    )


def parse_telegram_input(value: str) -> TelegramInput:
    """Parse one Telegram message link (optionally with a -END range).

    A backward range (e.g. 658-511) is kept as given and downloads from
    the higher ID down to the lower one.

    Accepted forms (scheme optional, query string such as ?single ignored):
      t.me/<username>/<msg>[-<end>]
      t.me/<username>/<topic>/<msg>[-<end>]       (forum topic)
      t.me/s/<username>/<msg>[-<end>]             (web preview)
      t.me/c/<channel_id>/<msg>[-<end>]
      t.me/c/<channel_id>/<topic>/<msg>[-<end>]   (forum topic)
    """
    original = value
    value = value.strip()
    if not value:
        raise _invalid(original, "the link is empty")

    if "://" not in value:
        value = "https://" + value

    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or parts.netloc.lower() not in HOSTS:
        raise _invalid(original, "not a t.me link")

    segments = [s for s in parts.path.split("/") if s]
    if not segments:
        raise _invalid(original, "no channel or message in the link")

    is_private_id = False
    if segments[0] == "c":
        is_private_id = True
        segments = segments[1:]
    elif segments[0] == "s":
        segments = segments[1:]

    # <channel>/<msg> or <channel>/<topic>/<msg>
    if len(segments) not in (2, 3):
        raise _invalid(original, "no message ID in the link")

    channel = segments[0]
    if is_private_id:
        if not channel.isdigit():
            raise _invalid(original, "private links need a numeric channel ID")
    elif not USERNAME.match(channel):
        raise _invalid(original, f"{channel!r} is not a valid channel username")

    if len(segments) == 3 and not segments[1].isdigit():
        raise _invalid(original, "unexpected path segment")

    match = MESSAGE_PART.match(segments[-1])
    if not match:
        raise _invalid(
            original, "the message part must be a number or a range like 100-200"
        )

    start_id = int(match.group("start"))
    end_id = int(match.group("end") or start_id)

    if min(start_id, end_id) < 1:
        raise _invalid(original, "message IDs start at 1")

    # A backward range such as 658-511 is allowed: it downloads 658 first.

    return TelegramInput(
        channel=channel,
        start_id=start_id,
        end_id=end_id,
        is_private_id=is_private_id,
    )


def split_links(text: str) -> list[str]:
    """Split free text into links: whitespace/comma separated, '#' comment lines ignored."""
    links: list[str] = []
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            continue
        links.extend(token for token in re.split(r"[\s,]+", line) if token)
    return links
