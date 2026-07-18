from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
from datetime import UTC, datetime
from email.utils import format_datetime
from urllib.parse import urlencode, urlparse

from websocket import WebSocketException, WebSocketTimeoutException, create_connection


class XfyunTTSError(RuntimeError):
    """Raised when iFLYTEK TTS rejects or cannot complete synthesis."""


class XfyunTTSProvider:
    def __init__(
        self,
        *,
        app_id: str,
        api_password: str = "",
        api_key: str = "",
        api_secret: str = "",
        endpoint: str = "wss://tts-api.xfyun.cn/v2/tts",
        voice: str = "xiaoyan",
        timeout_seconds: int = 60,
    ) -> None:
        if not app_id.strip():
            raise ValueError("XFYUN_TTS_APP_ID is required")
        if not api_password.strip() and not (api_key.strip() and api_secret.strip()):
            raise ValueError(
                "XFYUN_TTS_API_PASSWORD or XFYUN_TTS_API_KEY/API_SECRET is required"
            )
        self.app_id = app_id.strip()
        self.api_password = api_password.strip()
        self.api_key = api_key.strip()
        self.api_secret = api_secret.strip()
        self.endpoint = endpoint
        self.voice = voice
        self.timeout_seconds = timeout_seconds

    def synthesize_mp3(self, text: str) -> bytes:
        normalized = " ".join(text.split()).strip()
        if not normalized:
            raise ValueError("TTS text cannot be empty")
        encoded_text = normalized.encode("utf-8")
        if len(encoded_text) >= 8000:
            encoded_text = encoded_text[:7900]
            normalized = encoded_text.decode("utf-8", errors="ignore")

        url, headers = self._connection_parameters()
        try:
            socket = create_connection(url, header=headers, timeout=self.timeout_seconds)
        except Exception as exc:
            raise XfyunTTSError("iFLYTEK TTS connection failed") from exc

        request = {
            "common": {"app_id": self.app_id},
            "business": {
                "aue": "lame",
                "sfl": 1,
                "auf": "audio/L16;rate=16000",
                "vcn": self.voice,
                "tte": "utf8",
                "speed": 50,
                "volume": 60,
                "pitch": 50,
            },
            "data": {
                "status": 2,
                "text": base64.b64encode(normalized.encode("utf-8")).decode("ascii"),
            },
        }
        chunks: list[bytes] = []
        try:
            socket.send(json.dumps(request, ensure_ascii=False))
            while True:
                response = json.loads(socket.recv())
                if not isinstance(response, dict):
                    raise ValueError("response root must be an object")
                code = int(response.get("code", -1))
                if code != 0:
                    message = str(response.get("message", "unknown error"))
                    raise XfyunTTSError(f"iFLYTEK TTS rejected request ({code}): {message}")
                data = response.get("data") or {}
                if not isinstance(data, dict):
                    raise ValueError("response data must be an object")
                audio = data.get("audio")
                if audio:
                    chunks.append(base64.b64decode(audio, validate=True))
                if data.get("status") == 2:
                    break
        except XfyunTTSError:
            raise
        except (WebSocketTimeoutException, TimeoutError) as exc:
            raise XfyunTTSError("iFLYTEK TTS response timed out") from exc
        except (WebSocketException, OSError) as exc:
            raise XfyunTTSError("iFLYTEK TTS connection was interrupted") from exc
        except (binascii.Error, json.JSONDecodeError, TypeError, ValueError) as exc:
            raise XfyunTTSError("iFLYTEK TTS returned an invalid response") from exc
        finally:
            try:
                socket.close()
            except Exception:
                pass
        if not chunks:
            raise XfyunTTSError("iFLYTEK TTS returned no audio")
        return b"".join(chunks)

    def _connection_parameters(self) -> tuple[str, list[str]]:
        if self.api_password:
            return self.endpoint, [f"x-api-key: {self.api_password}"]
        parsed = urlparse(self.endpoint)
        date = format_datetime(datetime.now(UTC), usegmt=True)
        signature_origin = (
            f"host: {parsed.netloc}\ndate: {date}\nGET {parsed.path} HTTP/1.1"
        )
        signature = base64.b64encode(
            hmac.new(
                self.api_secret.encode("utf-8"),
                signature_origin.encode("utf-8"),
                hashlib.sha256,
            ).digest()
        ).decode("ascii")
        authorization_origin = (
            f'api_key="{self.api_key}", algorithm="hmac-sha256", '
            f'headers="host date request-line", signature="{signature}"'
        )
        query = urlencode(
            {
                "host": parsed.netloc,
                "date": date,
                "authorization": base64.b64encode(
                    authorization_origin.encode("utf-8")
                ).decode("ascii"),
            }
        )
        return f"{self.endpoint}?{query}", []
