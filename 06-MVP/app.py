#!/usr/bin/env python3
"""文献缺口挖掘助手 - MVP v0.2 (M3/M4) local web application.

Run from the project root:
    python3 06-MVP/app.py

The server binds to 127.0.0.1 only. It uses the Python standard library plus
pypdf, which is only used for deterministic local PDF metadata/text
extraction. The only possible outbound request is an explicit user-configured
OpenAI-compatible LLM call. WOS, candidate gaps, and reports are explicitly
not part of this milestone.
"""

import argparse
import json
import mimetypes
import os
import re
import sys
import traceback
from email import policy as email_policy
from email.parser import BytesParser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import parse_qs, unquote, urlsplit

import analysis
import dimensions
import llm_client
from pdf_parser import PdfParseError, parse_pdf_bytes
from ris_parser import RisDecodeError, parse_ris_bytes
from storage import Database, NotFoundError

APP_VERSION = "0.2"
PRIVACY_POLICY_VERSION = analysis.PRIVACY_POLICY_VERSION
BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DEFAULT_PORT = 8765
MAX_JSON_BYTES = 1024 * 1024
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_TOTAL_UPLOAD_BYTES = 30 * 1024 * 1024
MAX_FILES = 20
ALLOWED_HOSTS = {"127.0.0.1", "localhost"}


class HttpError(Exception):
    def __init__(
        self,
        status: int,
        message: str,
        code: str = "request_error",
        details: Optional[Dict] = None,
    ):
        super().__init__(message)
        self.status = status
        self.message = message
        self.code = code
        self.details = details or {}


def _limit(value: str, name: str, maximum: int, required: bool = True) -> str:
    value = (value or "").strip()
    if required and not value:
        raise HttpError(HTTPStatus.BAD_REQUEST, "%s不能为空。" % name)
    if len(value) > maximum:
        raise HttpError(
            HTTPStatus.BAD_REQUEST, "%s不能超过 %d 个字符。" % (name, maximum)
        )
    return value


def _validate_create_payload(payload: Dict) -> Tuple[str, str, str]:
    if not isinstance(payload, dict):
        raise HttpError(HTTPStatus.BAD_REQUEST, "请求体必须是 JSON 对象。")
    name = _limit(payload.get("name", ""), "项目名称", 120)
    topic = _limit(payload.get("topic", ""), "研究主题", 500)
    research_question = _limit(
        payload.get("research_question", ""), "研究问题", 2000, required=False
    )
    return name, topic, research_question


def _validate_update_payload(payload: Dict) -> Dict[str, str]:
    if not isinstance(payload, dict):
        raise HttpError(HTTPStatus.BAD_REQUEST, "请求体必须是 JSON 对象。")
    fields = {}
    if "name" in payload:
        name = payload["name"]
        if not isinstance(name, str):
            raise HttpError(HTTPStatus.BAD_REQUEST, "项目名称格式不正确。")
        fields["name"] = _limit(name, "项目名称", 120)
    if "topic" in payload:
        topic = payload["topic"]
        if not isinstance(topic, str):
            raise HttpError(HTTPStatus.BAD_REQUEST, "研究主题格式不正确。")
        fields["topic"] = _limit(topic, "研究主题", 500)
    if "research_question" in payload:
        question = payload["research_question"]
        if not isinstance(question, str):
            raise HttpError(HTTPStatus.BAD_REQUEST, "研究问题格式不正确。")
        fields["research_question"] = _limit(
            question, "研究问题", 2000, required=False
        )
    if not fields:
        raise HttpError(HTTPStatus.BAD_REQUEST, "没有可更新的项目字段。")
    return fields


def _safe_filename(filename: str) -> str:
    filename = (filename or "").replace("\\", "/").split("/")[-1].strip()
    filename = re.sub(r"[\x00-\x1f\x7f]", "", filename) or "未命名文件"
    if len(filename) > 240:
        stem, extension = os.path.splitext(filename)
        filename = stem[: max(0, 240 - len(extension))] + extension
    return filename


def _parse_json_body(handler: BaseHTTPRequestHandler) -> Dict:
    content_type = handler.headers.get("Content-Type", "")
    if "application/json" not in content_type.lower():
        raise HttpError(
            HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
            "请求必须使用 application/json。",
        )
    try:
        length = int(handler.headers.get("Content-Length", "0") or "0")
    except ValueError:
        raise HttpError(HTTPStatus.BAD_REQUEST, "Content-Length 无效。")
    if length <= 0:
        raise HttpError(HTTPStatus.BAD_REQUEST, "请求体为空。")
    if length > MAX_JSON_BYTES:
        handler.close_connection = True
        raise HttpError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "JSON 请求体过大。")
    raw = handler.rfile.read(length)
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise HttpError(HTTPStatus.BAD_REQUEST, "请求体不是有效的 UTF-8 JSON。")
    if not isinstance(payload, dict):
        raise HttpError(HTTPStatus.BAD_REQUEST, "请求体必须是 JSON 对象。")
    return payload


def _read_multipart_files(
    handler: BaseHTTPRequestHandler,
) -> List[Tuple[str, bytes]]:
    content_type = handler.headers.get("Content-Type", "")
    if "\r" in content_type or "\n" in content_type:
        raise HttpError(HTTPStatus.BAD_REQUEST, "Content-Type 无效。")
    if "multipart/form-data" not in content_type.lower():
        raise HttpError(
            HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
            "请使用 multipart/form-data 上传 PDF / RIS 文件。",
        )
    try:
        length = int(handler.headers.get("Content-Length", "0") or "0")
    except ValueError:
        raise HttpError(HTTPStatus.BAD_REQUEST, "Content-Length 无效。")
    if length <= 0:
        raise HttpError(HTTPStatus.BAD_REQUEST, "未收到上传内容。")
    if length > MAX_TOTAL_UPLOAD_BYTES:
        handler.close_connection = True
        raise HttpError(
            HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
            "上传内容过大；单次上传上限为 30 MB。",
        )

    body = handler.rfile.read(length)
    raw_message = (
        ("Content-Type: %s\r\nMIME-Version: 1.0\r\n\r\n" % content_type).encode(
            "latin-1"
        )
        + body
    )
    try:
        message = BytesParser(policy=email_policy.default).parsebytes(raw_message)
    except Exception:
        raise HttpError(HTTPStatus.BAD_REQUEST, "无法解析 multipart 上传内容。")
    if not message.is_multipart():
        raise HttpError(HTTPStatus.BAD_REQUEST, "multipart 请求格式不正确。")

    files: List[Tuple[str, bytes]] = []
    for part in message.iter_parts():
        if part.get_content_disposition() != "form-data":
            continue
        field_name = part.get_param("name", header="content-disposition")
        if field_name not in {"files", "files[]", "file", "ris"}:
            continue
        filename = part.get_filename()
        if not filename:
            continue
        data = part.get_payload(decode=True) or b""
        if len(data) > MAX_FILE_BYTES:
            raise HttpError(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                "文件 %s 超过单文件 10 MB 限制。"
                % _safe_filename(filename),
            )
        files.append((_safe_filename(filename), data))
        if len(files) > MAX_FILES:
            raise HttpError(
                HTTPStatus.BAD_REQUEST,
                "单次最多上传 %d 个 PDF / RIS 文件。" % MAX_FILES,
            )
    if not files:
        raise HttpError(
            HTTPStatus.BAD_REQUEST, "没有收到可处理的 PDF / RIS 文件。"
        )
    return files


class AppHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address,
        handler_class,
        database: Database,
        secret_store: llm_client.SecretStore,
    ):
        self.database = database
        self.secret_store = secret_store
        super().__init__(server_address, handler_class)


class AppHandler(BaseHTTPRequestHandler):
    server_version = "LitGapMVP/" + APP_VERSION
    sys_version = ""

    def log_message(self, format, *args):
        sys.stderr.write(
            "[%s] %s\n" % (self.log_date_time_string(), format % args)
        )
        sys.stderr.flush()

    # ------------------------------------------------------------------
    # HTTP entry points
    # ------------------------------------------------------------------
    def do_GET(self):
        self._process("GET")

    def do_POST(self):
        self._process("POST")

    def do_PATCH(self):
        self._process("PATCH")

    def do_DELETE(self):
        self._process("DELETE")

    def do_OPTIONS(self):
        self._send_json(
            HTTPStatus.METHOD_NOT_ALLOWED,
            {"error": "不支持跨源请求。"},
            extra_headers={"Allow": "GET, POST, PATCH, DELETE"},
        )

    def _process(self, method: str) -> None:
        try:
            if not self._host_is_allowed():
                self._send_json(
                    HTTPStatus.FORBIDDEN,
                    {"error": "仅允许通过 127.0.0.1 或 localhost 访问。"},
                )
                return
            parsed = urlsplit(self.path)
            path = unquote(parsed.path)
            if path == "/api" or path.startswith("/api/"):
                self._handle_api(method, path, parsed.query)
            elif method != "GET":
                self._send_json(
                    HTTPStatus.METHOD_NOT_ALLOWED,
                    {"error": "该路径仅支持 GET。"},
                )
            else:
                self._serve_static(path)
        except HttpError as exc:
            self._send_json(
                exc.status,
                {"error": exc.message, "code": exc.code, "details": exc.details},
            )
        except analysis.AnalysisError as exc:
            self._send_json(
                exc.status,
                {
                    "error": exc.message,
                    "code": exc.code,
                    "details": exc.details,
                    "errors": exc.errors,
                },
            )
        except llm_client.LLMError as exc:
            self._send_json(
                exc.status,
                {"error": exc.message, "code": exc.code, "details": {}},
            )
        except NotFoundError as exc:
            self._send_json(
                HTTPStatus.NOT_FOUND,
                {"error": str(exc), "code": "not_found", "details": {}},
            )
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception:
            traceback.print_exc()
            try:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {
                        "error": "服务器内部错误；未修改已保存的数据。",
                        "code": "internal_error",
                        "details": {},
                    },
                )
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _host_is_allowed(self) -> bool:
        host = self.headers.get("Host", "")
        if not host:
            # Old HTTP/1.0 clients may omit Host; loopback binding still applies.
            return True
        host = host.strip()
        if host.startswith("["):
            hostname = host.split("]", 1)[0].lstrip("[")
        else:
            hostname = host.rsplit(":", 1)[0] if ":" in host else host
        return hostname.lower() in ALLOWED_HOSTS

    # ------------------------------------------------------------------
    # API routing
    # ------------------------------------------------------------------
    def _handle_api(self, method: str, path: str, query_string: str) -> None:
        parts = [part for part in path.strip("/").split("/") if part]
        if parts == ["api", "health"]:
            if method != "GET":
                raise HttpError(HTTPStatus.METHOD_NOT_ALLOWED, "健康检查仅支持 GET。")
            self._health()
            return

        if len(parts) < 2 or parts[0] != "api":
            raise HttpError(HTTPStatus.NOT_FOUND, "接口不存在。")

        if parts[1] == "llm":
            self._handle_llm_api(method, parts, query_string)
            return
        if parts[1] == "privacy":
            self._handle_privacy_api(method, parts)
            return
        if parts[1] != "projects":
            raise HttpError(HTTPStatus.NOT_FOUND, "接口不存在。")

        # /api/projects
        if len(parts) == 2:
            if method == "GET":
                self._send_json(
                    HTTPStatus.OK, {"items": self.server.database.list_projects()}
                )
            elif method == "POST":
                payload = _parse_json_body(self)
                name, topic, question = _validate_create_payload(payload)
                project = self.server.database.create_project(
                    name, topic, question
                )
                self._send_json(HTTPStatus.CREATED, project)
            else:
                raise HttpError(HTTPStatus.METHOD_NOT_ALLOWED, "该接口不支持此方法。")
            return

        project_id = parts[2]

        # /api/projects/{id}
        if len(parts) == 3:
            if method == "GET":
                self._send_json(
                    HTTPStatus.OK, self.server.database.get_project(project_id)
                )
            elif method == "PATCH":
                payload = _parse_json_body(self)
                fields = _validate_update_payload(payload)
                project = self.server.database.update_project(project_id, fields)
                self._send_json(HTTPStatus.OK, project)
            else:
                raise HttpError(HTTPStatus.METHOD_NOT_ALLOWED, "该接口不支持此方法。")
            return

        # /api/projects/{id}/analysis
        if len(parts) == 4 and parts[3] == "analysis":
            if method != "GET":
                raise HttpError(HTTPStatus.METHOD_NOT_ALLOWED, "分析状态仅支持 GET。")
            state = self.server.database.get_analysis_state(project_id)
            state["vocabulary"] = dimensions.public_vocabulary()
            self._send_json(HTTPStatus.OK, state)
            return

        # /api/projects/{id}/analyze
        if len(parts) == 4 and parts[3] == "analyze":
            if method != "POST":
                raise HttpError(HTTPStatus.METHOD_NOT_ALLOWED, "四维抽取仅支持 POST。")
            payload = _parse_json_body(self)
            scope = str(payload.get("scope", "pending")).strip()
            confirm = payload.get("confirm_rerun", False)
            if not isinstance(confirm, bool):
                raise HttpError(
                    HTTPStatus.BAD_REQUEST,
                    "confirm_rerun 必须是布尔值。",
                    "invalid_payload",
                )
            settings = self._load_llm_settings()
            result = analysis.run_extraction(
                self.server.database,
                project_id,
                settings,
                self.server.secret_store.get_key(),
                scope=scope,
                confirm_rerun=confirm,
                consent=self.server.database.get_consent(),
            )
            self._send_json(HTTPStatus.OK, result)
            return

        # /api/projects/{id}/matrix
        if len(parts) == 4 and parts[3] == "matrix":
            if method != "GET":
                raise HttpError(HTTPStatus.METHOD_NOT_ALLOWED, "覆盖矩阵仅支持 GET。")
            query = parse_qs(query_string)
            scenario = (query.get("scenario", [""])[0] or "").strip()
            data_value = (query.get("data", [""])[0] or "").strip()
            matrix = analysis.build_matrix(
                self.server.database, project_id, scenario, data_value
            )
            self._send_json(HTTPStatus.OK, matrix)
            return

        # /api/projects/{id}/dimensions
        if len(parts) == 4 and parts[3] == "dimensions":
            if method != "GET":
                raise HttpError(HTTPStatus.METHOD_NOT_ALLOWED, "四维结果仅支持 GET。")
            state = self.server.database.get_analysis_state(project_id)
            self._send_json(
                HTTPStatus.OK,
                {
                    "items": self.server.database.list_dimensions(project_id),
                    "state": state,
                    "vocabulary": dimensions.public_vocabulary(),
                    "prompt_version": dimensions.PROMPT_VERSION,
                    "stub_prompt_version": dimensions.STUB_PROMPT_VERSION,
                },
            )
            return

        # /api/projects/{id}/dimensions/history
        if (
            len(parts) == 5
            and parts[3] == "dimensions"
            and parts[4] == "history"
        ):
            if method != "GET":
                raise HttpError(HTTPStatus.METHOD_NOT_ALLOWED, "修订历史仅支持 GET。")
            query = parse_qs(query_string)
            paper_id = (query.get("paper_id", [""])[0] or "").strip()
            try:
                limit = int(query.get("limit", ["20"])[0] or "20")
            except ValueError:
                limit = 20
            items = self.server.database.list_dimension_history(
                project_id, paper_id or None, limit
            )
            self._send_json(HTTPStatus.OK, {"items": items})
            return

        # /api/projects/{id}/ris
        if len(parts) == 4 and parts[3] == "ris":
            if method != "POST":
                raise HttpError(
                    HTTPStatus.METHOD_NOT_ALLOWED, "文献导入仅支持 POST。"
                )
            # Verify project before reading a potentially large upload body.
            self.server.database.get_project(project_id)
            files = _read_multipart_files(self)
            self._import_files(project_id, files)
            return

        # /api/projects/{id}/papers
        if len(parts) == 4 and parts[3] == "papers":
            if method != "GET":
                raise HttpError(HTTPStatus.METHOD_NOT_ALLOWED, "文献列表仅支持 GET。")
            query = parse_qs(query_string)
            q = (query.get("q", [""])[0] or "").strip()
            if len(q) > 300:
                raise HttpError(HTTPStatus.BAD_REQUEST, "搜索词不能超过 300 个字符。")
            filter_name = (query.get("filter", ["all"])[0] or "all").strip()
            if filter_name not in {"all", "missing_abstract", "with_doi"}:
                raise HttpError(HTTPStatus.BAD_REQUEST, "未知的筛选条件。")
            result = self.server.database.list_papers(project_id, q, filter_name)
            self._send_json(HTTPStatus.OK, result)
            return

        # /api/projects/{id}/papers/{paper_id}
        if len(parts) == 5 and parts[3] == "papers":
            paper_id = parts[4]
            if method == "GET":
                paper = self.server.database.get_paper(project_id, paper_id)
                self._send_json(HTTPStatus.OK, paper)
            elif method == "DELETE":
                self.server.database.delete_paper(project_id, paper_id)
                self._send_json(HTTPStatus.OK, {"ok": True})
            else:
                raise HttpError(HTTPStatus.METHOD_NOT_ALLOWED, "该接口不支持此方法。")
            return

        # /api/projects/{id}/papers/{paper_id}/dimensions
        if (
            len(parts) == 6
            and parts[3] == "papers"
            and parts[5] == "dimensions"
        ):
            if method != "PATCH":
                raise HttpError(
                    HTTPStatus.METHOD_NOT_ALLOWED, "人工校正仅支持 PATCH。"
                )
            payload = _parse_json_body(self)
            try:
                labels = dimensions.validate_manual_labels(payload)
            except ValueError as exc:
                raise HttpError(
                    HTTPStatus.BAD_REQUEST, str(exc), "invalid_dimensions"
                )
            result = analysis.update_manual_dimensions(
                self.server.database, project_id, parts[4], labels
            )
            self._send_json(HTTPStatus.OK, result)
            return

        raise HttpError(HTTPStatus.NOT_FOUND, "接口不存在。")

    # ------------------------------------------------------------------
    # LLM settings, consent, and audit API
    # ------------------------------------------------------------------
    def _load_llm_settings(self) -> Dict:
        raw = self.server.database.get_settings_raw()
        return llm_client.merge_settings(raw)

    def _llm_config_payload(self) -> Dict:
        settings = self._load_llm_settings()
        payload = llm_client.public_config(
            settings, self.server.secret_store.has_key()
        )
        payload["consent"] = self.server.database.get_consent()
        payload["policy_version"] = PRIVACY_POLICY_VERSION
        payload["monthly_spend_usd"] = round(
            self.server.database.monthly_cost_spend(), 6
        )
        return payload

    def _handle_llm_api(
        self, method: str, parts: List[str], query_string: str
    ) -> None:
        if len(parts) == 3 and parts[2] == "config":
            if method == "GET":
                self._send_json(HTTPStatus.OK, self._llm_config_payload())
                return
            if method == "POST":
                payload = _parse_json_body(self)
                api_key = payload.pop("api_key", None)
                if api_key is not None and not isinstance(api_key, str):
                    raise HttpError(
                        HTTPStatus.BAD_REQUEST,
                        "API Key 格式不正确。",
                        "invalid_api_key",
                    )
                current = self._load_llm_settings()
                try:
                    settings = llm_client.validate_settings(payload, current)
                except ValueError as exc:
                    raise HttpError(
                        HTTPStatus.BAD_REQUEST, str(exc), "invalid_settings"
                    )
                self.server.database.save_settings_raw(settings)
                if api_key and api_key.strip():
                    try:
                        self.server.secret_store.save_key(api_key)
                    except ValueError as exc:
                        raise HttpError(
                            HTTPStatus.BAD_REQUEST, str(exc), "invalid_api_key"
                        )
                scope_fields = {
                    "provider",
                    "base_url",
                    "model",
                    "redact_authors",
                    "redact_journal",
                }
                scope_changed = any(
                    current.get(key) != settings.get(key) for key in scope_fields
                )
                if scope_changed and self.server.database.get_consent().get(
                    "accepted"
                ):
                    self.server.database.revoke_consent()
                result = self._llm_config_payload()
                if scope_changed:
                    result["message"] = (
                        "发送范围相关设置已变更；如原隐私同意曾生效，现已自动撤销，"
                        "请重新阅读并同意后再进行真实 LLM 调用。"
                    )
                self._send_json(HTTPStatus.OK, result)
                return
            raise HttpError(HTTPStatus.METHOD_NOT_ALLOWED, "配置接口不支持此方法。")

        if len(parts) == 3 and parts[2] == "key":
            if method != "DELETE":
                raise HttpError(HTTPStatus.METHOD_NOT_ALLOWED, "清除 Key 仅支持 DELETE。")
            try:
                self.server.secret_store.clear_key()
            except ValueError as exc:
                raise HttpError(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    str(exc),
                    "key_clear_failed",
                )
            payload = self._llm_config_payload()
            payload["message"] = "API Key 已从本机清除。"
            self._send_json(HTTPStatus.OK, payload)
            return

        if len(parts) == 3 and parts[2] == "test":
            if method != "POST":
                raise HttpError(HTTPStatus.METHOD_NOT_ALLOWED, "连接测试仅支持 POST。")
            settings = self._load_llm_settings()
            result = analysis.test_connection(
                self.server.database,
                settings,
                self.server.secret_store.get_key(),
                self.server.database.get_consent(),
            )
            self._send_json(HTTPStatus.OK, result)
            return

        if len(parts) == 3 and parts[2] == "privacy":
            if method != "GET":
                raise HttpError(HTTPStatus.METHOD_NOT_ALLOWED, "隐私范围仅支持 GET。")
            settings = self._load_llm_settings()
            scope = analysis.privacy_scope(
                settings,
                self.server.database.get_consent(),
                PRIVACY_POLICY_VERSION,
            )
            self._send_json(HTTPStatus.OK, scope)
            return

        if len(parts) == 3 and parts[2] == "audit":
            if method == "GET":
                query = parse_qs(query_string)
                try:
                    limit = int(query.get("limit", ["50"])[0] or "50")
                except ValueError:
                    limit = 50
                project_id = (query.get("project_id", [""])[0] or "").strip()
                items = self.server.database.list_audit(
                    limit=limit, project_id=project_id or None
                )
                self._send_json(HTTPStatus.OK, {"items": items})
                return
            if method == "DELETE":
                deleted = self.server.database.clear_audit()
                self._send_json(
                    HTTPStatus.OK,
                    {"ok": True, "deleted": deleted, "message": "审计日志已清除。"},
                )
                return
            raise HttpError(HTTPStatus.METHOD_NOT_ALLOWED, "审计日志不支持此方法。")

        raise HttpError(HTTPStatus.NOT_FOUND, "LLM 接口不存在。")

    def _handle_privacy_api(self, method: str, parts: List[str]) -> None:
        if len(parts) != 3 or parts[2] != "consent":
            raise HttpError(HTTPStatus.NOT_FOUND, "隐私接口不存在。")
        if method == "GET":
            consent = self.server.database.get_consent()
            consent["policy_version_expected"] = PRIVACY_POLICY_VERSION
            self._send_json(HTTPStatus.OK, consent)
            return
        if method == "POST":
            consent = self.server.database.accept_consent(
                PRIVACY_POLICY_VERSION
            )
            consent["policy_version_expected"] = PRIVACY_POLICY_VERSION
            self._send_json(HTTPStatus.OK, consent)
            return
        if method == "DELETE":
            consent = self.server.database.revoke_consent()
            consent["policy_version_expected"] = PRIVACY_POLICY_VERSION
            self._send_json(HTTPStatus.OK, consent)
            return
        raise HttpError(HTTPStatus.METHOD_NOT_ALLOWED, "同意记录不支持此方法。")

    def _health(self) -> None:
        try:
            db_ok = self.server.database.health()
        except Exception:
            db_ok = False
        self._send_json(
            HTTPStatus.OK if db_ok else HTTPStatus.SERVICE_UNAVAILABLE,
            {
                "ok": db_ok,
                "service": "litgap-mvp",
                "version": APP_VERSION,
                "database": "ok" if db_ok else "error",
            },
        )

    # ------------------------------------------------------------------
    # PDF / RIS import
    # ------------------------------------------------------------------
    def _import_files(self, project_id: str, files: List[Tuple[str, bytes]]) -> None:
        file_reports = []
        totals = {
            "files": len(files),
            "accepted_files": 0,
            "records": 0,
            "imported": 0,
            "duplicates": 0,
            "invalid": 0,
        }

        for filename, data in files:
            report = {
                "filename": filename,
                "format": None,
                "encoding": None,
                "records": 0,
                "imported": 0,
                "duplicates": 0,
                "invalid": 0,
                "warnings": [],
                "errors": [],
            }
            lower = filename.lower()
            if lower.endswith(".ris"):
                report["format"] = "RIS"
                self._import_ris_file(report, project_id, filename, data)
            elif lower.endswith(".pdf"):
                report["format"] = "PDF"
                self._import_pdf_file(report, project_id, filename, data)
            else:
                report["errors"].append(
                    "仅支持 .ris 与 .pdf 文件；该文件未处理。"
                )

            if report.get("accepted"):
                totals["accepted_files"] += 1
            totals["records"] += report["records"]
            totals["imported"] += report["imported"]
            totals["duplicates"] += report["duplicates"]
            totals["invalid"] += report["invalid"]
            file_reports.append(report)

        self._send_json(
            HTTPStatus.OK,
            {
                "ok": True,
                "files": file_reports,
                "totals": totals,
            },
        )

    def _import_ris_file(
        self, report: Dict, project_id: str, filename: str, data: bytes
    ) -> None:
        try:
            parsed = parse_ris_bytes(data)
        except RisDecodeError as exc:
            report["errors"].append(str(exc))
            return
        except Exception:
            traceback.print_exc()
            report["errors"].append("文件解析失败；内容未导入。")
            return

        report["encoding"] = parsed.encoding
        report["records"] = len(parsed.records)
        report["warnings"].extend(parsed.warnings)
        candidates = []
        for index, record in enumerate(parsed.records, start=1):
            if not record.title:
                report["invalid"] += 1
                report["errors"].append(
                    "第 %d 条记录缺少标题，已跳过（未导入无标题文献）。" % index
                )
                continue
            candidates.append(
                {
                    "title": record.title,
                    "authors": record.authors,
                    "year": record.year,
                    "journal": record.journal,
                    "abstract": record.abstract,
                    "keywords": record.keywords,
                    "doi": record.doi,
                    "source_type": "RIS",
                    "source_filename": filename,
                    "missing_abstract": record.missing_abstract,
                }
            )

        imported, duplicates = self.server.database.add_papers(
            project_id, candidates
        )
        report["imported"] = imported
        report["duplicates"] = duplicates
        report["accepted"] = True

    def _import_pdf_file(
        self, report: Dict, project_id: str, filename: str, data: bytes
    ) -> None:
        try:
            parsed = parse_pdf_bytes(filename, data)
        except PdfParseError as exc:
            report["errors"].append(str(exc))
            return
        except Exception:
            traceback.print_exc()
            report["errors"].append("PDF 解析失败；内容未导入。")
            return

        report["warnings"].extend(parsed.warnings)
        candidate = parsed.record.as_candidate()
        if not candidate["title"]:
            report["invalid"] += 1
            report["errors"].append(
                "未能确定 PDF 标题，已跳过（未导入无标题文献）。"
            )
            return

        report["records"] = 1
        imported, duplicates = self.server.database.add_papers(
            project_id, [candidate]
        )
        report["imported"] = imported
        report["duplicates"] = duplicates
        report["accepted"] = True

    # ------------------------------------------------------------------
    # Static files
    # ------------------------------------------------------------------
    def _serve_static(self, path: str) -> None:
        if path in {"/", "/index.html"}:
            file_path = STATIC_DIR / "index.html"
        elif path == "/favicon.ico":
            self.send_response(HTTPStatus.NO_CONTENT)
            self._security_headers()
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        elif path.startswith("/static/"):
            relative = path[len("/static/"):]
            candidate = (STATIC_DIR / relative).resolve()
            try:
                candidate.relative_to(STATIC_DIR.resolve())
            except ValueError:
                self._send_plain(HTTPStatus.NOT_FOUND, "文件不存在。")
                return
            file_path = candidate
        else:
            self._send_plain(HTTPStatus.NOT_FOUND, "页面不存在。")
            return

        if not file_path.is_file():
            self._send_plain(HTTPStatus.NOT_FOUND, "文件不存在。")
            return
        content = file_path.read_bytes()
        content_type = mimetypes.guess_type(str(file_path))[0]
        if file_path.suffix == ".js":
            content_type = "application/javascript; charset=utf-8"
        elif file_path.suffix == ".css":
            content_type = "text/css; charset=utf-8"
        elif file_path.suffix == ".html":
            content_type = "text/html; charset=utf-8"
        else:
            content_type = (content_type or "application/octet-stream") + (
                "; charset=utf-8" if content_type and content_type.startswith("text/") else ""
            )

        self.send_response(HTTPStatus.OK)
        self._security_headers()
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _send_plain(self, status: int, message: str) -> None:
        body = (message + "\n").encode("utf-8")
        self.send_response(status)
        self._security_headers()
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    # ------------------------------------------------------------------
    # Responses
    # ------------------------------------------------------------------
    def _security_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self'; connect-src 'self'; font-src 'self'; "
            "base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
        )

    def _send_json(
        self,
        status: int,
        payload: Dict,
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self._security_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for name, value in extra_headers.items():
                self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)


def create_server(port: int, data_dir: Path) -> AppHTTPServer:
    data_dir = Path(data_dir).expanduser().resolve()
    database = Database(data_dir / "litgap.sqlite3")
    if not database.health():
        raise RuntimeError("数据库健康检查失败。")
    secret_store = llm_client.SecretStore(data_dir)
    return AppHTTPServer(
        ("127.0.0.1", port), AppHandler, database, secret_store
    )


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="文献缺口挖掘助手 MVP v0.2 本地服务"
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("LITGAP_PORT", DEFAULT_PORT)),
        help="监听端口（默认 %(default)s，仅绑定 127.0.0.1）",
    )
    parser.add_argument(
        "--data-dir",
        default=os.environ.get("LITGAP_DATA_DIR", str(BASE_DIR / "data")),
        help="本地数据目录（默认 06-MVP/data）",
    )
    args = parser.parse_args(argv)
    if not (0 <= args.port <= 65535):
        parser.error("端口必须在 0-65535 之间。")

    data_dir = Path(args.data_dir).expanduser().resolve()
    try:
        server = create_server(args.port, data_dir)
    except OSError as exc:
        print("启动失败：%s" % exc, file=sys.stderr)
        return 1

    actual_port = server.server_address[1]
    print("文献缺口挖掘助手 MVP v%s 已启动" % APP_VERSION)
    print("访问地址：http://127.0.0.1:%d" % actual_port)
    print("健康检查：http://127.0.0.1:%d/api/health" % actual_port)
    print("数据目录：%s" % data_dir)
    print("按 Ctrl+C 停止服务。")
    sys.stdout.flush()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n正在停止服务……")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
