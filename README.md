# Telegram Media Extractor

A desktop-friendly tool that downloads videos, photos and files from Telegram channels and groups using **your own Telegram account**, including private channels you are a member of and media that Telegram does not let you save directly.

- **Public and private** channels and groups, including forum topics
- **Single messages, ranges and backward ranges** (`100-200` or `200-100`)
- **Batch mode**: many links at once, from the command line or a text file
- **Resume**: an interrupted download continues from where it stopped
- **Skip what you already have**: running the same command again downloads only what is missing
- **Automatic retries** on dropped connections, Telegram flood limits and expired file references
- **Filters and quality**: only videos, only photos, or pick a video quality when Telegram offers several
- **Live progress** for each file: progress bar, speed and ETA
- **Two ways to use it**: a browser app (`teldownweb`) or a terminal prompt (`teldown`), both one Win+R away
- Built on [Telethon](https://github.com/LonamiWebs/Telethon) (MTProto user client), not a bot

---

## Quick start (Windows, no terminal needed)

1. Install **Python 3.11+** from [python.org](https://www.python.org/downloads/) and tick **"Add python.exe to PATH"**.
2. Download this repository (green **Code** button → **Download ZIP**) and unzip it somewhere permanent, e.g. `C:\Users\you\telegram-media-extractor`.
3. Double-click **`Install shortcuts (Windows).bat`** once. It sets everything up (about a minute) and adds two Win+R shortcuts.
4. Press **Win+R**, type **`teldownweb`**, press Enter. The app opens in your browser and walks you through connecting your Telegram account.

From then on: **Win+R → `teldownweb`** for the browser app, or **Win+R → `teldown`** for the terminal version.

macOS / Linux: run `./install-shortcuts.sh` once, then type `teldownweb` or `teldown` in a terminal. See [Shortcuts](#shortcuts-teldown-and-teldownweb).

---

## Contents

1. [Quick start](#quick-start-windows-no-terminal-needed)
2. [The browser app](#the-browser-app)
3. [Shortcuts: teldown and teldownweb](#shortcuts-teldown-and-teldownweb)
4. [Requirements](#requirements)
5. [Get your Telegram API credentials](#1-get-your-telegram-api-credentials)
6. [Install](#2-install)
7. [Configure](#3-configure)
8. [First run and login](#4-first-run-and-login)
9. [Usage](#usage)
10. [Options](#options)
11. [Supported links](#supported-links)
12. [Resume, skip and retries](#resume-skip-and-retries)
13. [Troubleshooting](#troubleshooting)
14. [Development](#development)
15. [Privacy and security](#privacy-and-security)

---

## The browser app

Start it with **Win+R → `teldownweb`**, by double-clicking **`Start Telegram Media Extractor.bat`** (`.command` on macOS), or with `telegram-downloader --gui`.

**First time:** three short steps.
1. Paste your API ID and API hash ([how to get them](#1-get-your-telegram-api-credentials)). They are saved to `.env.local` on your computer.
2. Enter your phone number with country code.
3. Enter the login code Telegram sends to your Telegram app, and your two-step verification password if you use one.

**Downloading:**
- Paste one or more message links. Each link is checked as you type, so you see straight away what will be downloaded, or what's wrong with a link.
- Pick the folder with **Browse** (or type a path), and optionally choose Videos / Photos / Files only, a video quality, and **Newest first**.
- Press **Start download**. Every file gets its own row that fills up as it downloads, with speed and time left; finished files turn green, files you already had are marked **Skipped**, failures are red with the reason.
- **Stop** keeps partial files. Press **Start download** again with the same links and it continues where it stopped.
- **Open folder** shows the downloaded files.

The app runs only on your computer (`127.0.0.1`). Each start creates a new secret key that only the opened browser tab knows, so other websites can't use it. Keep the window that opened with it running while you download; close it to quit.

---

## Shortcuts: teldown and teldownweb

| Shortcut | What it does |
|---|---|
| `teldownweb` | Opens the browser app |
| `teldown` | Opens a terminal with an options guide and asks for a link. Type the link and any options on one line, e.g. `https://t.me/c/1234567890/658-511 -t video -o "D:\Videos"`. After each download it asks for the next link; type `exit` or press Enter to quit, `help` to see the guide again |

**Install them once:**
- **Windows:** double-click `Install shortcuts (Windows).bat`. It adds the project's `bin` folder to your user PATH (so Win+R and any terminal find them), creates the Python environment, and keeps any older `teldown.bat` / `teldownweb.bat` in your user folder as a `.bak` backup. If Win+R can't find them right away, sign out of Windows and back in.
- **macOS / Linux:** run `./install-shortcuts.sh`. It links the commands into `~/.local/bin` and tells you if that folder still needs adding to your PATH.

The shortcuts run the copy of the project you installed them from. If you move the folder, run the installer again. On first start, and whenever `requirements.txt` changes, they install what's needed automatically.

---

## Requirements

- **Python 3.11 or newer** ([python.org/downloads](https://www.python.org/downloads/)). On Windows, tick **"Add python.exe to PATH"** during installation.
- **Git** ([git-scm.com](https://git-scm.com/downloads)), or download the repository as a ZIP from GitHub.
- A Telegram account, and the Telegram API credentials described next.

Check your Python version:

```bash
python --version      # Windows
python3 --version     # macOS / Linux
```

---

## Setup

### 1. Get your Telegram API credentials

1. Open [https://my.telegram.org/apps](https://my.telegram.org/apps) and log in with your phone number (the code arrives in your Telegram app).
2. Fill in the **Create new application** form. App title and short name can be anything (e.g. `media-extractor`); platform can be **Desktop**.
3. Copy the **App api_id** (a number) and **App api_hash** (a 32-character string).

> Keep these private. Anyone with them and your session file can act as your Telegram account.

### 2. Install

#### Windows (PowerShell)

```powershell
git clone https://github.com/InfamousPause/telegram-media-extractor.git
cd telegram-media-extractor

python -m venv .venv
.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
pip install -e .
```

If PowerShell refuses to run `Activate.ps1` ("running scripts is disabled"), allow it for your user once and try again:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

In Command Prompt (cmd.exe) activate with `.venv\Scripts\activate.bat` instead.

#### macOS / Linux

```bash
git clone https://github.com/InfamousPause/telegram-media-extractor.git
cd telegram-media-extractor

python3 -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt
pip install -e .
```

> **About `cryptg`:** it uses native code to decrypt downloads much faster. Prebuilt wheels exist for common platforms. If it fails to install, remove the `cryptg` line from `requirements.txt` and `pyproject.toml`; Telethon falls back to a slower pure-Python implementation.

Each time you open a new terminal, activate the virtual environment again (`.\.venv\Scripts\Activate.ps1` or `source .venv/bin/activate`) before running the tool.

### 3. Configure

Copy the example settings file:

```bash
copy .env.example .env.local     # Windows (cmd / PowerShell)
cp .env.example .env.local       # macOS / Linux
```

Open `.env.local` in any text editor and fill it in:

```env
TELEGRAM_API_ID=12345678
TELEGRAM_API_HASH=abcdef1234567890abcdef1234567890

# Where the login session is stored (no extension): creates data/telegram.session
TELEGRAM_SESSION=data/telegram

# Default download folder (can be overridden with --output)
TELEGRAM_DOWNLOAD_DIR=downloads
```

| Setting | Required | Default | Meaning |
|---|---|---|---|
| `TELEGRAM_API_ID` | yes | | Your api_id from my.telegram.org |
| `TELEGRAM_API_HASH` | yes | | Your api_hash from my.telegram.org |
| `TELEGRAM_SESSION` | no | `data/telegram` | Session file path, without `.session` |
| `TELEGRAM_DOWNLOAD_DIR` | no | `downloads` | Default output folder |

The tool looks for `.env.local` in the folder you run it from first, then in the project folder. Relative paths in it are relative to the folder that contains `.env.local`. Absolute paths such as `D:\Videos` also work. The settings can also be given as ordinary environment variables.

`.env.local` is in `.gitignore` and is never committed.

### 4. First run and login

```bash
telegram-downloader
```

On the first run Telethon asks for:

1. Your phone number with country code, e.g. `+919876543210`
2. The login code Telegram sends to your Telegram app
3. Your two-step verification password, if you have one

The session is then saved to `data/telegram.session` and later runs log in automatically.

> The session file gives full access to your account. It is gitignored. Never share or commit it. To log out, delete it (and end the session under Telegram → Settings → Devices).

---

## Usage

```bash
# Prompt for links interactively
telegram-downloader

# One message
telegram-downloader https://t.me/c/1234567890/511

# A range, oldest to newest
telegram-downloader https://t.me/c/1234567890/511-658

# A backward range, newest to oldest
telegram-downloader https://t.me/c/1234567890/658-511

# Several links in one run, only videos, into a specific folder
telegram-downloader -o "D:\Videos\Show" --type video https://t.me/c/1234567890/511-540 https://t.me/c/1234567890/600-620

# Links from a file, 720p where Telegram offers several qualities
telegram-downloader -i links.txt --quality 720
```

`python -m telegram_downloader` works the same as `telegram-downloader`.

**Links file format:** one or more links per line, separated by spaces or commas. Lines starting with `#` are ignored.

```text
# Season 1
https://t.me/c/1234567890/511-540
https://t.me/c/1234567890/600-620
```

Every link is checked before logging in, so a typo is reported straight away.

### Example output

```
Telegram session authorized.

Channel: 1234567890
Message range: 658-655 (newest first)
Resolved channel: My Channel
Channel ID: 1234567890
Messages found: 4
Messages containing media: 4
Saving to: D:\Videos\Show

• Message 658: already downloaded (episode_12.mp4)
Downloading 2/4: episode_11.mp4
  [████████████--------]  60.0%  10.1 MB / 16.8 MB  3.8 MB/s  ETA 00:02
✓ Message 657: episode_11.mp4 (16.8 MB)
...

Download summary:
Messages requested: 4
Media found: 4
Downloaded: 3
Already downloaded: 1
Skipped (no media): 0
Failed: 0
```

The exit code is `0` when nothing failed, `1` when a file failed, `2` for invalid input or configuration and `130` when interrupted with Ctrl+C.

---

## Options

| Option | Default | Description |
|---|---|---|
| `LINK ...` | prompt | One or more message links or ranges |
| `-i, --input-file FILE` | | Read links from a text file (added to any links given on the command line) |
| `-o, --output DIR` | `TELEGRAM_DOWNLOAD_DIR` or `downloads` | Folder to save files in; created if missing |
| `-t, --type {all,video,photo,document}` | `all` | Only download this kind of media. `document` means other files (PDF, ZIP, audio…) |
| `-q, --quality Q` | `best` | When Telegram offers several qualities of a video: `best`, `worst`, or a height such as `720`/`720p` (highest quality not above it) |
| `--reverse` | off | Download every range newest first, same as writing it backwards |
| `-r, --retries N` | `3` | Retries per file after network errors before giving up |
| `--version` | | Print the version |
| `-h, --help` | | Show help |

When a lower quality than the original is chosen, the file name gets a suffix such as `episode_720p.mp4`.

---

## Supported links

The `https://` part is optional, `telegram.me` works as well as `t.me`, and extra parts such as `?single` or `?comment=5` are ignored. Any message part can be a single ID (`100`), a range (`100-200`) or a backward range (`200-100`).

| Link | Meaning |
|---|---|
| `https://t.me/channelname/100` | Public channel or group |
| `https://t.me/c/1234567890/100` | Private channel or group (numeric ID) |
| `https://t.me/channelname/5/100` | Message in a forum topic (topic 5) |
| `https://t.me/c/1234567890/5/100` | Message in a private forum topic |
| `https://t.me/s/channelname/100` | Web preview link |

To get a link: in Telegram Desktop or Web, right-click a message → **Copy Message Link**. For a range, copy the first and last message links and join the IDs with `-`.

---

## Resume, skip and retries

- **Resume.** Files are written to `name.ext.part` and renamed only once complete. If a download stops (Ctrl+C, crash, lost connection, shutdown), run **the same command** again: it continues from the bytes already on disk instead of starting over.
- **Skip.** Finished downloads are recorded in `.telegram-downloader.json` inside the output folder, and a file of the same name and size counts as done too. Running a command again downloads only what is missing, so the same command can be used to "top up" a folder.
- **Same names.** Two different files with the same name are both kept: the second is saved as `name (1).ext`. Names that are not allowed on Windows (`:`, `?`, `"`, `|`…) are cleaned automatically.
- **Retries.** Dropped connections and Telegram server errors are retried with increasing waits (`--retries`). Flood-limit waits requested by Telegram are waited out automatically. Expired file references are refreshed by re-reading the message.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `TELEGRAM_API_ID is not set` | Create `.env.local` as in [Configure](#3-configure), in the project folder or the folder you run from |
| `'telegram-downloader' is not recognized` | Activate the virtual environment, or run `python -m telegram_downloader` |
| `Could not find channel '…'` | Your account must be a member of the channel. Open it once in Telegram and check the link |
| `Channel '…' is private or you were removed` | Join the channel again with this account |
| Downloads are slow | Make sure `cryptg` is installed (`pip show cryptg`). Telegram also limits speed for non-Premium accounts |
| `Telegram asked to wait Ns` | Telegram's flood limit; the tool waits and continues by itself |
| Progress bar not shown | It is shown only in an interactive terminal. In logs you get one line per file |
| Want to log in with another account | Delete `data/telegram.session` (or point `TELEGRAM_SESSION` elsewhere) and run again |

---

## Development

```bash
pip install -e ".[dev]"
pytest
```

The tests use fake Telegram objects and need no account or network.

```
telegram-media-extractor/
├── src/telegram_downloader/
│   ├── cli.py           # Command-line options, prompts, summary, exit codes
│   ├── config.py        # Loads settings from .env.local / environment
│   ├── telegram.py      # Telethon client, login, channel lookup, message fetch
│   ├── input_parser.py  # Parses message links and link lists
│   ├── downloader.py    # Media selection, resume, skip, retries, stats
│   ├── progress.py      # Live terminal progress bar
│   ├── gui.py           # Local web server for the browser app
│   ├── web/index.html   # The browser app's page
│   └── utils.py         # Shared types and file-name cleaning
├── bin/                 # teldown / teldownweb launchers (Windows .cmd + macOS/Linux)
├── scripts/             # First-run setup and the shortcut installer
├── tests/               # pytest suite
├── .env.example         # Settings template
├── pyproject.toml
└── requirements.txt
```

---

## Limitations

- Files are downloaded one at a time.
- The browser app runs one download job at a time; add all links to it at once.
- Downloads photos and documents (videos, audio, files). Polls, stickers packs, stories and other message types are skipped.
- Very large ranges are read in full before downloading starts.

---

## Privacy and security

- Your credentials (`.env.local`) and session file (`data/*.session`) are gitignored and never leave your machine.
- The tool is a normal Telegram client logged in as you. It can only see chats your account can see.
- Only download content you have the right to access and keep. Respect channel owners' rights and Telegram's Terms of Service.

---

## License

MIT
