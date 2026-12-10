"""UTC timestamp helpers shared by agents, services, and persistence."""
from datetime import datetime, timezone


def now_iso() -> str:
    """Return a second-precision UTC timestamp with its timezone offset."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
