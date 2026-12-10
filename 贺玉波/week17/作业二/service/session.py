"""Create and index live interviewer agent sessions."""
import threading

from agent.realtime_interviewer import RealtimeInterviewerAgent
from models import DuplexSessionConfig
from storage.archive import SessionArchive, new_session_id


class SessionState:
    """Thread-safe registry for active sessions and recently completed SSE streams."""

    FINISHED_EVENT_TTL_SECONDS = 60

    def __init__(self):
        self.lock = threading.Lock()
        self.sessions = {}
        self.finished_sessions = {}

    def create(self, config):
        config = DuplexSessionConfig.model_validate(config)
        archive_id = str(config.archive_id or new_session_id())
        config = config.model_copy(update={"archive_id": archive_id})
        with self.lock:
            if archive_id in self.sessions or archive_id in self.finished_sessions:
                raise ValueError("this interview archive already has a voice session")
            archive = SessionArchive.create(archive_id)
            session = RealtimeInterviewerAgent(config, archive=archive, on_finished=self._mark_finished)
            self.sessions[session.id] = session
        try:
            session.start()
        except Exception:
            self.release(session.id, session)
            raise
        return session

    def get(self, session_id):
        with self.lock:
            return self.sessions.get(str(session_id or ""))

    def get_for_events(self, session_id):
        """Find active sessions or sessions retained briefly for their terminal SSE event."""
        key = str(session_id or "")
        with self.lock:
            return self.sessions.get(key) or self.finished_sessions.get(key)

    def _mark_finished(self, session):
        """Move a closed session to a short-lived index so SSE can consume its final event."""
        with self.lock:
            if self.sessions.get(session.id) is session:
                self.sessions.pop(session.id, None)
            self.finished_sessions[session.id] = session
        timer = threading.Timer(
            self.FINISHED_EVENT_TTL_SECONDS,
            self.release,
            args=(session.id, session),
        )
        timer.daemon = True
        timer.start()

    def release(self, session_id, expected=None):
        """Remove a session reference without deleting a newer object that reuses its ID."""
        key = str(session_id or "")
        with self.lock:
            for collection in (self.sessions, self.finished_sessions):
                current = collection.get(key)
                if current is not None and (expected is None or current is expected):
                    collection.pop(key, None)

    def close(self, session_id, reason="client"):
        session = self.get(session_id)
        if session:
            session.close(reason)
            return True
        return False


STATE = SessionState()
