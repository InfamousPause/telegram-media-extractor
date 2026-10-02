# Telegram Media Extractor

A general-purpose command-line tool that downloads media (photos and videos) from Telegram channels using your own Telegram account.

- Works with both **public** and **private** channels you are a member of
- Supports **message ranges** — download a single message or a span of hundreds
- Shows **live progress** per file: progress bar, speed, and ETA
- Uses [Telethon](https://github.com/LonamiWebs/Telethon) (MTProto user client) — not a bot

---

## Requirements

- Python 3.11 or newer
- A Telegram account
- Telegram API credentials (API ID + API Hash)

---

## Getting API Credentials

1. Go to [https://my.telegram.org/apps](https://my.telegram.org/apps)
2. Log in with your phone number
3. Create an app (name and description don't matter)
4. Copy your **API ID** (integer) and **API Hash** (string)

Keep these secret. Do not commit them anywhere.

---

## Installation

```bash
git clone https://github.com/InfamousPause/telegram-media-extractor.git
cd telegram-media-extractor

python3 -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt
pip install -e .
```

> **Note:** `cryptg` is included in the dependencies. It uses native C code for decryption and significantly speeds up downloads. If it fails to install on your system, you can remove it — Telethon will fall back to a slower Python implementation.

---

## Configuration

Copy the example environment file:

```bash
cp .env.example .env.local
```

Edit `.env.local` and fill in your credentials:

```env
TELEGRAM_API_ID=12345678
TELEGRAM_API_HASH=abcdef1234567890abcdef1234567890
TELEGRAM_SESSION=data/telegram
```

`.env.local` is gitignored and will never be committed.

---

## First Run — Authentication

On the first run, Telethon will prompt you to authenticate:

```bash
telegram-downloader
```

You will be asked for:
1. Your phone number (with country code, e.g. `+919876543210`)
2. The OTP Telegram sends to your Telegram app

After successful login, a session file is saved at `data/telegram.session`. Subsequent runs use this session automatically — you won't be prompted again.

> **Important:** The session file grants full access to your Telegram account. It is gitignored. Never share or commit it.

---

## Usage

```bash
telegram-downloader
```

You will be prompted to enter a Telegram message link:

```
Enter Telegram message link or range:
> https://t.me/c/1234567890/511-658
```

Downloaded files are saved to `downloads/`.

### Supported link formats

| Format | Type | Example |
|---|---|---|
| `https://t.me/channelname/100` | Public, single message | `https://t.me/durov/100` |
| `https://t.me/channelname/100-200` | Public, range | `https://t.me/durov/100-200` |
| `https://t.me/c/1234567890/100` | Private, single message | `https://t.me/c/1234567890/100` |
| `https://t.me/c/1234567890/100-200` | Private, range | `https://t.me/c/1234567890/100-200` |

Private channel links use a numeric channel ID (`t.me/c/ID/...`). You can get these from the Telegram web app by right-clicking a message → Copy Message Link.

---

## What Gets Downloaded

The tool downloads messages containing:
- **Photos** (`MessageMediaPhoto`)
- **Documents** (videos, files, etc.) (`MessageMediaDocument`)

Messages without media are counted as skipped and produce no output file.

Filenames come from the document's original filename when available. For photos (which have no filename), a timestamp-based name is generated: `photo_YYYY-MM-DD_HH-MM-SS.jpg`.

If a file with the same name already exists in the output directory, Telethon will automatically append a number suffix (e.g. `file (2).mp4`) rather than overwriting.

---

## Example Output

```
Telegram session authorized.

Enter Telegram message link or range:
> https://t.me/c/1234567890/511-515

Channel: 1234567890
Message range: 511-515
Resolved channel: My Channel
Channel ID: 1234567890
Messages found: 5
Messages containing media: 5

Downloading 1/5: photo_2026-09-21_07-31-55.jpg
✓ Message 511: photo_2026-09-21_07-31-55.jpg (44.9 KB)
Downloading 2/5: intro_video.mp4
  [████████████--------]  60.0%  10.1 MB / 16.8 MB  380.2 KB/s  ETA 00:18
  ...
✓ Message 512: intro_video.mp4 (16.8 MB)

Download summary:
Requested: 5
Media found: 5
Downloaded: 5
Skipped: 0
Failed: 0
```

---

## Project Structure

```
telegram-media-extractor/
├── src/
│   └── telegram_downloader/
│       ├── cli.py           # Entry point and user interaction
│       ├── config.py        # Loads credentials from .env.local
│       ├── telegram.py      # Telethon client, auth, channel resolution, message fetch
│       ├── input_parser.py  # Parses Telegram message links into structured input
│       ├── downloader.py    # Media detection, download, stats
│       ├── progress.py      # Live terminal progress bar
│       └── utils.py         # Shared data types (TelegramInput)
├── .env.example             # Template for credentials
├── pyproject.toml
└── requirements.txt
```

---

## Limitations

- **Sequential downloads only.** Files are downloaded one at a time.
- **No resume.** If interrupted, already-completed files remain on disk but the run does not resume from where it stopped.
- **No overwrite protection.** Existing files get a numbered suffix, not a skip.
- **Telegram API rate limits** may slow large downloads. The tool does not retry on flood errors.
- **Supported media types** are photos and documents only. Polls, sticker packs, and other message types are skipped.

---

## Privacy and Security

- Your credentials (`TELEGRAM_API_ID`, `TELEGRAM_API_HASH`) and session file (`data/telegram.session`) are **never committed** — they are gitignored.
- This tool acts as a legitimate Telegram client using your account. It only accesses channels you are already a member of.
- Do not use this tool to download content you do not have permission to access.

---

## License

MIT
