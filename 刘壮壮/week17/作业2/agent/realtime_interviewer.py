"""管理单场实时语音会话、上游连接、前端事件队列与完整转写。"""
import queue
import threading
import time
from typing import Protocol

from agent.base.jev_client import JEVClient
from agent.live_interview_scoring import score_live_snapshot
from agent.realtime_interviewer_prompt import DEFAULT_INSTRUCTIONS
from models import DuplexSessionConfig, InterviewTranscriptEntry, LiveScoreSnapshot, SessionEvent

from config import (
    AUDIO_IDLE_SECONDS,
    JEV_MODEL,
    JEV_URL,
    LIVE_SCORE_ENABLED,
    LIVE_SCORE_INTERVAL_SECONDS,
    LIVE_SCORE_TIMEOUT_SECONDS,
    MAX_CALL_GRACE_SECONDS,
    MAX_CALL_SECONDS,
    jev_api_key,
)
from api.doubao import DoubaoSeeduplexClient, WebSocketError
from utils.time import now_iso


class TranscriptArchive(Protocol):
    """Minimal persistence contract required by one live interviewer session."""

    id: str

    def update_metadata(self, **updates): ...

    def write_transcript(self, transcript): ...

    def append_jsonl(self, name: str, value, model_type=None) -> None: ...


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
        """在会话已登记到 SessionState 后启动上游接收、超时监控与定时实时打分线程。"""
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        threading.Thread(target=self._watch, daemon=True).start()
        if LIVE_SCORE_ENABLED:
            threading.Thread(target=self._score_loop, daemon=True).start()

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
            self.closed.set()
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

    def _score_loop(self):
        """面试进行期间按固定周期（默认 1 分钟）执行轻量 JEV 实时打分并经 SSE 推送。"""
        self.ready.wait()
        if self.closed.is_set():
            return

        interval = LIVE_SCORE_INTERVAL_SECONDS
        round_index = 0
        last_scored_turn_count = 0
        last_overall_score = None
        client = JEVClient(url=JEV_URL, model=JEV_MODEL, timeout=LIVE_SCORE_TIMEOUT_SECONDS)

        while not self.closed.wait(interval):
            round_index += 1
            elapsed_seconds = max(1, int(round(time.time() - self.started_at)))
            transcript = self.transcript_snapshot()
            turn_count = len(transcript)
            user_turn_count = sum(1 for item in transcript if item.get("role") == "user")

            if user_turn_count == 0 or turn_count <= last_scored_turn_count:
                reason = "候选人尚未发言，等待下一分钟打分" if user_turn_count == 0 else "本分钟无新增对话，跳过重复打分"
                skipped_snapshot = LiveScoreSnapshot(
                    round_index=round_index,
                    ts=now_iso(),
                    elapsed_seconds=elapsed_seconds,
                    turn_count=turn_count,
                    user_turn_count=user_turn_count,
                    available=False,
                    skipped=True,
                    error=reason,
                )
                print(
                    f"[session {self.id[:8]}] live_score round={round_index} skipped ({reason})",
                    flush=True,
                )
                if not self.closed.is_set():
                    self.emit("local.live_score", {
                        "snapshot": skipped_snapshot.model_dump(mode="json", exclude_unset=True),
                    })
                continue

            if not self.closed.is_set():
                self.emit("local.live_score_started", {
                    "round_index": round_index,
                    "elapsed_seconds": elapsed_seconds,
                    "turn_count": turn_count,
                })

            try:
                snapshot = score_live_snapshot(
                    client=client,
                    api_key=jev_api_key(),
                    round_index=round_index,
                    elapsed_seconds=elapsed_seconds,
                    job_description=self.config.topic,
                    candidate_resume=self.config.resume,
                    evaluation_criteria=self.config.evaluation_criteria,
                    transcript=transcript,
                    previous_overall_score=last_overall_score,
                )
            except Exception as exc:
                snapshot = LiveScoreSnapshot(
                    round_index=round_index,
                    ts=now_iso(),
                    elapsed_seconds=elapsed_seconds,
                    turn_count=turn_count,
                    user_turn_count=user_turn_count,
                    available=False,
                    error=f"实时打分异常：{exc}",
                )

            if snapshot.available and snapshot.overall_score is not None:
                last_scored_turn_count = turn_count
                last_overall_score = float(snapshot.overall_score)

            try:
                self.archive.append_jsonl("live_evaluations.jsonl", snapshot, LiveScoreSnapshot)
            except Exception as exc:
                print(f"[session {self.id[:8]}] failed to archive live_score: {exc}", flush=True)

            print(
                f"[session {self.id[:8]}] live_score round={round_index} "
                f"available={snapshot.available} score={snapshot.overall_score} delta={snapshot.delta}",
                flush=True,
            )

            if not self.closed.is_set():
                self.emit("local.live_score", {
                    "snapshot": snapshot.model_dump(mode="json", exclude_unset=True),
                })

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
        self.closed.set()


