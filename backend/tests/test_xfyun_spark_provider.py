import json

from app.ai.providers.xfyun_spark import XfyunSparkHTTPProvider


class _FakeResponse:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        return None

    def read(self) -> bytes:
        return json.dumps(
            {
                "code": 0,
                "message": "Success",
                "choices": [{"message": {"role": "assistant", "content": "连接成功"}}],
            },
            ensure_ascii=False,
        ).encode("utf-8")


def test_xfyun_spark_http_provider_uses_bearer_password(monkeypatch) -> None:
    captured = {}

    def fake_urlopen(request, timeout):
        captured["authorization"] = request.get_header("Authorization")
        captured["timeout"] = timeout
        return _FakeResponse()

    monkeypatch.setattr("app.ai.providers.xfyun_spark.urlopen", fake_urlopen)
    provider = XfyunSparkHTTPProvider(
        api_password="test-password",
        endpoint="https://spark.example/v1/chat/completions",
        model="lite",
        timeout_seconds=12,
    )

    result = provider.chat([{"role": "user", "content": "测试"}])

    assert result == "连接成功"
    assert captured["authorization"] == "Bearer test-password"
    assert captured["timeout"] == 12

