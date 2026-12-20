import asyncio

from aiohttp.test_utils import TestClient, TestServer

from telegram_downloader import cli, gui


def run_client(check):
    async def go():
        state = gui.App()
        state.token = "secret"
        server = TestServer(gui.build_app(state), host="127.0.0.1")
        await server.start_server()
        state.port = server.port
        client = TestClient(server)
        await client.start_server()
        try:
            await check(client, state)
        finally:
            await client.close()

    asyncio.run(go())


def test_api_needs_token():
    async def check(client, state):
        assert (await client.get("/api/state")).status == 401
        resp = await client.post("/api/links/check", json={"text": "https://t.me/durov/5-1"},
                                 headers={"X-Token": "secret"})
        data = await resp.json()
        assert resp.status == 200
        assert data["links"][0]["reversed"] is True and data["links"][0]["count"] == 5

    run_client(check)


def test_page_served_and_foreign_origin_refused():
    async def check(client, state):
        page = await client.get("/")
        assert page.status == 200 and "Telegram Media Extractor" in await page.text()
        resp = await client.post("/api/links/check", json={"text": "x"},
                                 headers={"X-Token": "secret", "Origin": "https://evil.example"})
        assert resp.status == 403

    run_client(check)


def test_setup_validates_keys():
    async def check(client, state):
        resp = await client.post("/api/setup", json={"apiId": "abc", "apiHash": "x"},
                                 headers={"X-Token": "secret"})
        assert resp.status == 400
        assert "number" in (await resp.json())["error"]

    run_client(check)


def test_start_requires_login():
    async def check(client, state):
        resp = await client.post("/api/job/start", json={"text": "https://t.me/durov/1"},
                                 headers={"X-Token": "secret"})
        assert resp.status == 401

    run_client(check)


def test_save_credentials_keeps_other_settings(tmp_path, monkeypatch):
    env = tmp_path / ".env.local"
    env.write_text("TELEGRAM_API_ID=1\nTELEGRAM_DOWNLOAD_DIR=D:\\Bleach\n", encoding="utf-8")
    monkeypatch.setenv("TELEGRAM_API_ID", "1")
    gui.save_credentials("123", "a" * 32, env)
    text = env.read_text(encoding="utf-8")
    assert "TELEGRAM_API_ID=123" in text
    assert "TELEGRAM_API_HASH=" + "a" * 32 in text
    assert "TELEGRAM_DOWNLOAD_DIR=D:\\Bleach" in text


def test_interactive_line_keeps_windows_paths():
    line = r'https://t.me/c/123/658-511 -o "D:\Videos\My Show" -t video'
    assert cli._split_line(line) == [
        "https://t.me/c/123/658-511", "-o", r"D:\Videos\My Show", "-t", "video",
    ]
