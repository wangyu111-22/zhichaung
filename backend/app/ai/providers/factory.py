from app.ai.providers.base import BaseLLMProvider
from app.ai.providers.mock import MockLLMProvider
from app.ai.providers.xfyun_spark import XfyunSparkHTTPProvider
from app.core.config import settings


def create_llm_provider() -> BaseLLMProvider:
    provider = settings.llm_provider.strip().lower()
    if provider in {"xfyun", "xfyun_spark", "spark"}:
        return XfyunSparkHTTPProvider(
            api_password=settings.xfyun_spark_api_password.get_secret_value(),
            endpoint=settings.xfyun_spark_endpoint,
            model=settings.xfyun_spark_model,
            timeout_seconds=settings.xfyun_spark_timeout_seconds,
        )
    return MockLLMProvider()

