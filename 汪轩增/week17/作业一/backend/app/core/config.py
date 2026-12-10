"""配置层：集中管理 API Key、模型地址、阈值等运行参数。

优先级：系统环境变量 > 项目根目录 .env 文件 > 代码默认值。
"""

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


# config.py 位于 作业一/backend/app/core/，向上 3 级即项目根目录（作业一/）。
PROJECT_ROOT = Path(__file__).resolve().parents[3]


def load_env_file() -> None:
    """读取项目根目录的 .env；已存在的系统环境变量保持优先。"""
    env_path = PROJECT_ROOT / ".env"
    if not env_path.exists():
        return

    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", maxsplit=1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value


load_env_file()


@dataclass(frozen=True)
class Settings:
    """应用运行配置。"""

    dashscope_api_key: str
    jev_url: str
    jev_model: str
    chat_model: str
    chat_base_url: str
    shopping_threshold: float
    max_history_messages: int
    request_timeout: int


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """返回全局唯一的配置实例。"""
    return Settings(
        # 阿里云百炼 API Key，请在项目根目录 .env 中填写。
        dashscope_api_key=os.getenv("DASHSCOPE_API_KEY", ""),
        jev_url=os.getenv(
            "JEV_URL",
            "https://cn-beijing.maas.qianwenaiapi.com"
            "/compatible-mode/v1/systemone",
        ),
        jev_model=os.getenv("JEV_MODEL", "decision-model-preview"),
        # 对话 Agent 使用的模型（DashScope OpenAI 兼容接口）。
        chat_model=os.getenv("CHAT_MODEL", "qwen-plus"),
        chat_base_url=os.getenv(
            "CHAT_BASE_URL",
            "https://dashscope.aliyuncs.com/compatible-mode/v1",
        ),
        # Jev 判断“购物相关”的概率低于该阈值时回答“不知道”。
        shopping_threshold=float(os.getenv("SHOPPING_THRESHOLD", "0.5")),
        max_history_messages=int(os.getenv("MAX_HISTORY_MESSAGES", "8")),
        request_timeout=int(os.getenv("REQUEST_TIMEOUT", "30")),
    )
