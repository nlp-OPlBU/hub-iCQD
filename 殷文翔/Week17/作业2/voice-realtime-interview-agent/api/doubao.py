"""Doubao Seeduplex WebSocket transport and outbound protocol adapter."""
import base64
import json
import socket
import ssl
import struct
import threading
import uuid

from config import DEFAULT_VOICE, UPSTREAM_HOST, UPSTREAM_MODEL, UPSTREAM_PATH
from models import (
    ConversationItemCreateEvent,
    DuplexSessionConfig,
    DuplexSessionCreateEvent,
    InputAudioAppendEvent,
    InputAudioCommitEvent,
    InputAudioMuteEvent,
    InputTextContent,
    RealtimeAudioConfig,
    RealtimeAudioFormat,
    RealtimeAudioInput,
    RealtimeAudioOutput,
    RealtimeSessionConfig,
    ResponseCreateEvent,
    SessionCloseEvent,
    SpeechTextCommitEvent,
    UpstreamClientEvent,
    UserConversationMessage,
)


class WebSocketError(RuntimeError):
    pass


class MinimalWebSocketClient:
    """支持文本帧收发及 Ping/Pong 的最小 RFC6455 WSS 客户端。"""

    def __init__(self, host, path, headers=None, timeout=20):
        self.host = host
        self.path = path
        self.headers = headers or {}
        self.timeout = timeout
        self.sock = None
        self._lock = threading.Lock()
        self.response_headers = {}

    def connect(self):
        """建立 TLS 连接并发送 WebSocket Upgrade 握手，保存响应头供诊断使用。"""
        raw = socket.create_connection((self.host, 443), timeout=self.timeout)
        context = ssl.create_default_context()
        self.sock = context.wrap_socket(raw, server_hostname=self.host)
        self.sock.settimeout(self.timeout)

        key = base64.b64encode(bytes(16)).decode("ascii")
        lines = [
            f"GET {self.path} HTTP/1.1",
            f"Host: {self.host}",
            "Upgrade: websocket",
            "Connection: Upgrade",
            f"Sec-WebSocket-Key: {key}",
            "Sec-WebSocket-Version: 13",
        ]
        for name, value in self.headers.items():
            lines.append(f"{name}: {value}")
        self.sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode("ascii"))

        status, headers, _ = self._read_http_response()
        self.response_headers = headers
        status_parts = status.split(maxsplit=2)
        status_code = status_parts[1] if len(status_parts) > 1 else ""
        if status_code == "401":
            message = (
                "豆包实时语音鉴权失败（HTTP 401）。请到火山引擎豆包语音控制台，"
                "复制已开通 Seeduplex 的项目中启用的 API Key，更新 DOUBAO_API_KEY 后重启服务。"
            )
            logid = self.response_header("X-Tt-Logid")
            if logid.isascii() and logid.isalnum() and len(logid) <= 64:
                message += f" 请求编号 {logid}。"
            raise WebSocketError(message)
        if status_code != "101":
            raise WebSocketError(f"upstream handshake failed: {status}")
        # 握手成功后允许接收线程在正常静默期间持续等待。
        self.sock.settimeout(None)

    def response_header(self, name):
        for key, value in self.response_headers.items():
            if key.lower() == name.lower():
                return value
        return ""

    def _read_http_response(self):
        """读取 Upgrade 响应头；握手正文对本客户端没有用途。"""
        data = b""
        while b"\r\n\r\n" not in data:
            chunk = self.sock.recv(4096)
            if not chunk:
                break
            data += chunk
        head, _, _ = data.partition(b"\r\n\r\n")
        lines = head.decode("iso-8859-1", errors="replace").split("\r\n")
        headers = {}
        for line in lines[1:]:
            if ":" in line:
                key, value = line.split(":", 1)
                headers[key.strip()] = value.strip()
        return (lines[0] if lines else ""), headers, b""

    def send_json(self, payload):
        """将对象编码为紧凑 JSON，再按 WebSocket 文本帧发送。"""
        self.send_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))

    def send_text(self, text):
        """编码客户端文本帧；客户端帧按协议携带掩码。"""
        data = text.encode("utf-8")
        header = bytearray([0x81])
        # WebSocket 长度字段先存 7 位短长度；较长消息再附加 16 位或 64 位网络序长度。
        if len(data) < 126:
            header.append(0x80 | len(data))
        elif len(data) < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", len(data)))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", len(data)))
        mask = bytes(4)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        with self._lock:
            self.sock.sendall(bytes(header) + mask + masked)

    def recv_text(self):
        """循环读取帧，返回文本消息、响应 Ping，遇到 Close 时抛出连接错误。"""
        while True:
            first = self._recv_exact(2)
            opcode = first[0] & 0x0F
            length = first[1] & 0x7F
            # 扩展长度紧跟基础头；本客户端面向上游的完整文本消息，不重组分片帧。
            if length == 126:
                length = struct.unpack("!H", self._recv_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._recv_exact(8))[0]
            data = self._recv_exact(length)
            if opcode == 0x1:
                return data.decode("utf-8", errors="replace")
            if opcode == 0x8:
                raise WebSocketError("upstream closed")
            if opcode == 0x9:
                # Ping 是控制帧而非业务消息，立即回应 Pong 后继续等待读取。
                self._send_pong(data)

    def _send_pong(self, data):
        header = bytearray([0x8A, 0x80 | len(data)])
        mask = bytes(4)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        with self._lock:
            self.sock.sendall(bytes(header) + mask + masked)

    def _recv_exact(self, size):
        """持续读取指定字节数，处理 TCP 一次只返回部分数据的情况。"""
        buf = bytearray()
        while len(buf) < size:
            chunk = self.sock.recv(size - len(buf))
            if not chunk:
                raise WebSocketError("upstream socket closed")
            buf.extend(chunk)
        return bytes(buf)

    def close(self):
        if self.sock:
            try:
                self.sock.close()
            except OSError:
                pass


class DoubaoSeeduplexClient:
    """Translate interview actions to the Seeduplex WebSocket protocol."""

    def __init__(self, *, api_key: str, connect_id: str):
        self.transport = MinimalWebSocketClient(
            UPSTREAM_HOST,
            UPSTREAM_PATH,
            headers={"X-Api-Key": api_key, "X-Api-Connect-Id": connect_id},
        )

    def connect(self):
        self.transport.connect()

    def response_header(self, name):
        return self.transport.response_header(name)

    def receive_event(self):
        raw = self.transport.recv_text()
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {"type": "local.unparsed", "raw": raw}

    @staticmethod
    def session_create_event(config: DuplexSessionConfig, *, instructions: str):
        voice = config.voice or DEFAULT_VOICE
        speed = max(-50, min(100, config.speed))
        loudness = max(-50, min(100, config.loudness))
        session = RealtimeSessionConfig(
            model=UPSTREAM_MODEL,
            instructions=instructions,
            audio=RealtimeAudioConfig(
                input=RealtimeAudioInput(format=RealtimeAudioFormat(type="pcm", sample_rate=16000)),
                output=RealtimeAudioOutput(
                    format=RealtimeAudioFormat(type="ogg_opus", sample_rate=24000),
                    voice=voice,
                    speed=speed,
                    loudness=loudness,
                ),
            ),
        )
        dialog_id = str(config.dialog_id or "").strip()
        if dialog_id and not any(ch.isspace() for ch in dialog_id):
            session = session.model_copy(update={"id": dialog_id})
        return DuplexSessionCreateEvent(session=session)

    def send_event(self, event: UpstreamClientEvent):
        if not self.transport.sock:
            raise WebSocketError("session not connected")
        self.transport.send_json(event.model_dump(mode="json", exclude_none=True))

    def append_audio(self, audio_b64: str):
        self.send_event(InputAudioAppendEvent(audio=audio_b64, event_id=uuid.uuid4().hex))

    def append_audio_bytes(self, audio: bytes):
        """Encode one binary PCM frame for the upstream JSON protocol."""
        self.append_audio(base64.b64encode(audio).decode("ascii"))

    def commit_audio(self):
        self.send_event(InputAudioCommitEvent(event_id=uuid.uuid4().hex))

    def set_muted(self, muted: bool):
        event_type = "input_audio_mute.commit" if muted else "input_audio_unmute.commit"
        self.send_event(InputAudioMuteEvent(type=event_type, event_id=uuid.uuid4().hex))

    def speak(self, text: str):
        self.send_event(SpeechTextCommitEvent(text=text, event_id=uuid.uuid4().hex))

    def send_text(self, text: str):
        self.send_event(ConversationItemCreateEvent(
            item=UserConversationMessage(content=[InputTextContent(text=text)]),
            event_id=uuid.uuid4().hex,
        ))
        self.send_event(ResponseCreateEvent(event_id=uuid.uuid4().hex))

    def close_session(self):
        self.send_event(SessionCloseEvent(event_id=uuid.uuid4().hex))

    def close(self):
        self.transport.close()
