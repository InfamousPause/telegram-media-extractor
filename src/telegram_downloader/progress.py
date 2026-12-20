import shutil
import sys
import time


def format_size(size_bytes: float) -> str:
    """Format bytes into a human-readable size string (B, KB, MB, GB)."""
    if size_bytes < 0:
        return "0 B"
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if size_bytes < 1024 or unit == "TB":
            return f"{size_bytes:.1f} {unit}" if unit != "B" else f"{int(size_bytes)} B"
        size_bytes /= 1024
    return f"{size_bytes:.1f} B"


def format_time(seconds: float | None) -> str:
    """Format seconds into MM:SS or HH:MM:SS."""
    if seconds is None or seconds < 0:
        return "--:--"
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


class DownloadProgress:
    """Live terminal progress reporter for downloading media files."""

    def __init__(
        self,
        current_item: int,
        total_items: int,
        message_id: int,
        filename: str,
        total_bytes: int | None = None,
    ) -> None:
        self.current_item = current_item
        self.total_items = total_items
        self.message_id = message_id
        self.filename = filename
        self.total_bytes = total_bytes

        self.start_time = time.monotonic()
        self.last_update_time = 0.0
        self.last_bytes = 0
        self.speed = 0.0
        self.is_tty = sys.stdout.isatty()

        # Display which file is being downloaded
        sys.stdout.write(f"Downloading {current_item}/{total_items}: {filename}\n")
        sys.stdout.flush()

    def update(self, current_bytes: int, total_bytes: int | None = None) -> None:
        if total_bytes:
            self.total_bytes = total_bytes

        now = time.monotonic()
        dt = now - self.last_update_time
        is_complete = self.total_bytes is not None and current_bytes >= self.total_bytes

        # Throttle updates in terminal to reduce CPU load and flicker (approx every 80ms)
        if dt < 0.08 and not is_complete:
            return

        # Calculate smoothed transfer rate
        if self.last_update_time == 0.0:
            self.speed = 0.0
        else:
            inst_speed = (current_bytes - self.last_bytes) / dt if dt > 0 else 0.0
            if self.speed == 0.0:
                self.speed = inst_speed
            else:
                self.speed = 0.3 * inst_speed + 0.7 * self.speed

        self.last_update_time = now
        self.last_bytes = current_bytes

        if not self.is_tty:
            return

        cols = shutil.get_terminal_size((80, 24)).columns
        bar_width = 20
        if cols < 80:
            bar_width = max(5, cols - 55)

        if self.total_bytes and self.total_bytes > 0:
            pct = min(1.0, max(0.0, current_bytes / self.total_bytes))
            filled = int(bar_width * pct)
            bar = "█" * filled + "-" * (bar_width - filled)
            pct_str = f"{pct * 100:5.1f}%"
            size_str = f"{format_size(current_bytes)} / {format_size(self.total_bytes)}"
            eta = (self.total_bytes - current_bytes) / self.speed if self.speed > 0 else None
            eta_str = f"ETA {format_time(eta)}"
        else:
            bar = "?" * bar_width
            pct_str = "  ?  %"
            size_str = f"{format_size(current_bytes)}"
            eta_str = "ETA --:--"

        speed_str = f"{format_size(self.speed)}/s" if self.speed > 0 else "-- B/s"
        line = f"  [{bar}] {pct_str}  {size_str}  {speed_str}  {eta_str}"

        sys.stdout.write(f"\r\033[K{line}")
        sys.stdout.flush()

    def _line(self, text: str) -> None:
        prefix = "\r\033[K" if self.is_tty else ""
        sys.stdout.write(f"{prefix}{text}\n")
        sys.stdout.flush()

    def complete(
        self,
        saved_name: str,
        final_size: int | None = None,
        note: str | None = None,
    ) -> None:
        size = final_size or self.total_bytes
        size_str = f" ({format_size(size)})" if size else ""
        note_str = f" — {note}" if note else ""
        self._line(f"✓ Message {self.message_id}: {saved_name}{size_str}{note_str}")

    def info(self, text: str) -> None:
        """Print a status line (retry, flood wait) without ending the item."""
        self._line(f"  ! {text}")
        # Restart speed measurement after a pause.
        self.last_update_time = 0.0

    def fail(self, error_message: str) -> None:
        self._line(f"✗ Message {self.message_id}: {error_message}")
