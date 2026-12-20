from telegram_downloader.utils import MAX_NAME_LENGTH, sanitize_filename


def test_keeps_normal_names():
    assert sanitize_filename("Episode 01 [1080p].mp4") == "Episode 01 [1080p].mp4"


def test_replaces_windows_invalid_characters():
    assert sanitize_filename('Bleach: Ep 1 "TYBW" | part?.mkv') == "Bleach_ Ep 1 _TYBW_ _ part_.mkv"


def test_strips_directories():
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("..\\..\\evil.exe") == "evil.exe"


def test_reserved_and_empty_names():
    assert sanitize_filename("CON.txt") == "_CON.txt"
    assert sanitize_filename("...", fallback="media_5") == "media_5"
    assert sanitize_filename("name. ") == "name"


def test_long_names_keep_extension():
    name = sanitize_filename("x" * 500 + ".mp4")
    assert len(name) <= MAX_NAME_LENGTH
    assert name.endswith(".mp4")
