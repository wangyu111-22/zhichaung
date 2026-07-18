from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = Field(default="智创Agent", alias="APP_NAME")
    app_env: str = Field(default="dev", alias="APP_ENV")
    api_prefix: str = Field(default="/api", alias="API_PREFIX")
    database_url: str = Field(default="sqlite:///./data/local/app.db", alias="DATABASE_URL")
    vector_store: str = Field(default="chroma", alias="VECTOR_STORE")
    vector_store_path: str = Field(default="./data/local/chroma", alias="VECTOR_STORE_PATH")
    storage_root: str = Field(default="./data/local/uploads", alias="STORAGE_ROOT")
    llm_provider: str = Field(default="mock", alias="LLM_PROVIDER")
    xfyun_spark_api_password: SecretStr = Field(
        default=SecretStr(""),
        alias="XFYUN_SPARK_API_PASSWORD",
    )
    xfyun_spark_endpoint: str = Field(
        default="https://spark-api-open.xf-yun.com/v1/chat/completions",
        alias="XFYUN_SPARK_ENDPOINT",
    )
    xfyun_spark_model: str = Field(default="lite", alias="XFYUN_SPARK_MODEL")
    xfyun_spark_timeout_seconds: int = Field(
        default=60,
        alias="XFYUN_SPARK_TIMEOUT_SECONDS",
    )
    xfyun_tts_app_id: str = Field(default="", alias="XFYUN_TTS_APP_ID")
    xfyun_tts_api_password: SecretStr = Field(
        default=SecretStr(""),
        alias="XFYUN_TTS_API_PASSWORD",
    )
    xfyun_tts_api_key: SecretStr = Field(
        default=SecretStr(""),
        alias="XFYUN_TTS_API_KEY",
    )
    xfyun_tts_api_secret: SecretStr = Field(
        default=SecretStr(""),
        alias="XFYUN_TTS_API_SECRET",
    )
    xfyun_tts_endpoint: str = Field(
        default="wss://tts-api.xfyun.cn/v2/tts",
        alias="XFYUN_TTS_ENDPOINT",
    )
    xfyun_tts_voice: str = Field(default="xiaoyan", alias="XFYUN_TTS_VOICE")
    xfyun_tts_timeout_seconds: int = Field(default=60, alias="XFYUN_TTS_TIMEOUT_SECONDS")
    agent_max_attempts: int = Field(default=2, alias="AGENT_MAX_ATTEMPTS", ge=1, le=4)
    agent_max_repair_rounds: int = Field(
        default=1,
        alias="AGENT_MAX_REPAIR_ROUNDS",
        ge=0,
        le=2,
    )
    embedding_provider: str = Field(default="mock", alias="EMBEDDING_PROVIDER")
    jwt_secret: str = Field(default="dev-secret", alias="JWT_SECRET")
    school_identity_shared_secret: str = Field(
        default="dev-school-identity-secret",
        alias="SCHOOL_IDENTITY_SHARED_SECRET",
    )
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
        "http://localhost:5175",
        "http://127.0.0.1:5175",
    ]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
