"""配置加载模块：优先读取当前目录 .env，其次回退读取 jev模型/.env。"""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
FALLBACK_ENV_PATH = BASE_DIR.parent.parent / "jev模型" / ".env"


def load_project_env() -> None:
    """加载环境变量，系统已有环境变量优先。"""
    local_env = BASE_DIR / ".env"
    if local_env.exists():
        load_dotenv(local_env, override=False)
    if FALLBACK_ENV_PATH.exists():
        load_dotenv(FALLBACK_ENV_PATH, override=False)


load_project_env()

JEV_URL = os.getenv(
    "JEV_URL",
    "https://cn-beijing.maas.qianwenaiapi.com/compatible-mode/v1/systemone",
)
JEV_MODEL = os.getenv("JEV_MODEL", "decision-model")
JEV_TIMEOUT_SECONDS = int(os.getenv("JEV_TIMEOUT_SECONDS", "30"))
SHOPPING_THRESHOLD = float(os.getenv("SHOPPING_THRESHOLD", "0.5"))

CATEGORY_LABELS = {
    "pre_sale": "售前",
    "after_sale": "售后",
    "logistics": "物流",
    "return_exchange": "退换货",
    "other": "非购物/其他",
}


def get_dashscope_api_key() -> str:
    api_key = os.getenv("DASHSCOPE_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "未配置 DASHSCOPE_API_KEY，请在当前目录 .env 或 jev模型/.env 中设置。"
        )
    return api_key


def get_chat_model_config() -> dict:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "未配置 OPENAI_API_KEY，请在当前目录 .env 或 jev模型/.env 中设置。"
        )
    return {
        "model": os.getenv("OPENAI_MODEL", "qwen-plus").strip(),
        "api_key": api_key,
        "base_url": os.getenv("OPENAI_BASE_URL", "").strip() or None,
    }
