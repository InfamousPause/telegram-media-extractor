"""Local web interface: ``telegram-downloader --gui``.

Runs a small web server on 127.0.0.1 and opens it in the browser. Only this
computer can reach it, and every API call must carry a secret token that is
created at start-up and handed to the browser in the opening URL, so other
web pages cannot drive it.
"""

import asyncio
import os
import secrets
import socket
import subprocess
import sys
import time
import webbrowser
from importlib.resources import files
from pathlib import Path

from aiohttp import web
from telethon import errors

from . import config as config_module
from .config import ConfigError, load_config
from .downloader import MEDIA_TYPES, DownloadStats, download_messages, parse_quality
from .input_parser import parse_telegram_input, split_links
from .telegram import create_client, get_messages_in_range, resolve_channel

DEFAULT_PORT = 8765
MAX_LOG = 200


# --------------------------------------------------------------------------
# Download job state, shared with the browser by polling /api/job
# --------------------------------------------------------------------------

class ItemProgress:
    """Progress of one file, in the shape DownloadProgress has for the terminal."""

    def __init__(self, item: dict) -> None:
        self.item = item
        self.last_time = 0.0
        self.last_bytes = 0

    def update(self, current_bytes: int, total_bytes: int | None = None) -> None:
        item = self.item
        item["status"] = "downloading"
        if total_bytes:
            item["total"] = total_bytes
        now = time.monotonic()
        if self.last_time:
            dt = now - self.last_time
            if dt < 0.25 and current_bytes < (item["total"] or 0):
                item["bytes"] = current_bytes
                return
            speed = (current_bytes - self.last_bytes) / dt if dt > 0 else 0.0
            item["speed"] = speed if not item["speed"] else 0.3 * speed + 0.7 * item["speed"]
        self.last_time = now
        self.last_bytes = current_bytes
        item["bytes"] = current_bytes

    def info(self, text: str) -> None:
        self.item["status"] = "retrying"
        self.item["note"] = text
        self.last_time = 0.0

    def complete(self, saved_name: str, final_size: int | None = None, note: str | None = None) -> None:
        item = self.item
        item.update(
            status="skipped" if note else "done",
            name=saved_name,
            bytes=final_size or item["total"] or item["bytes"],
            note=note or "",
            speed=0,
        )
        if final_size:
            item["total"] = final_size

    def fail(self, error_message: str) -> None:
        self.item.update(status="failed", note=error_message, speed=0)


class WebReporter:
    def __init__(self, job: "Job", link_index: int) -> None:
        self.job = job
        self.link_index = link_index

    def _add(self, message_id: int, name: str, total: int | None, status: str, note: str = "") -> dict:
        item = {
            "link": self.link_index,
            "message_id": message_id,
            "name": name,
            "total": total,
            "bytes": 0,
            "speed": 0,
            "status": status,
            "note": note,
        }
        self.job.items.append(item)
        return item

    def start_item(self, current_item, total_items, message_id, filename, total_bytes):
        return ItemProgress(self._add(message_id, filename, total_bytes, "downloading"))

    def already_downloaded(self, message_id: int, filename: str) -> None:
        self._add(message_id, filename, None, "skipped", "already downloaded")

    def unavailable(self, message_id: int) -> None:
        self._add(message_id, "", None, "failed", "media is no longer available")


class Job:
    def __init__(self, links: list[dict], output: str, options: dict) -> None:
        self.links = links
        self.output = output
        self.options = options
        self.items: list[dict] = []
        self.status = "running"
        self.stats = DownloadStats()
        self.started = time.time()
        self.finished: float | None = None
        self.task: asyncio.Task | None = None

    def snapshot(self) -> dict:
        return {
            "status": self.status,
            "output": self.output,
            "options": self.options,
            "links": self.links,
            "items": self.items,
            "stats": self.stats.__dict__,
            "started": self.started,
            "finished": self.finished,
        }


# --------------------------------------------------------------------------
# Application
# --------------------------------------------------------------------------

def _friendly(exc: BaseException) -> str:
    messages = {
        errors.PhoneNumberInvalidError: "That phone number isn't valid. Include the country code, e.g. +91 98765 43210.",
        errors.PhoneNumberBannedError: "Telegram has banned this phone number.",
        errors.PhoneCodeInvalidError: "That code is wrong. Check the latest message from Telegram and try again.",
        errors.PhoneCodeExpiredError: "That code has expired. Request a new one.",
        errors.PasswordHashInvalidError: "That password is wrong.",
        errors.ApiIdInvalidError: "Telegram rejected the API ID and API hash. Copy them again from my.telegram.org.",
    }
    for kind, text in messages.items():
        if isinstance(exc, kind):
            return text
    if isinstance(exc, errors.FloodWaitError):
        return f"Telegram asks you to wait {exc.seconds} seconds before trying again."
    if isinstance(exc, (ConnectionError, OSError)):
        return "Can't reach Telegram. Check your internet connection."
    return f"{type(exc).__name__}: {exc}"


class App:
    def __init__(self) -> None:
        self.token = secrets.token_urlsafe(24)
        self.config = None
        self.config_error = ""
        self.client = None
        self.phone: str | None = None
        self.needs_password = False
        self.job: Job | None = None
        self.port = DEFAULT_PORT

    # -- Telegram client -----------------------------------------------------

    async def load(self) -> None:
        try:
            self.config = load_config()
            self.config_error = ""
        except ConfigError as exc:
            self.config = None
            self.config_error = str(exc)
            return
        if self.client is not None:
            await self.client.disconnect()
        self.client = create_client(self.config)
        try:
            await self.client.connect()
        except Exception as exc:  # noqa: BLE001 - shown to the user
            self.config_error = _friendly(exc)

    async def authorized(self) -> bool:
        if self.client is None or not self.client.is_connected():
            return False
        try:
            return await self.client.is_user_authorized()
        except Exception:  # noqa: BLE001
            return False

    async def close(self) -> None:
        if self.job and self.job.task and not self.job.task.done():
            self.job.task.cancel()
        if self.client is not None:
            await self.client.disconnect()

    # -- Downloads -----------------------------------------------------------

    async def run_job(self, job: Job, parsed_links: list) -> None:
        try:
            for index, parsed in enumerate(parsed_links):
                link = job.links[index]
                link["status"] = "reading"
                try:
                    channel = await resolve_channel(self.client, parsed.channel, parsed.is_private_id)
                    link["title"] = channel.title
                    messages = await get_messages_in_range(
                        self.client, channel, parsed.start_id, parsed.end_id
                    )
                    link["found"] = len(messages)
                    link["status"] = "downloading"
                    stats = await download_messages(
                        messages,
                        job.output,
                        media_type=job.options["type"],
                        quality=job.options["quality"],
                        retries=job.options["retries"],
                        reporter=WebReporter(job, index),
                    )
                    job.stats.add(stats)
                    link["status"] = "done"
                except ValueError as exc:
                    link.update(status="failed", error=str(exc))
                    job.stats.failed += 1
                except (KeyboardInterrupt, asyncio.CancelledError):
                    raise
                except Exception as exc:  # noqa: BLE001
                    link.update(status="failed", error=_friendly(exc))
                    job.stats.failed += 1
            job.status = "done"
        except asyncio.CancelledError:
            job.status = "stopped"
            for item in job.items:
                if item["status"] in ("downloading", "retrying"):
                    item.update(status="stopped", note="start again to resume", speed=0)
            for link in job.links:
                if link["status"] in ("waiting", "reading", "downloading"):
                    link["status"] = "stopped"
        finally:
            job.finished = time.time()
            # Count items reported but not tallied because the job stopped.
            if job.status == "stopped":
                job.stats.downloaded = sum(1 for i in job.items if i["status"] == "done")


STATE = web.AppKey("state", App)


# --------------------------------------------------------------------------
# HTTP layer
# --------------------------------------------------------------------------

def _json_error(message: str, status: int = 400) -> web.Response:
    return web.json_response({"error": message}, status=status)


@web.middleware
async def guard(request: web.Request, handler):
    app: App = request.app[STATE]
    host = request.headers.get("Host", "")
    if host not in (f"127.0.0.1:{app.port}", f"localhost:{app.port}"):
        return _json_error("Forbidden host.", 403)
    if request.path.startswith("/api/"):
        if not secrets.compare_digest(request.headers.get("X-Token", ""), app.token):
            return _json_error("This page is out of date. Close it and start the app again.", 401)
        origin = request.headers.get("Origin")
        if origin and origin not in (f"http://127.0.0.1:{app.port}", f"http://localhost:{app.port}"):
            return _json_error("Forbidden origin.", 403)
    response = await handler(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


async def _body(request: web.Request) -> dict:
    try:
        data = await request.json()
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


async def index(request: web.Request) -> web.Response:
    html = files("telegram_downloader").joinpath("web/index.html").read_text(encoding="utf-8")
    return web.Response(
        text=html,
        content_type="text/html",
        headers={
            "Content-Security-Policy": (
                "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                "connect-src 'self'; frame-ancestors 'none'"
            )
        },
    )


async def state(request: web.Request) -> web.Response:
    app: App = request.app[STATE]
    authorized = await app.authorized()
    me = None
    if authorized:
        user = await app.client.get_me()
        me = {
            "name": " ".join(filter(None, [user.first_name, user.last_name])) or user.username or "",
            "username": user.username,
            "phone": f"+{user.phone[:2]}…{user.phone[-2:]}" if user.phone else None,
        }
    step = "setup" if app.config is None else (
        "ready" if authorized else ("password" if app.needs_password else ("code" if app.phone else "phone"))
    )
    return web.json_response({
        "step": step,
        "configError": app.config_error,
        "me": me,
        "phone": app.phone,
        "defaults": {
            "output": app.config.download_dir if app.config else str(Path.cwd() / "downloads"),
            "types": MEDIA_TYPES,
        },
        "canPickFolder": _tk_available(),
        "job": app.job.snapshot() if app.job else None,
    })


def _env_target() -> Path:
    existing = config_module.find_env_file()
    if existing:
        return existing
    root = config_module.PROJECT_ROOT
    if (root / "pyproject.toml").is_file() and os.access(root, os.W_OK):
        return root / config_module.ENV_FILENAME
    return Path.cwd() / config_module.ENV_FILENAME


def save_credentials(api_id: str, api_hash: str, path: Path | None = None) -> Path:
    path = path or _env_target()
    values = {"TELEGRAM_API_ID": api_id, "TELEGRAM_API_HASH": api_hash}
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else [
        "# Telegram API credentials from https://my.telegram.org/apps",
    ]
    seen = set()
    for i, line in enumerate(lines):
        key = line.split("=", 1)[0].strip()
        if key in values:
            lines[i] = f"{key}={values[key]}"
            seen.add(key)
    lines += [f"{k}={v}" for k, v in values.items() if k not in seen]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.environ.update(values)
    return path


async def setup(request: web.Request) -> web.Response:
    app: App = request.app[STATE]
    data = await _body(request)
    api_id = str(data.get("apiId", "")).strip()
    api_hash = str(data.get("apiHash", "")).strip()
    if not api_id.isdigit():
        return _json_error("The API ID is a number, like 12345678.")
    if len(api_hash) != 32 or any(c not in "0123456789abcdefABCDEF" for c in api_hash):
        return _json_error("The API hash is 32 letters and digits, like 0123456789abcdef0123456789abcdef.")
    save_credentials(api_id, api_hash)
    await app.load()
    if app.config_error:
        return _json_error(app.config_error)
    return web.json_response({"ok": True})


async def send_code(request: web.Request) -> web.Response:
    app: App = request.app[STATE]
    data = await _body(request)
    phone = "".join(ch for ch in str(data.get("phone", "")) if ch.isdigit() or ch == "+")
    if len(phone.lstrip("+")) < 7:
        return _json_error("Enter your phone number with the country code, e.g. +91 98765 43210.")
    if not phone.startswith("+"):
        phone = "+" + phone
    if app.client is None:
        return _json_error("Add your API credentials first.")
    try:
        if not app.client.is_connected():
            await app.client.connect()
        await app.client.send_code_request(phone)
    except Exception as exc:  # noqa: BLE001
        return _json_error(_friendly(exc))
    app.phone = phone
    app.needs_password = False
    return web.json_response({"ok": True})


async def sign_in(request: web.Request) -> web.Response:
    app: App = request.app[STATE]
    data = await _body(request)
    if not app.phone:
        return _json_error("Enter your phone number first.")
    try:
        if "password" in data:
            await app.client.sign_in(password=str(data["password"]))
        else:
            code = "".join(ch for ch in str(data.get("code", "")) if ch.isdigit())
            if not code:
                return _json_error("Enter the code Telegram sent you.")
            await app.client.sign_in(phone=app.phone, code=code)
    except errors.SessionPasswordNeededError:
        app.needs_password = True
        return web.json_response({"ok": False, "needsPassword": True})
    except Exception as exc:  # noqa: BLE001
        return _json_error(_friendly(exc))
    app.phone = None
    app.needs_password = False
    return web.json_response({"ok": True})


async def restart_login(request: web.Request) -> web.Response:
    app: App = request.app[STATE]
    app.phone = None
    app.needs_password = False
    return web.json_response({"ok": True})


async def log_out(request: web.Request) -> web.Response:
    app: App = request.app[STATE]
    if app.job and app.job.task and not app.job.task.done():
        return _json_error("Stop the download before logging out.", 409)
    try:
        await app.client.log_out()
    except Exception as exc:  # noqa: BLE001
        return _json_error(_friendly(exc))
    await app.load()
    return web.json_response({"ok": True})


def _describe(parsed) -> dict:
    return {
        "channel": parsed.channel,
        "private": parsed.is_private_id,
        "start": parsed.start_id,
        "end": parsed.end_id,
        "count": abs(parsed.end_id - parsed.start_id) + 1,
        "reversed": parsed.is_reversed,
    }


async def check_links(request: web.Request) -> web.Response:
    data = await _body(request)
    results = []
    for link in split_links(str(data.get("text", ""))):
        try:
            results.append({"link": link, "ok": True, **_describe(parse_telegram_input(link))})
        except ValueError as exc:
            results.append({"link": link, "ok": False, "error": str(exc)})
    return web.json_response({"links": results})


async def start_job(request: web.Request) -> web.Response:
    app: App = request.app[STATE]
    if not await app.authorized():
        return _json_error("Log in to Telegram first.", 401)
    if app.job and app.job.task and not app.job.task.done():
        return _json_error("A download is already running.", 409)

    data = await _body(request)
    links = split_links(str(data.get("text", "")))
    if not links:
        return _json_error("Paste at least one message link.")
    parsed_links = []
    for link in links:
        try:
            parsed = parse_telegram_input(link)
        except ValueError as exc:
            return _json_error(str(exc))
        if data.get("reverse") and not parsed.is_reversed:
            parsed = type(parsed)(parsed.channel, parsed.end_id, parsed.start_id, parsed.is_private_id)
        parsed_links.append(parsed)

    media_type = data.get("type", "all")
    if media_type not in MEDIA_TYPES:
        return _json_error("Unknown media type.")
    try:
        quality = parse_quality(str(data.get("quality", "best")))
    except ValueError as exc:
        return _json_error(str(exc))

    output = str(data.get("output", "")).strip() or app.config.download_dir
    output_path = Path(output).expanduser()
    if not output_path.is_absolute():
        output_path = Path(app.config.download_dir).parent / output_path
    try:
        output_path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return _json_error(f"Can't use that folder: {exc.strerror}.")

    job = Job(
        links=[{"link": link, "status": "waiting", "title": None, "found": None, "error": None,
                **_describe(parsed)} for link, parsed in zip(links, parsed_links)],
        output=str(output_path),
        options={"type": media_type, "quality": quality, "retries": 3},
    )
    app.job = job
    job.task = asyncio.create_task(app.run_job(job, parsed_links))
    return web.json_response({"ok": True})


async def stop_job(request: web.Request) -> web.Response:
    app: App = request.app[STATE]
    if app.job and app.job.task and not app.job.task.done():
        app.job.task.cancel()
        try:
            await app.job.task
        except asyncio.CancelledError:
            pass
    return web.json_response({"ok": True})


async def job_state(request: web.Request) -> web.Response:
    app: App = request.app[STATE]
    return web.json_response({"job": app.job.snapshot() if app.job else None})


def _tk_available() -> bool:
    try:
        import tkinter  # noqa: F401
    except ImportError:
        return False
    return True


def _ask_folder(initial: str) -> str:
    import tkinter
    from tkinter import filedialog

    root = tkinter.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        return filedialog.askdirectory(
            initialdir=initial if Path(initial).is_dir() else str(Path.home()),
            title="Choose where to save downloads",
            mustexist=False,
        ) or ""
    finally:
        root.destroy()


async def pick_folder(request: web.Request) -> web.Response:
    data = await _body(request)
    if not _tk_available():
        return _json_error("Folder picker isn't available here. Type the folder path instead.", 501)
    chosen = await asyncio.to_thread(_ask_folder, str(data.get("current", "")))
    return web.json_response({"path": str(Path(chosen)) if chosen else ""})


async def open_folder(request: web.Request) -> web.Response:
    data = await _body(request)
    path = Path(str(data.get("path", ""))).expanduser()
    if not path.is_dir():
        return _json_error("That folder doesn't exist yet.")
    if sys.platform.startswith("win"):
        os.startfile(path)  # noqa: S606 - opens Explorer on a folder
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])
    return web.json_response({"ok": True})


def build_app(state_obj: App) -> web.Application:
    application = web.Application(middlewares=[guard], client_max_size=256 * 1024)
    application[STATE] = state_obj
    application.router.add_get("/", index)
    application.router.add_get("/api/state", state)
    application.router.add_post("/api/setup", setup)
    application.router.add_post("/api/login/code", send_code)
    application.router.add_post("/api/login/sign-in", sign_in)
    application.router.add_post("/api/login/restart", restart_login)
    application.router.add_post("/api/logout", log_out)
    application.router.add_post("/api/links/check", check_links)
    application.router.add_post("/api/job/start", start_job)
    application.router.add_post("/api/job/stop", stop_job)
    application.router.add_get("/api/job", job_state)
    application.router.add_post("/api/folder/pick", pick_folder)
    application.router.add_post("/api/folder/open", open_folder)
    return application


def _free_port(preferred: int) -> int:
    for port in (preferred, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
            return sock.getsockname()[1]
    raise OSError("No free port")


async def serve(open_browser: bool = True, port: int | None = None) -> None:
    state_obj = App()
    state_obj.port = _free_port(port or DEFAULT_PORT)
    await state_obj.load()

    runner = web.AppRunner(build_app(state_obj), access_log=None)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", state_obj.port)
    await site.start()

    url = f"http://127.0.0.1:{state_obj.port}/#token={state_obj.token}"
    print("Telegram Media Extractor is running.")
    print(f"Open this address if your browser didn't open by itself:\n  {url}")
    print("Keep this window open while downloading. Press Ctrl+C to quit.", flush=True)
    if open_browser:
        webbrowser.open(url)

    try:
        await asyncio.Event().wait()
    finally:
        await state_obj.close()
        await runner.cleanup()


def run(argv: list[str] | None = None) -> None:
    import argparse

    parser = argparse.ArgumentParser(prog="telegram-downloader-gui")
    parser.add_argument("--port", type=int, default=None, help=f"port to use (default {DEFAULT_PORT})")
    parser.add_argument("--no-browser", action="store_true", help="don't open the browser")
    args = parser.parse_args(argv)
    try:
        asyncio.run(serve(open_browser=not args.no_browser, port=args.port))
    except KeyboardInterrupt:
        print("\nStopped. Unfinished downloads resume next time you start them.")
