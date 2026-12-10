"""运行配置：jev 决策模型（千问AI平台）与回复模型（DeepSeek）的参数。

密钥只从环境变量读取，支持项目根目录下的 .env（不读取命令行明文 key）。
优先级：已存在的环境变量 > .env 文件。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"

# 官方文档里出现过三个不同的接入域名，按顺序探测
JEV_CANDIDATE_BASES = (
    "https://cn-beijing.maas.qianwenaiapi.com",
    "https://maas.qianwenaiapi.com",
    "https://trial.cn-beijing.maas.aliyuncs.com",
)
JEV_ENDPOINT_PATH = "/compatible-mode/v1/systemone"


def load_dotenv(path: Path) -> None:
    """极简 .env 解析：KEY=VALUE，忽略空行与 # 注释，不覆盖已有环境变量。"""

    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'\"")
        if key and key not in os.environ:
            os.environ[key] = value


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True)
class Settings:
    # jev：只做判别，不生成文本
    jev_base_url: str = ""
    jev_model: str = "decision-model"
    jev_timeout: float = 20.0
    jev_retries: int = 2
    # 购物相关性阈值：低于该值判定为「与购物无关」
    shop_threshold: float = 0.5
    # 类目置信度阈值：低于该值不硬路由，先澄清
    category_threshold: float = 0.55

    # 回复生成：OpenAI 兼容接口
    llm_base_url: str = "https://api.deepseek.com"
    llm_model: str = "deepseek-flash"
    llm_timeout: float = 60.0
    llm_temperature: float = 0.3

    max_tool_rounds: int = 3
    max_history_messages: int = 6
    max_reply_chars: int = 1500
    # 强制使用关键词规则，用于没有 jev key 时联调
    mock_router: bool = False

    @property
    def jev_key(self) -> str:
        return os.getenv("DASHSCOPE_API_KEY", "").strip()

    @property
    def jev_configured(self) -> bool:
        return bool(self.jev_key) and not self.mock_router

    @property
    def llm_key(self) -> str:
        return (
            os.getenv("DEEPSEEK_API_KEY", "").strip()
            or os.getenv("OPENAI_API_KEY", "").strip()
        )

    @property
    def llm_configured(self) -> bool:
        return bool(self.llm_key)

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            jev_base_url=os.getenv("JEV_BASE_URL", "").strip(),
            jev_model=os.getenv("JEV_MODEL", cls.jev_model).strip(),
            jev_timeout=_env_float("JEV_TIMEOUT", cls.jev_timeout),
            jev_retries=_env_int("JEV_RETRIES", cls.jev_retries),
            shop_threshold=_env_float("JEV_SHOP_THRESHOLD", cls.shop_threshold),
            category_threshold=_env_float(
                "JEV_CATEGORY_THRESHOLD", cls.category_threshold
            ),
            llm_base_url=os.getenv("DEEPSEEK_BASE_URL", cls.llm_base_url).strip(),
            llm_model=os.getenv("DEEPSEEK_MODEL", cls.llm_model).strip(),
            llm_timeout=_env_float("LLM_TIMEOUT", cls.llm_timeout),
            llm_temperature=_env_float("LLM_TEMPERATURE", cls.llm_temperature),
            max_tool_rounds=_env_int("AGENT_MAX_TOOL_ROUNDS", cls.max_tool_rounds),
            max_history_messages=_env_int(
                "AGENT_MAX_HISTORY", cls.max_history_messages
            ),
            max_reply_chars=_env_int("AGENT_MAX_REPLY_CHARS", cls.max_reply_chars),
            mock_router=os.getenv("MOCK_ROUTER", "").strip().lower()
            in {"1", "true", "yes", "on"},
        )


load_dotenv(PROJECT_ROOT / ".env")
settings = Settings.from_env()
