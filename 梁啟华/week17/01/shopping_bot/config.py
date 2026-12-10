"""运行配置，全部从环境变量或项目根目录的 .env 读取。"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class ConfigError(RuntimeError):
    """缺少必要配置时抛出。"""


class Settings(BaseSettings):
    """Jev 与 Qwen 共用一个 DashScope API Key。"""

    app_name: str = "Jev 购物对话机器人"
    app_version: str = "1.0.0"
    log_level: str = "INFO"

    dashscope_api_key: SecretStr = SecretStr("")

    # Jev 决策模型
    jev_base_url: str = "https://maas.qianwenaiapi.com"
    jev_model: str = "decision-model"
    jev_timeout_seconds: float = Field(default=15.0, gt=0)

    # 购物意图判定阈值：noul 返回的是“是”的概率
    shopping_threshold: float = Field(default=0.5, ge=0.0, le=1.0)

    # Qwen 文本模型（OpenAI 兼容接口）
    qwen_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    qwen_model: str = "qwen-plus"
    llm_temperature: float = Field(default=0.4, ge=0.0, le=2.0)
    llm_max_tokens: int = Field(default=500, gt=0)
    llm_timeout_seconds: float = Field(default=30.0, gt=0)

    cors_origins: str = "http://localhost:8017,http://127.0.0.1:8017"

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @property
    def api_key(self) -> str:
        return self.dashscope_api_key.get_secret_value().strip()

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def jev_endpoint(self) -> str:
        base = self.jev_base_url.rstrip("/")
        if base.endswith("/systemone"):
            return base
        return f"{base}/compatible-mode/v1/systemone"


@lru_cache
def get_settings() -> Settings:
    return Settings()
