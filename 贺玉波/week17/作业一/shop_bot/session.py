"""会话状态：多轮上下文与澄清次数，永不过期地堆消息会拖慢 jev，所以按条数裁剪。"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field


@dataclass
class Session:
    session_id: str
    messages: list[dict[str, str]] = field(default_factory=list)
    clarify_count: int = 0
    last_category: str | None = None

    def add(self, role: str, content: str, limit: int) -> None:
        self.messages.append({"role": role, "content": content})
        if len(self.messages) > limit:
            del self.messages[: len(self.messages) - limit]


class SessionStore:
    def __init__(self, max_messages: int) -> None:
        self.max_messages = max_messages
        self._sessions: dict[str, Session] = {}
        self._lock = threading.Lock()

    def get(self, session_id: str) -> Session:
        with self._lock:
            if session_id not in self._sessions:
                self._sessions[session_id] = Session(session_id=session_id)
            return self._sessions[session_id]

    def reset(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)

    def history(self, session_id: str) -> list[dict[str, str]]:
        return list(self.get(session_id).messages)
