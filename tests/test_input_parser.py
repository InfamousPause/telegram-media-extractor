import pytest

from telegram_downloader.input_parser import parse_telegram_input, split_links


@pytest.mark.parametrize(
    "link, channel, start, end, private",
    [
        ("https://t.me/durov/100", "durov", 100, 100, False),
        ("https://t.me/durov/100-200", "durov", 100, 200, False),
        ("https://t.me/c/1234567890/511-658", "1234567890", 511, 658, True),
        ("https://t.me/c/1234567890/511/", "1234567890", 511, 511, True),
        # Formats the old parser rejected
        ("t.me/durov/100", "durov", 100, 100, False),
        ("http://telegram.me/durov/5", "durov", 5, 5, False),
        ("https://t.me/durov/100?single", "durov", 100, 100, False),
        ("https://t.me/c/1234567890/12/345", "1234567890", 345, 345, True),
        ("https://t.me/c/1234567890/12/345-400", "1234567890", 345, 400, True),
        ("https://t.me/somegroup/7/88", "somegroup", 88, 88, False),
        ("https://t.me/s/durov/100", "durov", 100, 100, False),
        ("  https://t.me/durov/1  ", "durov", 1, 1, False),
    ],
)
def test_valid_links(link, channel, start, end, private):
    parsed = parse_telegram_input(link)
    assert parsed.channel == channel
    assert parsed.start_id == start
    assert parsed.end_id == end
    assert parsed.is_private_id is private


@pytest.mark.parametrize(
    "link",
    [
        "",
        "hello",
        "https://example.com/durov/100",
        "https://t.me/durov",
        "https://t.me/c/notanumber/10",
        "https://t.me/durov/abc",
        "https://t.me/durov/0",
        "https://t.me/a/1",
    ],
)
def test_invalid_links(link):
    with pytest.raises(ValueError):
        parse_telegram_input(link)


def test_backward_range_is_kept_in_order():
    parsed = parse_telegram_input("https://t.me/c/1234567890/658-655")
    assert (parsed.start_id, parsed.end_id) == (658, 655)
    assert parsed.is_reversed
    assert parsed.message_ids == [658, 657, 656, 655]


def test_forward_range_order():
    parsed = parse_telegram_input("https://t.me/durov/511-514")
    assert not parsed.is_reversed
    assert parsed.message_ids == [511, 512, 513, 514]


def test_backward_range_cannot_reach_zero():
    with pytest.raises(ValueError):
        parse_telegram_input("https://t.me/durov/5-0")


def test_split_links():
    text = "# my list\nhttps://t.me/a_b_c/1, https://t.me/a_b_c/2\n\n  t.me/c/1/3  \n"
    assert split_links(text) == [
        "https://t.me/a_b_c/1",
        "https://t.me/a_b_c/2",
        "t.me/c/1/3",
    ]
