"""管理单场实时语音会话、上游连接、前端事件队列与完整转写。"""
import logging
import queue
import threading
import time
from time import monotonic
from typing import Protocol

from models.report import InterviewMinuteScore
from .minute_scoring import score_snapshot

from agent.realtime_interviewer_prompt import DEFAULT_INSTRUCTIONS
from models import DuplexSessionConfig, InterviewTranscriptEntry, SessionEvent

from config import (
    MINUTE_SCORE_INTERVAL_SECONDS,
    AUDIO_IDLE_SECONDS,
    MAX_CALL_GRACE_SECONDS,
    MAX_CALL_SECONDS,
)
from api.doubao import DoubaoSeeduplexClient, WebSocketError
from utils.time import now_iso


class TranscriptArchive(Protocol):
    """Minimal persistence contract required by one live interviewer session."""

    id: str

    def update_metadata(self, **updates): ...

    def write_transcript(self, transcript): ...

    def append_jsonl(self, name, value): ...


class RealtimeInterviewerAgent:
    """将浏览器音频接入上游 Seeduplex，并在后台线程持续处理双向事件。"""

    def __init__(self, config, *, archive: TranscriptArchive, on_finished=None):
        self.config = DuplexSessionConfig.model_validate(config)
        self.id = str(self.config.archive_id or archive.id)
        self.archive = archive
        self.events = queue.Queue()
        self.transcript: list[InterviewTranscriptEntry] = []
        self.transcript_lock = threading.RLock()
        self.client = None
        self.ready = threading.Event()
        self.closed = threading.Event()
        self._minute_score_lock = threading.Lock()
        self._minute_thread = None
        self.started_at = time.time()
        self.last_audio_at = self.started_at
        self.muted = False
        self.close_reason = ""
        self.usage = {}
        self._on_finished = on_finished
        self._transcription_start = {}
        self._response_start = None
        self.archive.update_metadata(
            status="active",
            started_at=now_iso(),
            title=self.config.title,
            question_count=len(self.config.questions),
        )
        self.archive.write_transcript(self.transcript)

    def start(self):
        """在会话已登记到 SessionState 后启动上游接收和超时监控线程。"""
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        threading.Thread(target=self._watch, daemon=True).start()

    def emit(self, event_type, payload):
        """把上游或本地状态事件放入队列，由 SSE 请求线程转发给浏览器。"""
        event = SessionEvent(type=event_type, ts=time.time(), **payload)
        self.events.put(event.model_dump(mode="json", exclude_unset=True))

    def _record_transcript(self, role, text, timestamp=None):
        """追加一条有效转写，并在锁内同步更新归档，保证评估读取完整快照。"""
        text = str(text or "").strip()
        if not text:
            return
        entry = InterviewTranscriptEntry(role=role, text=text, ts=timestamp or now_iso())
        with self.transcript_lock:
            self.transcript.append(entry)
            self.archive.write_transcript(list(self.transcript))

    def transcript_snapshot(self):
        """在锁内复制转写列表，避免评估期间与后台接收线程发生竞争。"""
        with self.transcript_lock:
            return [item.model_dump(mode="json", exclude_unset=True) for item in self.transcript]

    def _run(self):
        """建立上游 WebSocket 会话，并将转写、用量和连接状态事件归档。"""
        try:
            self.client = DoubaoSeeduplexClient(api_key=self.config.api_key, connect_id=self.id)
            self.client.connect()
            self.emit("local.connected", {"session_id": self.id, "logid": self.client.response_header("X-Tt-Logid")})
            session_create = self.client.session_create_event(
                self.config,
                instructions=self.config.instructions or DEFAULT_INSTRUCTIONS,
            )
            self.emit("local.outgoing", {"event": session_create})
            self.client.send_event(session_create)
            self.started_at = self.last_audio_at = time.time()
            self.ready.set()
            # 由单一接收线程按上游顺序处理事件；HTTP 线程只负责发送控制/音频帧。
            while not self.closed.is_set():
                msg = self.client.receive_event()
                recv_at = time.time()
                self.emit("upstream.event", {"event": msg})
                mtype = msg.get("type")
                if mtype == "session.created":
                    self._start_minute_scoring()
                    opening = self.config.opening.strip()
                    if opening:
                        self.speak(opening)
                if mtype == "conversation.item.input_audio_transcription.started":
                    item_id = msg.get("item_id") or ""
                    self._transcription_start[item_id] = recv_at
                if mtype == "conversation.item.input_audio_transcription.completed":
                    text = str(msg.get("text") or msg.get("transcript") or "").strip()
                    item_id = msg.get("item_id") or ""
                    t0 = self._transcription_start.pop(item_id, None)
                    elapsed = f"{recv_at - t0:.2f}s" if t0 else "?"
                    print(f"[session {self.id[:8]}] transcription item={item_id} elapsed={elapsed} text={text!r}", flush=True)
                    if text:
                        self._record_transcript("user", text, now_iso())
                if mtype == "response.output_audio.started":
                    self._response_start = recv_at
                if mtype == "response.output_audio.done":
                    t0 = self._response_start
                    elapsed = f"{recv_at - t0:.2f}s" if t0 else "?"
                    print(f"[session {self.id[:8]}] response.audio.done elapsed={elapsed}", flush=True)
                    self._response_start = None
                # 只在文本片段完成时记入面试官转写，避免将流式增量重复保存；音频块仍只推给浏览器播放。
                if mtype == "response.output_text.done":
                    text = str(msg.get("text") or (msg.get("delta") or {}).get("text") or "").strip()
                    if text:
                        self._record_transcript("assistant", text, now_iso())
                if mtype == "response.done":
                    self._add_usage(msg.get("usage") or {})
                if mtype in ("session.closed", "error"):
                    if mtype == "error":
                        self.close_reason = self.close_reason or "upstream_error"
                        self.archive.update_metadata(status="failed", last_error=str(msg.get("message") or msg))
                    break
        except Exception as exc:
            if not self.closed.is_set():
                self.close_reason = self.close_reason or "upstream_error"
                self.archive.update_metadata(status="failed", last_error=str(exc))
                self.emit("local.error", {"message": str(exc)})
        finally:
            self._mark_closed()
            self.ready.set()
            if self.client:
                self.client.close()
            duration = round(time.time() - self.started_at, 1)
            reason = self.close_reason or "upstream"
            self.archive.update_metadata(
                status="failed" if reason == "upstream_error" else "completed",
                ended_at=now_iso(),
                close_reason=reason,
                duration_seconds=duration,
                usage=self.usage,
                turn_count=len(self.transcript_snapshot()),
            )
            print(f"[session {self.id}] closed reason={reason} duration={duration}s usage={self.usage}", flush=True)
            # 先移出活动集合并放入短暂的终态事件缓存，再通知 SSE 消费者。
            if self._on_finished:
                self._on_finished(self)
            self.emit("local.closed", {"reason": reason, "duration": duration, "usage": self.usage})

    def _start_minute_scoring(self):
        if self._minute_thread is None and not self.closed.is_set():
            self._minute_thread = threading.Thread(
                target=self._score_minutes, args=(monotonic(),), daemon=True,
            )
            self._minute_thread.start()

    def _score_minutes(self, started_at):
        interval = MINUTE_SCORE_INTERVAL_SECONDS
        tick = 1
        last_answer_count = 0
        while True:
            elapsed_seconds = tick * interval
            delay = started_at + elapsed_seconds - monotonic()
            if self.closed.wait(max(0, delay)):
                return
            transcript = self.transcript_snapshot()
            if self.closed.is_set():
                return
            answer_count = sum(turn["role"] == "user" for turn in transcript)
            if answer_count == last_answer_count:
                result = InterviewMinuteScore(elapsed_seconds=elapsed_seconds, status="insufficient_evidence")
            else:
                result = score_snapshot(self.config, transcript, elapsed_seconds)
                if result.status == "scored":
                    last_answer_count = answer_count

            # 与关闭动作串行，避免结束事件后发布迟到的评分。
            with self._minute_score_lock:
                if self.closed.is_set():
                    return
                try:
                    self.archive.append_jsonl("minute_scores.jsonl", result)
                except OSError:
                    logging.getLogger(__name__).exception("写入分钟评分失败")
                self.emit("local.minute_score", result.model_dump(mode="json"))
            tick = max(tick + 1, int((monotonic() - started_at) // interval) + 1)

    def _mark_closed(self):
        with self._minute_score_lock:
            self.closed.set()

    def _add_usage(self, usage, prefix=""):
        # 上游用量对象可能嵌套多层；压平成点分路径后累加，便于多轮响应统一归档。
        for key, value in usage.items():
            name = prefix + key
            if isinstance(value, dict):
                self._add_usage(value, name + ".")
            elif isinstance(value, (int, float)) and not isinstance(value, bool):
                self.usage[name] = self.usage.get(name, 0) + value

    def _watch(self):
        """服务端超时兜底：客户端失联、长时间无音频或通话超时均主动结束。"""
        self.ready.wait()
        while not self.closed.wait(1):
            now = time.time()
            if now - self.started_at > MAX_CALL_SECONDS + MAX_CALL_GRACE_SECONDS:
                reason = "max_duration"
            elif not self.muted and now - self.last_audio_at > AUDIO_IDLE_SECONDS:
                reason = "audio_idle"
            else:
                continue
            self.emit("local.warning", {"message": f"服务端强制结束会话：{reason}"})
            self.close(reason)
            return

    def _wait_ready(self):
        self.ready.wait(timeout=30)

    def send_audio(self, audio_b64):
        """向上游追加一帧 Base64 PCM 音频，并刷新最近音频时间。"""
        self._wait_ready()
        if not self.client:
            raise WebSocketError("session not connected")
        self.client.append_audio(audio_b64)
        self.last_audio_at = time.time()

    def send_audio_bytes(self, audio):
        """向上游追加一帧二进制 PCM 音频，并刷新最近音频时间。"""
        self._wait_ready()
        if not self.client:
            raise WebSocketError("session not connected")
        self.client.append_audio_bytes(audio)
        self.last_audio_at = time.time()

    def set_muted(self, muted):
        """切换上行静音状态，停止发送音频帧并通知上游，不持续上传静音帧。"""
        self._wait_ready()
        if not self.client:
            raise WebSocketError("session not connected")
        self.client.set_muted(muted)
        self.muted = muted
        # 静音期间不会上传音频；切换状态时刷新计时，避免解除静音后立刻触发空闲超时。
        self.last_audio_at = time.time()

    def speak(self, text):
        """直接请求上游 TTS 播报固定文本，不触发模型生成回答。"""
        self._wait_ready()
        if not self.client:
            raise WebSocketError("session not connected")
        self.client.speak(text)
        self._record_transcript("assistant", text)

    def commit_audio(self):
        self._wait_ready()
        if not self.client:
            raise WebSocketError("session not connected")
        self.client.commit_audio()

    def send_text(self, text):
        self._wait_ready()
        if not self.client:
            raise WebSocketError("session not connected")
        self.client.send_text(text)

    def close(self, reason="client"):
        if self.closed.is_set():
            return
        self.close_reason = self.close_reason or reason
        self._wait_ready()
        if self.client:
            try:
                self.client.close_session()
            except (WebSocketError, OSError):
                pass
        self._mark_closed()


