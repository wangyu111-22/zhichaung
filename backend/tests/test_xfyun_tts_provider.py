import base64
import json
from urllib.parse import parse_qs, urlparse

import pytest

from app.ai.providers.xfyun_tts import XfyunTTSError, XfyunTTSProvider


class FakeSocket:
    def __init__(self) -> None:
        self.sent: dict[str, object] | None = None
        self.closed = False
        self.frames = iter(
            [
                json.dumps(
                    {
                        "code": 0,
                        "data": {
                            "audio": base64.b64encode(b"ID3-first").decode(),
                            "status": 1,
                        },
                    }
                ),
                json.dumps(
                    {
                        "code": 0,
                        "data": {
                            "audio": base64.b64encode(b"-second").decode(),
                            "status": 2,
                        },
                    }
                ),
            ]
        )

    def send(self, payload: str) -> None:
        self.sent = json.loads(payload)

    def recv(self) -> str:
        return next(self.frames)

    def close(self) -> None:
        self.closed = True


def test_tts_provider_signs_request_and_assembles_streamed_mp3(monkeypatch) -> None:
    socket = FakeSocket()
    connection: dict[str, object] = {}

    def fake_connection(url: str, *, header: list[str], timeout: int) -> FakeSocket:
        connection.update(url=url, header=header, timeout=timeout)
        return socket

    monkeypatch.setattr("app.ai.providers.xfyun_tts.create_connection", fake_connection)
    provider = XfyunTTSProvider(
        app_id="test-app",
        api_key="test-key",
        api_secret="test-secret",
        voice="xiaoyan",
        timeout_seconds=12,
    )

    audio = provider.synthesize_mp3("这是一个测试。")

    assert audio == b"ID3-first-second"
    assert socket.closed is True
    assert connection["timeout"] == 12
    query = parse_qs(urlparse(str(connection["url"])).query)
    assert query["host"] == ["tts-api.xfyun.cn"]
    assert query["authorization"]
    assert socket.sent is not None
    assert socket.sent["common"] == {"app_id": "test-app"}
    assert socket.sent["business"]["aue"] == "lame"
    assert socket.sent["business"]["sfl"] == 1
    encoded = socket.sent["data"]["text"]
    assert base64.b64decode(encoded).decode("utf-8") == "这是一个测试。"


def test_tts_provider_supports_api_password_header() -> None:
    provider = XfyunTTSProvider(app_id="test-app", api_password="test-password")

    url, headers = provider._connection_parameters()

    assert url == "wss://tts-api.xfyun.cn/v2/tts"
    assert headers == ["x-api-key: test-password"]


def test_tts_provider_converts_invalid_audio_frame_to_provider_error(monkeypatch) -> None:
    socket = FakeSocket()
    socket.frames = iter(
        [json.dumps({"code": 0, "data": {"audio": "not-base64!", "status": 2}})]
    )
    monkeypatch.setattr(
        "app.ai.providers.xfyun_tts.create_connection",
        lambda *args, **kwargs: socket,
    )
    provider = XfyunTTSProvider(app_id="test-app", api_password="test-password")

    with pytest.raises(XfyunTTSError, match="invalid response"):
        provider.synthesize_mp3("非法音频帧测试")

    assert socket.closed is True
