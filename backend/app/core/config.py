from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field


class Settings(BaseModel):
    app_name: str = Field(default="Intelligent Data Analysis System")
    app_version: str = Field(default="0.3.0")
    api_prefix: str = Field(default="/api")
    sqlite_path: str = Field(default=str(Path("backend") / "data" / "app.db"))
    qwen_base_url: str = Field(default="https://dashscope.aliyuncs.com/compatible-mode/v1")
    qwen_api_key_env: str = Field(default="DASHSCOPE_API_KEY")
    qwen_model: str = Field(default="qwen3-max")
    qwen_temperature: float = Field(default=0.0)
    default_top_k: int = Field(default=10)
    max_rows: int = Field(default=50)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
