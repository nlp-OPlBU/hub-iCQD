"""读取运行配置，并集中维护服务端使用的环境变量与默认值。"""
import os
from pathlib import Path


def load_env_file(path=".env"):
    """解析简化版 .env；进程环境变量会在 _setting 中拥有更高优先级。"""
    values = {}
    env_path = Path(path)
    if not env_path.exists():
        return values
    for line in env_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


ENV = load_env_file(Path(__file__).resolve().parent / ".env")


def _setting(name, default=""):
    """按“进程环境变量、.env、默认值”的顺序读取单项配置。"""
    return os.getenv(name) or ENV.get(name, default)


def _bool_setting(name, default=True):
    """读取布尔型配置。"""
    raw = _setting(name, "true" if default else "false").strip().lower()
    if raw in ("1", "true", "yes", "on"):
        return True
    if raw in ("0", "false", "no", "off"):
        return False
    return default


UPSTREAM_HOST = _setting("UPSTREAM_HOST")
UPSTREAM_PATH = _setting("UPSTREAM_PATH")
UPSTREAM_MODEL = _setting("UPSTREAM_MODEL")
DEFAULT_VOICE = _setting("DEFAULT_VOICE")
JEV_URL = _setting("JEV_URL")
JEV_MODEL = _setting("JEV_MODEL")
DATA_DIR = _setting("DATA_DIR")
ENV_KEY_NAMES = ("DOUBAO_API_KEY", "SEEDUPLEX_API_KEY", "ARK_API_KEY", "VOLC_API_KEY")

# 浏览器异常退出或未正常结束通话时，由服务端超时规则兜底释放上游会话。
MAX_CALL_SECONDS = int(_setting("MAX_CALL_SECONDS", str(20 * 60)))
MAX_CALL_GRACE_SECONDS = int(_setting("MAX_CALL_GRACE_SECONDS", "30"))
AUDIO_IDLE_SECONDS = int(_setting("AUDIO_IDLE_SECONDS", "10"))

# 面试期间定时实时打分配置（默认每 60 秒打分一次）
LIVE_SCORE_ENABLED = _bool_setting("LIVE_SCORE_ENABLED", True)
LIVE_SCORE_INTERVAL_SECONDS = max(5, int(_setting("LIVE_SCORE_INTERVAL_SECONDS", "60")))
LIVE_SCORE_TIMEOUT_SECONDS = max(3, int(_setting("LIVE_SCORE_TIMEOUT_SECONDS", "15")))

# 面试结束后建议 Agent 配置
POST_ADVICE_ENABLED = _bool_setting("POST_ADVICE_ENABLED", True)

OPENAI_BASE_URL_KEY = "OPENAI_BASE_URL"
OPENAI_MODEL_KEY = "OPENAI_MODEL"
ADVICE_MODEL_KEY = "ADVICE_MODEL"


def env_api_key():
    """读取语音服务密钥，兼容项目支持的多个环境变量名称。"""
    for name in ENV_KEY_NAMES:
        value = os.getenv(name) or ENV.get(name, "")
        if value:
            return value
    return ""


def openai_env():
    """返回面试准备阶段调用题目生成模型所需的配置。"""
    api_key = _setting("OPENAI_API_KEY")
    base_url = _setting(OPENAI_BASE_URL_KEY)
    model = _setting(OPENAI_MODEL_KEY, "gpt-4o")
    return api_key, base_url, model


def advice_openai_env():
    """返回面试结束后建议 Agent 所需的模型配置；未单独指定 ADVICE_MODEL 时回退 OPENAI_MODEL。"""
    api_key, base_url, default_model = openai_env()
    model = _setting(ADVICE_MODEL_KEY) or default_model
    return api_key, base_url, model


def jev_api_key():
    """返回面试结束后 JEV 评估使用的 DashScope 密钥。"""
    return _setting("DASHSCOPE_API_KEY")
