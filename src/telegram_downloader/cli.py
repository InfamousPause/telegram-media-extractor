import argparse
import asyncio
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from .config import ConfigError, load_config
from .downloader import (
    MEDIA_TYPES,
    DownloadStats,
    download_messages,
    has_media,
    matches_type,
    parse_quality,
)
from .input_parser import parse_telegram_input, split_links
from .utils import TelegramInput


def _package_version() -> str:
    try:
        return version("telegram-media-extractor")
    except PackageNotFoundError:
        return "unknown"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="telegram-downloader",
        description=(
            "Download photos and videos from Telegram channels with your own "
            "account. Run without links to be prompted for them."
        ),
        epilog=(
            "Examples:\n"
            "  telegram-downloader https://t.me/c/1234567890/511-658\n"
            "  telegram-downloader -o D:\\Videos --type video --quality 720 LINK1 LINK2\n"
            "  telegram-downloader -i links.txt\n\n"
            "Interrupted? Run the same command again: finished files are skipped "
            "and partial ones resume."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "links",
        nargs="*",
        help="message links or ranges, e.g. https://t.me/name/100-200",
    )
    parser.add_argument(
        "-i", "--input-file",
        type=Path,
        help="text file with links (one per line or space separated; # comments)",
    )
    parser.add_argument(
        "-o", "--output",
        help="folder to save files in (default: TELEGRAM_DOWNLOAD_DIR or ./downloads)",
    )
    parser.add_argument(
        "-t", "--type",
        dest="media_type",
        choices=MEDIA_TYPES,
        default="all",
        help="only download this kind of media (default: all)",
    )
    parser.add_argument(
        "-q", "--quality",
        default="best",
        help=(
            "video quality when Telegram offers several: best, worst, or a "
            "height such as 720 (default: best)"
        ),
    )
    parser.add_argument(
        "--reverse",
        action="store_true",
        help=(
            "download each range newest-first (same as writing it backwards, "
            "e.g. 658-511)"
        ),
    )
    parser.add_argument(
        "-r", "--retries",
        type=int,
        default=3,
        help="retries per file after network errors (default: 3)",
    )
    parser.add_argument(
        "--gui",
        action="store_true",
        help="open the app in your browser instead of using the terminal",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {_package_version()}",
    )
    return parser


def collect_links(args: argparse.Namespace) -> list[str]:
    links = list(args.links)
    if args.input_file:
        try:
            text = args.input_file.read_text(encoding="utf-8-sig")
        except OSError as exc:
            raise ValueError(f"Cannot read {args.input_file}: {exc.strerror}") from None
        links.extend(split_links(text))
    return links


def prompt_links() -> list[str]:
    text = input(
        "\nEnter Telegram message link(s) or range(s), separated by spaces:\n> "
    )
    return split_links(text)


def print_summary(stats: DownloadStats, title: str = "Download summary") -> None:
    print(f"\n{title}:")
    print(f"Messages requested: {stats.requested}")
    print(f"Media found: {stats.media_found}")
    if stats.filtered:
        print(f"Filtered out by --type: {stats.filtered}")
    print(f"Downloaded: {stats.downloaded}")
    print(f"Already downloaded: {stats.already_present}")
    print(f"Skipped (no media): {stats.skipped}")
    print(f"Failed: {stats.failed}")


async def process_link(client, parsed: TelegramInput, output_dir: str, args) -> DownloadStats:
    from .telegram import get_messages_in_range, resolve_channel

    if args.reverse and not parsed.is_reversed:
        parsed = TelegramInput(
            channel=parsed.channel,
            start_id=parsed.end_id,
            end_id=parsed.start_id,
            is_private_id=parsed.is_private_id,
        )

    order = "newest first" if parsed.is_reversed else "oldest first"
    print(f"\nChannel: {parsed.channel}")
    print(f"Message range: {parsed.start_id}-{parsed.end_id} ({order})")

    channel = await resolve_channel(client, parsed.channel, parsed.is_private_id)
    print(f"Resolved channel: {channel.title}")
    print(f"Channel ID: {channel.id}")

    messages = await get_messages_in_range(
        client, channel, parsed.start_id, parsed.end_id
    )
    print(f"Messages found: {len(messages)}")

    media_count = sum(1 for message in messages if has_media(message))
    wanted = sum(
        1 for message in messages
        if has_media(message) and matches_type(message, args.media_type)
    )
    print(f"Messages containing media: {media_count}")
    if args.media_type != "all":
        print(f"Matching --type {args.media_type}: {wanted}")
    print(f"Saving to: {Path(output_dir).resolve()}\n")

    return await download_messages(
        messages,
        output_dir,
        media_type=args.media_type,
        quality=args.quality,
        retries=args.retries,
    )


async def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    try:
        args.quality = parse_quality(args.quality)
        if args.retries < 0:
            raise ValueError("--retries cannot be negative.")
        links = collect_links(args)
        # Check every link before logging in, so a typo fails fast.
        parsed_links = [parse_telegram_input(link) for link in links]
        config = load_config()
    except (ValueError, ConfigError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    from .telegram import authenticate, create_client

    output_dir = args.output or config.download_dir
    client = create_client(config)
    total = DownloadStats()

    try:
        await authenticate(client)

        while not parsed_links:
            try:
                parsed_links = [parse_telegram_input(link) for link in prompt_links()]
            except ValueError as exc:
                print(f"Error: {exc}")

        for parsed in parsed_links:
            try:
                total.add(await process_link(client, parsed, output_dir, args))
            except ValueError as exc:
                print(f"Error: {exc}")
                total.failed += 1

    finally:
        await client.disconnect()

    print_summary(total, "Download summary" if len(parsed_links) <= 1 else "Overall summary")
    return 1 if total.failed else 0


def _make_output_safe() -> None:
    # Consoles or redirected output that are not UTF-8 (common on Windows)
    # cannot encode the progress symbols; replace instead of crashing.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                if stream.isatty():
                    stream.reconfigure(errors="replace")
                else:
                    # Piped or redirected: write UTF-8 so log files keep the symbols.
                    stream.reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):
                pass


GUIDE = """
Telegram Media Extractor
========================
Paste a message link, optionally followed by options, and press Enter.

  Links
    https://t.me/channel/100           one message
    https://t.me/c/1234567890/511-658  a range, oldest first
    https://t.me/c/1234567890/658-511  a range written backwards: newest first
    Several links on one line are fine, separated by spaces.

  Options (add after the link)
    -o FOLDER     save to this folder, e.g. -o "D:\\Videos\\Show"
    -t video      only videos   (also: photo, document, all)
    -q 720        video quality: best, worst, or a height like 1080 / 720 / 480
    --reverse     download every range newest first
    -r 5          retries per file after network errors (default 3)
    -i FILE       also read links from a text file

  Examples
    https://t.me/c/1234567890/511-658 -t video
    https://t.me/c/1234567890/658-511 -o "D:\\Bleach" -q 720

  Already-downloaded files are skipped and stopped downloads resume,
  so you can always run the same link again.
  Default folder: {output}
  Type exit (or just press Enter) to quit.
"""


def _split_line(line: str) -> list[str]:
    """Split like a shell, but keep Windows backslashes in paths."""
    import shlex

    lexer = shlex.shlex(line, posix=True)
    lexer.whitespace_split = True
    lexer.escape = ""  # backslashes are path separators, not escapes
    return list(lexer)


def interactive() -> int:
    """Prompt loop used by the `teldown` shortcut."""
    try:
        output = load_config().download_dir
    except ConfigError:
        output = "(set up .env.local first)"
    print(GUIDE.format(output=output))

    code = 0
    while True:
        try:
            line = input("\nLink and options > ").strip()
        except EOFError:
            break
        if not line or line.lower() in ("exit", "quit", "q"):
            break
        if line.lower() in ("help", "?", "-h", "--help"):
            print(GUIDE.format(output=output))
            continue
        try:
            argv = _split_line(line)
        except ValueError as exc:
            print(f"Error: {exc} (check your quotes)")
            continue
        if "--gui" in argv:
            print("Use the teldownweb shortcut to open the app in your browser.")
            continue
        try:
            code = asyncio.run(main(argv))
        except SystemExit as exc:  # argparse error or --help/--version
            code = exc.code if isinstance(exc.code, int) else 2
        except KeyboardInterrupt:
            print(
                "\nStopped. Run the same link again to resume where it stopped."
            )
            code = 130
    return code


def _quiet_library_logs() -> None:
    # Telethon prints its own reconnect notices (e.g. "Attempt 1 at new
    # auth_key failed") that it recovers from by itself; hide them.
    import logging

    logging.getLogger("telethon").setLevel(logging.ERROR)


def run(argv: list[str] | None = None) -> None:
    _make_output_safe()
    _quiet_library_logs()
    args_list = sys.argv[1:] if argv is None else argv
    if "--gui" in args_list:
        from .gui import run as run_gui

        run_gui([a for a in args_list if a != "--gui"])
        return
    if "--interactive" in args_list:
        sys.exit(interactive())
    try:
        code = asyncio.run(main(argv))
    except KeyboardInterrupt:
        print(
            "\nInterrupted. Run the same command again to resume: finished files "
            "are skipped and partial downloads continue where they stopped.",
            file=sys.stderr,
        )
        code = 130
    except EOFError:
        print("\nNo input given.", file=sys.stderr)
        code = 2
    sys.exit(code)
