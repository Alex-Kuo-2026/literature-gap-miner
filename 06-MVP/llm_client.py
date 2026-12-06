"""Local LLM settings, secret storage, and OpenAI-compatible client.

Version: v0.1 (new in this round)

The API key is stored in a separate file with mode 0600. It is never returned
by an API response, written to an audit log, or embedded in a project export.
No encryption-at-rest is provided by the standard library; this limitation is
documented in 06-MVP/README.md.
"""

import json
import os
import socket
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

APP_USER_AGENT = "LitGapMVP/0.2"
MAX_RESPONSE_BYTES = 5 * 1024 * 1024
MAX_ERROR_BYTES = 64 * 1024
SECRET_FILENAME = "llm_secrets.json"

DEFAULT_SETTINGS = {
    "provider": "stub",
    "base_url": "https://api.openai.com/v1",
    "model": "gpt-4o-mini",
    "timeout_seconds": 60,
    "max_output_tokens": 800,
    "max_papers_per_run": 10,
    "budget_usd": 0.0,
    "input_price_per_million": 0.0,
    "output_price_per_million": 0.0,
    "redact_authors": True,
    "redact_journal": True,
}

PROVIDERS = {"stub", "openai_compatible"}

SETTING_TYPES = {
    "provider": str,
    "base_url": str,
    "model": str,
    "timeout_seconds": int,
    "max_output_tokens": int,
    "max_papers_per_run": int,
    "budget_usd": float,
    "input_price_per_million": float,
    "output_price_per_million": float,
    "redact_authors": bool,
    "redact_journal": bool,
}


class LLMError(Exception):
    def __init__(self, code: str, message: str, status: int = 502):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


OPENER = build_opener(_NoRedirect())


def _bounded_float(value, name: str, minimum: float, maximum: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError("%s必须是数字。" % name)
    if number < minimum or number > maximum:
        raise ValueError("%s必须在 %.4g 到 %.4g 之间。" % (name, minimum, maximum))
    return round(number, 6)


def _bounded_int(value, name: str, minimum: int, maximum: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError("%s必须是整数。" % name)
    if number < minimum or number > maximum:
        raise ValueError("%s必须在 %d 到 %d 之间。" % (name, minimum, maximum))
    return number


def _bool_value(value) -> bool:
    if isinstance(value, bool):
        return value
    raise ValueError("脱敏选项必须是布尔值。")


def validate_base_url(value: str) -> str:
    value = (value or "").strip().rstrip("/")
    if len(value) > 500:
        raise ValueError("Base URL 不能超过 500 个字符。")
    parsed = urlsplit(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Base URL 必须是完整的 http:// 或 https:// 地址。")
    if parsed.username or parsed.password:
        raise ValueError("Base URL 不能包含用户名或密码。")
    if parsed.query or parsed.fragment:
        raise ValueError("Base URL 不能包含查询参数或片段。")
    hostname = (parsed.hostname or "").lower()
    if parsed.scheme == "http" and hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError(
            "远程 Base URL 必须使用 https；http 仅允许本机地址，"
            "避免 API Key 明文传输。"
        )
    return value


def merge_settings(raw: Dict) -> Dict:
    """Convert stored/API values into typed settings with defaults."""
    settings = dict(DEFAULT_SETTINGS)
    if not isinstance(raw, dict):
        return settings
    for key, target_type in SETTING_TYPES.items():
        if key not in raw or raw[key] is None or raw[key] == "":
            continue
        value = raw[key]
        try:
            if target_type is bool:
                if isinstance(value, bool):
                    settings[key] = value
                elif str(value).lower() in {"true", "1", "yes"}:
                    settings[key] = True
                elif str(value).lower() in {"false", "0", "no"}:
                    settings[key] = False
            elif target_type is int:
                settings[key] = int(value)
            elif target_type is float:
                settings[key] = float(value)
            else:
                settings[key] = str(value)
        except (TypeError, ValueError):
            continue
    return settings


def validate_settings(raw: Dict, current: Optional[Dict] = None) -> Dict:
    if not isinstance(raw, dict):
        raise ValueError("设置请求必须是 JSON 对象。")
    settings = dict(current or DEFAULT_SETTINGS)
    for key in SETTING_TYPES:
        if key in raw:
            settings[key] = raw[key]

    provider = str(settings.get("provider", "")).strip()
    if provider not in PROVIDERS:
        raise ValueError("provider 必须是 stub 或 openai_compatible。")
    settings["provider"] = provider

    base_url = validate_base_url(str(settings.get("base_url", "")))
    settings["base_url"] = base_url
    model = str(settings.get("model", "")).strip()
    if not model:
        raise ValueError("模型名称不能为空。")
    if len(model) > 120:
        raise ValueError("模型名称不能超过 120 个字符。")
    settings["model"] = model

    settings["timeout_seconds"] = _bounded_int(
        settings.get("timeout_seconds"), "超时时间", 5, 300
    )
    settings["max_output_tokens"] = _bounded_int(
        settings.get("max_output_tokens"), "单次输出 Token 上限", 64, 4096
    )
    settings["max_papers_per_run"] = _bounded_int(
        settings.get("max_papers_per_run"), "单次分析文献上限", 1, 50
    )
    settings["budget_usd"] = _bounded_float(
        settings.get("budget_usd"), "月度预算", 0.0, 100000.0
    )
    settings["input_price_per_million"] = _bounded_float(
        settings.get("input_price_per_million"), "输入单价（每百万 Token）", 0.0, 100000.0
    )
    settings["output_price_per_million"] = _bounded_float(
        settings.get("output_price_per_million"), "输出单价（每百万 Token）", 0.0, 100000.0
    )
    settings["redact_authors"] = _bool_value(settings.get("redact_authors"))
    settings["redact_journal"] = _bool_value(settings.get("redact_journal"))
    return settings


def settings_warnings(settings: Dict, key_configured: bool) -> List[str]:
    warnings = []
    if settings.get("provider") == "stub":
        warnings.append(
            "Stub 模式：使用本地确定性规则，不调用真实 AI，不发送文献内容。"
        )
    else:
        if not key_configured:
            warnings.append("未保存 API Key，真实连接测试与四维抽取不可用。")
        if settings.get("budget_usd", 0) > 0 and not (
            settings.get("input_price_per_million", 0) > 0
            or settings.get("output_price_per_million", 0) > 0
        ):
            warnings.append(
                "已设置预算但未填写 Token 单价，无法估算费用或强制货币预算；"
                "单次文献上限仍会生效。"
            )
    return warnings


def public_config(settings: Dict, key_configured: bool) -> Dict:
    config = dict(settings)
    config["api_key_configured"] = bool(key_configured)
    config["is_stub"] = settings.get("provider") == "stub"
    config["warnings"] = settings_warnings(settings, key_configured)
    config["providers"] = [
        {
            "value": "stub",
            "label": "Stub（本地确定性开发模式，不是真实 AI）",
        },
        {
            "value": "openai_compatible",
            "label": "OpenAI-compatible API",
        },
    ]
    return config


class SecretStore:
    """Plain-text key file with restrictive permissions (0600)."""

    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.path = self.data_dir / SECRET_FILENAME

    def get_key(self) -> str:
        if not self.path.is_file():
            return ""
        try:
            os.chmod(str(self.path), 0o600)
        except OSError:
            pass
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
        except (OSError, ValueError):
            return ""
        key = payload.get("api_key") if isinstance(payload, dict) else ""
        return str(key or "").strip()

    def has_key(self) -> bool:
        return bool(self.get_key())

    def save_key(self, key: str) -> None:
        key = (key or "").strip()
        if not key:
            raise ValueError("API Key 不能为空。")
        if len(key) > 2048:
            raise ValueError("API Key 过长。")
        if "\r" in key or "\n" in key or "\x00" in key:
            raise ValueError("API Key 不能包含换行或空字节。")
        if any(ord(character) < 33 or ord(character) > 126 for character in key):
            raise ValueError("API Key 只能包含可打印 ASCII 字符。")
        self.data_dir.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(str(self.data_dir), 0o700)
        except OSError:
            pass
        fd, temp_path = tempfile.mkstemp(
            prefix=".llm_secret_", dir=str(self.data_dir), text=True
        )
        try:
            os.chmod(temp_path, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({"api_key": key}, handle, ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_path, str(self.path))
            try:
                os.chmod(str(self.path), 0o600)
            except OSError:
                pass
        except Exception:
            try:
                os.unlink(temp_path)
            except OSError:
                pass
            raise

    def clear_key(self) -> None:
        try:
            os.unlink(str(self.path))
        except FileNotFoundError:
            return
        except OSError as exc:
            raise ValueError("无法清除 API Key 文件：%s" % exc)


def _safe_error_detail(text: str, api_key: str) -> str:
    text = str(text or "")
    if api_key:
        text = text.replace(api_key, "[REDACTED]")
    text = " ".join(text.split())
    return text[:400]


def _error_message(body: bytes, status: int, api_key: str) -> str:
    message = ""
    try:
        data = json.loads(body.decode("utf-8", errors="replace"))
        if isinstance(data, dict):
            error = data.get("error")
            if isinstance(error, dict):
                message = str(error.get("message", ""))
            elif isinstance(error, str):
                message = error
            if not message:
                message = str(data.get("message", ""))
    except (TypeError, ValueError):
        message = body.decode("utf-8", errors="replace")
    if not message:
        message = {
            401: "认证失败，请检查 API Key。",
            403: "服务拒绝访问，请检查权限或地区限制。",
            429: "请求过于频繁或额度不足。",
        }.get(status, "LLM 服务返回 HTTP %d。" % status)
    return _safe_error_detail(message, api_key)


def _chat_url(base_url: str) -> str:
    base = validate_base_url(base_url)
    if base.lower().endswith("/chat/completions"):
        return base
    return base + "/chat/completions"


def call_chat(
    settings: Dict,
    api_key: str,
    system_prompt: str,
    user_prompt: str,
    timeout_seconds: Optional[int] = None,
) -> Dict:
    """Call an OpenAI-compatible /chat/completions endpoint.

    Returns content, prompt_tokens, completion_tokens. The key is never placed
    in logs or raised error messages.
    """
    if settings.get("provider") != "openai_compatible":
        raise LLMError("configuration", "当前不是 OpenAI-compatible 模式。", 400)
    if not api_key:
        raise LLMError("key", "尚未保存 API Key。", 400)
    url = _chat_url(settings.get("base_url", ""))
    timeout = int(timeout_seconds or settings.get("timeout_seconds", 60))
    payload = {
        "model": settings.get("model", ""),
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "max_tokens": int(settings.get("max_output_tokens", 800)),
        "stream": False,
    }
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "Accept": "application/json",
            "Authorization": "Bearer " + api_key,
            "User-Agent": APP_USER_AGENT,
        },
    )

    try:
        with OPENER.open(request, timeout=timeout) as response:
            body = response.read(MAX_RESPONSE_BYTES + 1)
    except HTTPError as exc:
        status = int(exc.code)
        try:
            body = exc.read(MAX_ERROR_BYTES)
        except Exception:
            body = b""
        message = _error_message(body, status, api_key)
        if status in (401, 403):
            raise LLMError("auth", "LLM 认证失败：" + message, 502)
        if status == 429:
            raise LLMError("rate_limit", "LLM 限流或额度不足：" + message, 429)
        if 300 <= status < 400:
            raise LLMError(
                "network",
                "LLM 服务返回重定向；为避免泄露 API Key，已拒绝跟随。",
                502,
            )
        raise LLMError("http", "LLM 请求失败：" + message, 502)
    except (socket.timeout, TimeoutError):
        raise LLMError("timeout", "LLM 请求超时，请检查网络或调高超时时间。", 504)
    except URLError as exc:
        reason = getattr(exc, "reason", exc)
        if isinstance(reason, (socket.timeout, TimeoutError)):
            raise LLMError("timeout", "LLM 请求超时。", 504)
        raise LLMError(
            "network",
            "无法连接 LLM 服务；请检查 Base URL 与网络。",
            502,
        )
    except LLMError:
        raise
    except Exception:
        raise LLMError("network", "LLM 请求失败；详细信息未记录。", 502)

    if len(body) > MAX_RESPONSE_BYTES:
        raise LLMError("response", "LLM 响应过大，已拒绝处理。", 502)
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise LLMError("response", "LLM 返回的不是有效 JSON。", 502)

    choices = data.get("choices") if isinstance(data, dict) else None
    if not isinstance(choices, list) or not choices:
        raise LLMError("response", "LLM 响应缺少 choices。", 502)
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        raise LLMError("response", "LLM 响应内容为空。", 502)
    usage = data.get("usage") if isinstance(data, dict) else {}
    if not isinstance(usage, dict):
        usage = {}
    return {
        "content": content.strip(),
        "prompt_tokens": int(usage.get("prompt_tokens") or 0),
        "completion_tokens": int(usage.get("completion_tokens") or 0),
    }


def estimate_cost(
    settings: Dict, prompt_tokens: int, completion_tokens: int
) -> Optional[float]:
    input_price = float(settings.get("input_price_per_million", 0) or 0)
    output_price = float(settings.get("output_price_per_million", 0) or 0)
    if input_price <= 0 and output_price <= 0:
        return None
    cost = (
        (prompt_tokens or 0) * input_price
        + (completion_tokens or 0) * output_price
    ) / 1000000.0
    return round(cost, 6)
