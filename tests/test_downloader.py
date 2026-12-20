import asyncio
import datetime
import json

import pytest
from telethon import errors
from telethon.tl.types import (
    Document,
    DocumentAttributeFilename,
    DocumentAttributeVideo,
    Message,
    MessageMediaDocument,
    PeerChannel,
)

from telegram_downloader import downloader
from telegram_downloader.downloader import (
    MANIFEST_NAME,
    build_filename,
    download_messages,
    media_kind,
    parse_quality,
    resolve_target,
    select_document,
)

DATE = datetime.datetime(2026, 9, 21, 7, 31, 55, tzinfo=datetime.timezone.utc)


def make_document(doc_id, size, height=None, name=None, mime="video/mp4"):
    attributes = []
    if height:
        attributes.append(
            DocumentAttributeVideo(duration=10, w=height * 16 // 9, h=height)
        )
    if name:
        attributes.append(DocumentAttributeFilename(file_name=name))
    return Document(
        id=doc_id,
        access_hash=0,
        file_reference=b"",
        date=DATE,
        mime_type=mime,
        size=size,
        dc_id=1,
        attributes=attributes,
    )


def make_message(msg_id, document, alt=None, client=None):
    message = Message(
        id=msg_id,
        peer_id=PeerChannel(42),
        date=DATE,
        message="",
        media=MessageMediaDocument(document=document, alt_documents=alt),
    )
    message._client = client
    return message


class FakeClient:
    """Serves bytes of a fake file the way TelegramClient.iter_download does."""

    def __init__(self, files, fail_after=None):
        self.files = files  # document id -> bytes
        self.fail_after = fail_after  # raise once after this many bytes
        self.offsets = []

    async def iter_download(self, document, *, offset=0, request_size, file_size=None):
        assert offset % downloader.OFFSET_ALIGN == 0
        self.offsets.append(offset)
        data = self.files[document.id]
        position = offset
        while position < len(data):
            if self.fail_after is not None and position >= self.fail_after:
                self.fail_after = None
                raise ConnectionError("connection reset")
            chunk = data[position:position + min(request_size, 4096)]
            position += len(chunk)
            yield chunk


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    async def instant(_seconds):
        return None

    monkeypatch.setattr(downloader.asyncio, "sleep", instant)


def test_parse_quality():
    assert parse_quality("best") == "best"
    assert parse_quality("WORST") == "worst"
    assert parse_quality("720p") == 720
    assert parse_quality("1080") == 1080
    with pytest.raises(ValueError):
        parse_quality("hd")


def test_select_document_quality():
    original = make_document(1, 900, height=1080, name="ep.mp4")
    alts = [make_document(2, 300, height=480), make_document(3, 600, height=720)]
    message = make_message(10, original, alts)

    assert select_document(message, "best").id == 1
    assert select_document(message, "worst").id == 2
    assert select_document(message, 720).id == 3
    assert select_document(message, 360).id == 2  # nothing that small: lowest
    assert build_filename(message, alts[1]) == "ep_720p.mp4"
    assert build_filename(message, original) == "ep.mp4"
    assert media_kind(message) == "video"


def test_media_kind_document():
    message = make_message(1, make_document(1, 10, name="a.pdf", mime="application/pdf"))
    assert media_kind(message) == "document"


def test_resolve_target(tmp_path):
    (tmp_path / "a.mp4").write_bytes(b"x" * 10)
    assert resolve_target(tmp_path, "a.mp4", 10) == (tmp_path / "a.mp4", True)
    assert resolve_target(tmp_path, "a.mp4", 99) == (tmp_path / "a (1).mp4", False)
    assert resolve_target(tmp_path, "b.mp4", 5) == (tmp_path / "b.mp4", False)


def run(coro):
    return asyncio.run(coro)


def test_download_resume_and_skip(tmp_path):
    data = bytes(range(256)) * 100  # 25,600 bytes
    document = make_document(7, len(data), height=720, name="Bleach: ep 1.mp4")
    client = FakeClient({7: data}, fail_after=8192)
    message = make_message(511, document, client=client)

    # The connection drops after 8 KiB; the retry resumes from there.
    stats = run(download_messages([message], tmp_path, retries=2))
    assert stats.downloaded == 1 and stats.failed == 0
    saved = tmp_path / "Bleach_ ep 1.mp4"
    assert saved.read_bytes() == data
    assert client.offsets == [0, 8192]
    assert not list(tmp_path.glob("*.part"))

    manifest = json.loads((tmp_path / MANIFEST_NAME).read_text())
    assert list(manifest.values()) == ["Bleach_ ep 1.mp4"]

    # A second run downloads nothing.
    stats = run(download_messages([message], tmp_path))
    assert stats.downloaded == 0 and stats.already_present == 1
    assert client.offsets == [0, 8192]


def test_partial_file_from_previous_run_is_resumed(tmp_path):
    data = b"a" * 20000
    document = make_document(8, len(data), name="clip.mp4")
    client = FakeClient({8: data})
    (tmp_path / "clip.mp4.part").write_bytes(data[:10000])

    stats = run(download_messages([make_message(1, document, client=client)], tmp_path))
    assert stats.downloaded == 1
    assert client.offsets == [8192]  # 10000 rounded down to a 4 KiB boundary
    assert (tmp_path / "clip.mp4").read_bytes() == data


def test_same_name_different_files_kept_apart(tmp_path):
    first = make_document(1, 5000, name="video.mp4")
    second = make_document(2, 6000, name="video.mp4")
    client = FakeClient({1: b"1" * 5000, 2: b"2" * 6000})
    messages = [make_message(1, first, client=client), make_message(2, second, client=client)]

    stats = run(download_messages(messages, tmp_path))
    assert stats.downloaded == 2
    assert (tmp_path / "video.mp4").read_bytes() == b"1" * 5000
    assert (tmp_path / "video (1).mp4").read_bytes() == b"2" * 6000


def test_gives_up_after_retries(tmp_path):
    class AlwaysFails(FakeClient):
        async def iter_download(self, document, **kwargs):
            raise ConnectionError("offline")
            yield b""  # pragma: no cover

    message = make_message(1, make_document(1, 100, name="x.mp4"), client=AlwaysFails({}))
    stats = run(download_messages([message], tmp_path, retries=2))
    assert stats.failed == 1 and stats.downloaded == 0


def test_flood_wait_is_waited_out(tmp_path):
    class FloodOnce(FakeClient):
        flooded = False

        async def iter_download(self, document, **kwargs):
            if not self.flooded:
                self.flooded = True
                raise errors.FloodWaitError(request=None, capture=30)
            async for chunk in super().iter_download(document, **kwargs):
                yield chunk

    client = FloodOnce({1: b"z" * 100})
    message = make_message(1, make_document(1, 100, name="x.mp4"), client=client)
    stats = run(download_messages([message], tmp_path, retries=0))
    assert stats.downloaded == 1


def test_type_filter(tmp_path):
    video = make_message(1, make_document(1, 10, height=480, name="v.mp4"),
                         client=FakeClient({1: b"v" * 10}))
    pdf = make_message(2, make_document(2, 10, name="d.pdf", mime="application/pdf"),
                       client=FakeClient({2: b"d" * 10}))
    stats = run(download_messages([video, pdf], tmp_path, media_type="video"))
    assert stats.downloaded == 1 and stats.filtered == 1
    assert (tmp_path / "v.mp4").exists() and not (tmp_path / "d.pdf").exists()


def test_backward_fetch_and_download_order(tmp_path):
    from telegram_downloader.telegram import get_messages_in_range

    client = FakeClient({i: bytes([i]) * 50 for i in (1, 2, 3)})
    by_id = {
        i: make_message(i, make_document(i, 50, height=480, name=f"ep{i}.mp4"), client=client)
        for i in (1, 2, 3)
    }

    class FakeTelegram:
        async def get_messages(self, channel, ids):
            self.ids = ids
            return [by_id.get(i) for i in ids]

    fake = FakeTelegram()
    messages = run(get_messages_in_range(fake, None, 3, 1))
    assert fake.ids == [3, 2, 1]
    assert [m.id for m in messages] == [3, 2, 1]

    order = []
    original = downloader._download_document

    async def record(client_, document, target, cb):
        order.append(target.name)
        return await original(client_, document, target, cb)

    downloader._download_document = record
    try:
        stats = run(download_messages(messages, tmp_path))
    finally:
        downloader._download_document = original
    assert stats.downloaded == 3
    assert order == ["ep3.mp4", "ep2.mp4", "ep1.mp4"]
