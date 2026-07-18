from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.ai.providers.base import BaseLLMProvider


class XfyunSparkProviderError(RuntimeError):
    """Raised when Spark rejects a request or returns an invalid response."""


class XfyunSparkHTTPProvider(BaseLLMProvider):
    def __init__(
        self,
        api_password: str,
        endpoint: str,
        model: str = "lite",
        timeout_seconds: int = 60,
    ) -> None:
        if not api_password:
            raise ValueError("XFYUN_SPARK_API_PASSWORD is required")
        self._api_password = api_password
        self.endpoint = endpoint
        self.model = model
        self.timeout_seconds = timeout_seconds

    def chat(self, messages: list[dict[str, str]]) -> str:
        payload = json.dumps(
            {
                "model": self.model,
                "messages": messages,
                "stream": False,
                "temperature": 0.35,
                "max_tokens": 4096,
            },
            ensure_ascii=False,
        ).encode("utf-8")
        request = Request(
            self.endpoint,
            data=payload,
            method="POST",
            headers={
                "Authorization": f"Bearer {self._api_password}",
                "Content-Type": "application/json",
            },
        )
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                data = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            raise XfyunSparkProviderError(f"Spark HTTP request failed: {exc.code}") from exc
        except URLError as exc:
            raise XfyunSparkProviderError("Spark endpoint is unreachable") from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise XfyunSparkProviderError("Spark returned an invalid JSON response") from exc

        if data.get("code") not in (None, 0):
            code = data.get("code")
            message = data.get("message", "unknown")
            raise XfyunSparkProviderError(
                f"Spark request failed with code {code}: {message}"
            )
        try:
            return str(data["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError) as exc:
            raise XfyunSparkProviderError(
                "Spark response did not contain assistant content"
            ) from exc
