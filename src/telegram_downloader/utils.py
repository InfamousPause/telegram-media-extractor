from dataclasses import dataclass


@dataclass(frozen=True)
class TelegramInput:
    channel: str
    start_id: int
    end_id: int
    is_private_id: bool