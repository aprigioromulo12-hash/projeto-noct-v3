from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    llama_server_url: str = "http://127.0.0.1:8080/v1/chat/completions"
    llama_model_name: str = "Qwen/Qwen2.5-1.5B-Instruct-GGUF:Q4_K_M"
    llama_timeout_seconds: float = 45.0

    noct_api_host: str = "0.0.0.0"
    noct_api_port: int = 8000
    noct_max_tool_iterations: int = 5

    tavily_api_key: str = ""
    brave_api_key: str = ""
    enable_ddg_fallback: bool = True

    noct_rag_dir: Path = Path("./knowledge_base")
    noct_cache_dir: Path = Path("./.noct_cache")
    noct_cache_ttl_seconds: int = 3600
    noct_head_timeout_seconds: float = 4.0


settings = Settings()
