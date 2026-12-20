import asyncio

import pytest

from telegram_downloader import cli, config


def test_bad_link_fails_before_login(capsys):
    code = asyncio.run(cli.main(["https://example.com/nope/1"]))
    assert code == 2
    assert "Invalid Telegram message link" in capsys.readouterr().err


def test_bad_quality(capsys):
    code = asyncio.run(cli.main(["--quality", "ultra", "https://t.me/durov/1"]))
    assert code == 2
    assert "Invalid quality" in capsys.readouterr().err


def test_missing_credentials(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(config, "PROJECT_ROOT", tmp_path)
    monkeypatch.delenv("TELEGRAM_API_ID", raising=False)
    monkeypatch.delenv("TELEGRAM_API_HASH", raising=False)
    code = asyncio.run(cli.main(["https://t.me/durov/1"]))
    assert code == 2
    assert "TELEGRAM_API_ID is not set" in capsys.readouterr().err


def test_config_paths_relative_to_env_file(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    (project / ".env.local").write_text(
        "TELEGRAM_API_ID=123\nTELEGRAM_API_HASH=abc\nTELEGRAM_DOWNLOAD_DIR=out\n"
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(config, "PROJECT_ROOT", project)
    for name in ("TELEGRAM_API_ID", "TELEGRAM_API_HASH", "TELEGRAM_SESSION", "TELEGRAM_DOWNLOAD_DIR"):
        monkeypatch.delenv(name, raising=False)

    loaded = config.load_config()
    assert loaded.api_id == 123
    assert loaded.session_path == str(project / "data" / "telegram")
    assert loaded.download_dir == str(project / "out")


def test_input_file(tmp_path):
    links = tmp_path / "links.txt"
    links.write_text("# list\nhttps://t.me/durov/1\nhttps://t.me/durov/2-3\n", encoding="utf-8")
    args = cli.build_parser().parse_args(["-i", str(links), "https://t.me/durov/9"])
    assert cli.collect_links(args) == [
        "https://t.me/durov/9",
        "https://t.me/durov/1",
        "https://t.me/durov/2-3",
    ]


def test_help_runs():
    with pytest.raises(SystemExit) as exc:
        cli.build_parser().parse_args(["--help"])
    assert exc.value.code == 0
