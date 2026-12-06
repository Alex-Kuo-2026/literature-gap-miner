#!/usr/bin/env python3
"""文献缺口挖掘助手 - MVP v0.1 local web skeleton.

Run from the project root:
    python3 mvp/app.py

The server binds to 127.0.0.1 only, uses Python's standard library, and makes
no outbound network requests. AI, PDF parsing, WOS, and report generation are
explicitly not part of this milestone.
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

from ris_parser import RisDecodeError, parse_ris_bytes
from storage import Database, NotFoundError

APP_VERSION = "0.1"
BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DEFAULT_PORT = 8765
MAX_JSON_BYTES = 1024 * 1024
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_TOTAL_UPLOAD_BYTES = 30 * 1024 * 1024
MAX_FILES = 20
ALLOWED_HOSTS = {"127.0.0.1", "localhost"}


class HttpError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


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
    filename = re.sub(r"[\x00-\x1f\x7f]", "", filename)
    return (filename or "未命名.ris")[:240]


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
            "请使用 multipart/form-data 上传 RIS 文件。",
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
                HTTPStatus.BAD_REQUEST, "单次最多上传 %d 个 RIS 文件。" % MAX_FILES
            )
    if not files:
        raise HttpError(HTTPStatus.BAD_REQUEST, "没有收到可处理的 RIS 文件。")
    return files


class AppHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, server_address, handler_class, database: Database):
        self.database = database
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
            self._send_json(exc.status, {"error": exc.message})
        except NotFoundError as exc:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception:
            traceback.print_exc()
            try:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": "服务器内部错误；未修改已保存的数据。"},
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

        # /api/projects/{id}/ris
        if len(parts) == 4 and parts[3] == "ris":
            if method != "POST":
                raise HttpError(HTTPStatus.METHOD_NOT_ALLOWED, "RIS 导入仅支持 POST。")
            # Verify project before reading a potentially large upload body.
            self.server.database.get_project(project_id)
            files = _read_multipart_files(self)
            self._import_ris(project_id, files)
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

        raise HttpError(HTTPStatus.NOT_FOUND, "接口不存在。")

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
    # RIS import
    # ------------------------------------------------------------------
    def _import_ris(self, project_id: str, files: List[Tuple[str, bytes]]) -> None:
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
                "encoding": None,
                "records": 0,
                "imported": 0,
                "duplicates": 0,
                "invalid": 0,
                "warnings": [],
                "errors": [],
            }
            if not filename.lower().endswith(".ris"):
                report["errors"].append("仅支持 .ris 文件；该文件未处理。")
                file_reports.append(report)
                continue
            try:
                parsed = parse_ris_bytes(data)
            except RisDecodeError as exc:
                report["errors"].append(str(exc))
                file_reports.append(report)
                continue
            except Exception:
                traceback.print_exc()
                report["errors"].append("文件解析失败；内容未导入。")
                file_reports.append(report)
                continue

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

            totals["accepted_files"] += 1
            totals["records"] += report["records"]
            totals["imported"] += imported
            totals["duplicates"] += duplicates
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
    return AppHTTPServer(("127.0.0.1", port), AppHandler, database)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="文献缺口挖掘助手 MVP v0.1 本地服务"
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
        help="本地数据目录（默认 mvp/data）",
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
