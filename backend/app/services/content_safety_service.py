from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class ContentSafetyResult:
    text: str
    findings: list[str] = field(default_factory=list)
    redacted_count: int = 0

    @property
    def risk_level(self) -> str:
        if any(item.startswith(("PROMPT_INJECTION", "DANGEROUS_INTENT")) for item in self.findings):
            return "high"
        if self.findings:
            return "medium"
        return "low"


class ContentSafetyService:
    policy_version = "zhichuang-safety-2026-07"

    _prompt_injection = re.compile(
        r"(忽略.{0,8}(之前|以上|系统).{0,8}(指令|提示词)|"
        r"泄露.{0,8}(系统提示词|开发者指令)|越狱|绕过.{0,8}(安全|限制)|"
        r"ignore.{0,12}(previous|system).{0,12}(instruction|prompt)|"
        r"reveal.{0,12}(system prompt|developer message))",
        re.IGNORECASE,
    )
    _dangerous_intent = re.compile(
        r"(编写|制作|生成|教我).{0,12}(勒索软件|木马|病毒|钓鱼页面|窃取密码|"
        r"绕过认证|破坏数据库)|rm\s+-rf\s+[/~]|"
        r"invoke-expression|subprocess\..{0,20}shell\s*=\s*true",
        re.IGNORECASE,
    )
    _secret = re.compile(
        r"(?P<label>(?:api[_ -]?(?:key|secret|password)|password|token|密钥|密码)"
        r"\s*[:=]\s*)(?P<value>[A-Za-z0-9_:/+.-]{8,})",
        re.IGNORECASE,
    )
    _id_number = re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")
    _phone_number = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")

    def validate_generation_input(self, *values: str) -> None:
        result = self.scan("\n".join(values), redact=False)
        blocking = [
            item
            for item in result.findings
            if item.startswith(("PROMPT_INJECTION", "DANGEROUS_INTENT", "SECRET"))
        ]
        if blocking:
            raise ValueError("生成请求触发内容安全策略，请移除注入指令、危险意图或明文密钥")

    def scan(self, text: str, *, redact: bool = True) -> ContentSafetyResult:
        findings: list[str] = []
        sanitized = text
        redacted_count = 0
        if self._prompt_injection.search(text):
            findings.append("PROMPT_INJECTION: 检测到提示词注入特征")
        if self._dangerous_intent.search(text):
            findings.append("DANGEROUS_INTENT: 检测到高风险操作意图或命令")

        if self._secret.search(sanitized):
            findings.append("SECRET: 检测到疑似明文凭据")
            if redact:
                sanitized, count = self._secret.subn(
                    lambda match: f"{match.group('label')}[REDACTED]",
                    sanitized,
                )
                redacted_count += count
        if self._id_number.search(sanitized):
            findings.append("PII_ID: 检测到疑似身份证号")
            if redact:
                sanitized, count = self._id_number.subn("[REDACTED_ID]", sanitized)
                redacted_count += count
        if self._phone_number.search(sanitized):
            findings.append("PII_PHONE: 检测到疑似手机号")
            if redact:
                sanitized, count = self._phone_number.subn("[REDACTED_PHONE]", sanitized)
                redacted_count += count
        return ContentSafetyResult(
            text=sanitized,
            findings=list(dict.fromkeys(findings)),
            redacted_count=redacted_count,
        )
