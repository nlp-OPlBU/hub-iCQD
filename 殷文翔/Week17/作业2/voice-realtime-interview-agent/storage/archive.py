"""将每次面试的输入、转写和评估报告归档到 DATA_DIR 下的独立目录。"""
import json
import os
import re
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Optional, Type, Union

from pydantic import BaseModel, ValidationError
from utils.time import now_iso

from models import (
    ArchivedEvaluationRecord,
    InterviewArchiveDetail,
    InterviewArchiveMetadata,
    InterviewArchiveSummary,
    InterviewPlan,
    InterviewEvaluationReport,
    InterviewTranscriptEntry,
)
from config import DATA_DIR


PROJECT_ROOT = Path(__file__).resolve().parent.parent
_configured_root = Path(DATA_DIR or "./data").expanduser()
ARCHIVE_ROOT = _configured_root if _configured_root.is_absolute() else PROJECT_ROOT / _configured_root
SESSION_ID_RE = re.compile(r"^[a-f0-9]{32}$")
_LOCKS = {}
_LOCKS_GUARD = threading.Lock()


def new_session_id():
    """生成 32 位十六进制会话 ID，便于校验归档路径。"""
    return uuid.uuid4().hex


def _lock_for(key):
    """为同一份归档复用线程锁，避免并发读写覆盖文件。"""
    with _LOCKS_GUARD:
        # 归档复合方法会在持锁时再调用写入方法，因此每场归档需要可重入锁。
        return _LOCKS.setdefault(key, threading.RLock())


def _jsonable(value):
    """递归将 Pydantic 模型和容器转换为可写入 JSON 的原生值。"""
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json", exclude_unset=True)
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


class SessionArchive:
    """单场面试的文件归档封装；所有文件名均限制在本场归档目录内。"""

    def __init__(self, session_id):
        session_id = str(session_id or "")
        if not SESSION_ID_RE.fullmatch(session_id):
            raise ValueError("invalid session id")
        self.id = session_id
        self.path = ARCHIVE_ROOT / session_id
        self._lock = _lock_for(session_id)

    @contextmanager
    def exclusive(self):
        """串行执行同一场面试的复合归档操作，例如“检查报告并生成一次”。"""
        with self._lock:
            yield

    @classmethod
    def create(cls, session_id=None, metadata=None):
        """创建归档目录，并在首次创建时写入基础元数据。"""
        archive = cls(session_id or new_session_id())
        archive.path.mkdir(parents=True, exist_ok=True)
        if not (archive.path / "metadata.json").exists():
            metadata_values = _jsonable(metadata or {})
            record = InterviewArchiveMetadata.model_validate({
                "session_id": archive.id,
                "created_at": now_iso(),
                "updated_at": now_iso(),
                "status": "preparing",
                **metadata_values,
            })
            archive.write_json("metadata.json", record)
        return archive

    def exists(self):
        return self.path.is_dir() and (self.path / "metadata.json").is_file()

    def _safe_name(self, name):
        """拒绝路径片段和隐藏文件名，防止归档文件操作越出目标目录。"""
        name = str(name or "")
        if not name or name in (".", "..") or Path(name).name != name or name.startswith("."):
            raise ValueError("invalid archive filename")
        return name

    def write_bytes(self, name, content):
        name = self._safe_name(name)
        self.path.mkdir(parents=True, exist_ok=True)
        with self._lock:
            target = self.path / name
            temp = self.path / f".{name}.{threading.get_ident()}.tmp"
            temp.write_bytes(content)
            # 先写临时文件再原子替换，避免读取到只写了一半的归档内容。
            os.replace(temp, target)

    def write_text(self, name, value):
        self.write_bytes(name, str(value or "").encode("utf-8"))

    def write_json(self, name: str, value: Any) -> None:
        blob = json.dumps(_jsonable(value), ensure_ascii=False, indent=2, default=str).encode("utf-8")
        self.write_bytes(name, blob)

    def read_json(self, name: str, default: Any = None, model_type: Optional[Type[BaseModel]] = None) -> Any:
        name = self._safe_name(name)
        try:
            with (self.path / name).open("r", encoding="utf-8") as stream:
                value = json.load(stream)
            return model_type.model_validate(value) if model_type else value
        except (OSError, json.JSONDecodeError, ValidationError):
            return default

    def update_metadata(self, **updates: Any) -> dict[str, Any]:
        with self._lock:
            metadata = self.read_json("metadata.json", {}) or {}
            metadata.update(updates)
            metadata["session_id"] = self.id
            metadata.setdefault("created_at", now_iso())
            metadata["updated_at"] = now_iso()
            record = InterviewArchiveMetadata.model_validate(metadata)
            self.write_json("metadata.json", record)
            return record.model_dump(mode="json", exclude_unset=True)

    def write_transcript(self, transcript: list[Union[InterviewTranscriptEntry, dict[str, Any]]]) -> None:
        """同时保存结构化转写和便于人工查看的纯文本版本。"""
        with self._lock:
            entries = [InterviewTranscriptEntry.model_validate(item) for item in (transcript or [])]
            self.write_json("transcript.json", entries)
            metadata = self.read_json("metadata.json", {}) or {}
            is_coaching = metadata.get("session_mode") == "coaching"
            user_label = "学员" if is_coaching else "候选人"
            assistant_label = "面试老师" if is_coaching else "面试官"
            lines = []
            for item in entries:
                speaker = user_label if item.role == "user" else assistant_label
                stamp = f"[{item.ts}] " if item.ts else ""
                lines.append(f"{stamp}[{speaker}] {item.text}")
            self.write_text("transcript.txt", "\n".join(lines) + ("\n" if lines else ""))
            self.update_metadata(turn_count=len(entries))

    def append_jsonl(self, name: str, value: Any, model_type: Optional[Type[BaseModel]] = None) -> None:
        name = self._safe_name(name)
        self.path.mkdir(parents=True, exist_ok=True)
        record = model_type.model_validate(value) if model_type else value
        line = json.dumps(_jsonable(record), ensure_ascii=False, default=str) + "\n"
        with self._lock:
            with (self.path / name).open("a", encoding="utf-8") as stream:
                stream.write(line)

    def read_jsonl(self, name: str, model_type: Optional[Type[BaseModel]] = None) -> list[Any]:
        name = self._safe_name(name)
        path = self.path / name
        if not path.is_file():
            return []
        output = []
        with path.open("r", encoding="utf-8", errors="replace") as stream:
            for line in stream:
                try:
                    record = json.loads(line)
                    if model_type:
                        record = model_type.model_validate(record).model_dump(mode="json", exclude_unset=True)
                    output.append(record)
                except (json.JSONDecodeError, ValidationError):
                    continue
        return output

    def list_files(self):
        if not self.path.is_dir():
            return []
        return sorted(path.name for path in self.path.iterdir() if path.is_file() and not path.name.startswith("."))

    def read_file(self, name):
        name = self._safe_name(name)
        target = self.path / name
        if not target.is_file() or target.resolve().parent != self.path.resolve():
            raise FileNotFoundError(name)
        return target.read_bytes()

    def read_text(self, name, default=""):
        """读取归档文本；文件缺失时返回默认值，供恢复评估输入使用。"""
        try:
            return self.read_file(name).decode("utf-8")
        except FileNotFoundError:
            return default

    def detail(self) -> dict[str, Any]:
        """组装历史详情接口需要的归档元数据、转写、报告与文件列表。"""
        if not self.exists():
            raise FileNotFoundError(self.id)
        detail = InterviewArchiveDetail.model_validate({
            "metadata": self.read_json("metadata.json", {}) or {},
            "plan": self.read_json("plan.json", model_type=InterviewPlan),
            "transcript": self.read_json("transcript.json", []) or [],
            "live_evaluations": self.read_jsonl("live_evaluations.jsonl", ArchivedEvaluationRecord),
            "report": self.read_json("report.json", model_type=InterviewEvaluationReport),
            "files": self.list_files(),
        })
        return detail.model_dump(mode="json", exclude_unset=True)


def list_archives(limit: int = 100) -> list[dict[str, Any]]:
    """列出最近更新的面试归档；忽略命名无效或元数据损坏的目录。"""
    if not ARCHIVE_ROOT.is_dir():
        return []
    items = []
    for path in ARCHIVE_ROOT.iterdir():
        if not path.is_dir() or not SESSION_ID_RE.fullmatch(path.name):
            continue
        try:
            with (path / "metadata.json").open("r", encoding="utf-8") as stream:
                metadata = InterviewArchiveMetadata.model_validate(json.load(stream))
        except (OSError, json.JSONDecodeError, ValidationError):
            continue
        files = sorted(p.name for p in path.iterdir() if p.is_file() and not p.name.startswith("."))
        summary = InterviewArchiveSummary.model_validate({
            **metadata.model_dump(mode="json", exclude_unset=True),
            "files": files,
        })
        items.append(summary.model_dump(mode="json", exclude_unset=True))
    items.sort(key=lambda item: item.get("updated_at") or item.get("created_at") or "", reverse=True)
    return items[:max(1, min(int(limit), 500))]
