#!/usr/bin/env python3
"""Development smoke test for the MVP v0.1 skeleton.

This is a Dev self-check, not a Test/Accept acceptance report. It starts the
real local HTTP server in a temporary data directory, creates a project,
uploads UTF-8 and GBK/GB18030 RIS files, verifies parsing/deduplication/library
operations, and restarts the service to verify local persistence.

Run:
    python3 06-MVP/selftest.py
"""

import json
import socket
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

MVP_DIR = Path(__file__).resolve().parent
APP_PATH = MVP_DIR / "app.py"
HOST = "127.0.0.1"
OPENER = build_opener(ProxyHandler({}))


class Checks:
    def __init__(self):
        self.passed = 0
        self.failed = 0

    def check(self, name: str, condition: bool, actual: str) -> None:
        if condition:
            self.passed += 1
            print("PASS  %-46s %s" % (name, actual))
        else:
            self.failed += 1
            print("FAIL  %-46s %s" % (name, actual))


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((HOST, 0))
        return sock.getsockname()[1]


def wait_for_health(base_url: str, process: subprocess.Popen, timeout: float = 10.0) -> Dict:
    deadline = time.time() + timeout
    last_error = ""
    while time.time() < deadline:
        if process.poll() is not None:
            raise RuntimeError("服务进程提前退出，退出码 %s。" % process.returncode)
        try:
            status, headers, body = http_request(
                base_url, "GET", "/api/health", timeout=1.0
            )
            if status == 200:
                return json.loads(body.decode("utf-8"))
            last_error = "HTTP %s" % status
        except (URLError, ConnectionError, OSError, ValueError) as exc:
            last_error = str(exc)
        time.sleep(0.15)
    raise RuntimeError("健康检查超时：%s" % last_error)


def http_request(
    base_url: str,
    method: str,
    path: str,
    payload: Optional[bytes] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout: float = 15.0,
) -> Tuple[int, Dict[str, str], bytes]:
    request = Request(base_url + path, data=payload, method=method)
    request.add_header("User-Agent", "LitGapMVP-SelfTest/0.1")
    for name, value in (headers or {}).items():
        request.add_header(name, value)
    with OPENER.open(request, timeout=timeout) as response:
        return response.status, dict(response.headers), response.read()


def json_request(
    base_url: str,
    method: str,
    path: str,
    payload: Optional[Dict] = None,
) -> Dict:
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    status, _, body = http_request(base_url, method, path, data, headers)
    if status < 200 or status >= 300:
        raise RuntimeError("请求失败：%s %s -> HTTP %s" % (method, path, status))
    return json.loads(body.decode("utf-8")) if body else {}


def build_multipart(files: List[Tuple[str, bytes]]) -> Tuple[bytes, str]:
    boundary = "----LitGapSelfTest" + uuid.uuid4().hex
    chunks = []
    for filename, content in files:
        chunks.append(("--" + boundary + "\r\n").encode("ascii"))
        chunks.append(
            (
                'Content-Disposition: form-data; name="files"; filename="%s"\r\n'
                % filename
            ).encode("utf-8")
        )
        chunks.append(b"Content-Type: application/x-research-info-systems\r\n\r\n")
        chunks.append(content)
        chunks.append(b"\r\n")
    chunks.append(("--" + boundary + "--\r\n").encode("ascii"))
    return b"".join(chunks), "multipart/form-data; boundary=" + boundary


def upload_ris(
    base_url: str, project_id: str, files: List[Tuple[str, bytes]]
) -> Dict:
    body, content_type = build_multipart(files)
    status, _, response = http_request(
        base_url,
        "POST",
        "/api/projects/%s/ris" % project_id,
        body,
        {"Content-Type": content_type},
    )
    if status != 200:
        raise RuntimeError("RIS 上传失败：HTTP %s" % status)
    return json.loads(response.decode("utf-8"))


def stop_process(process: Optional[subprocess.Popen]) -> None:
    if process is None:
        return
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
    if process.stdout:
        try:
            process.stdout.close()
        except OSError:
            pass


def start_server(data_dir: Path, log_path: Path) -> Tuple[subprocess.Popen, str]:
    port = free_port()
    log_file = open(log_path, "wb")
    process = subprocess.Popen(
        [
            sys.executable,
            str(APP_PATH),
            "--port",
            str(port),
            "--data-dir",
            str(data_dir),
        ],
        cwd=str(MVP_DIR),
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )
    process.stdout = log_file
    base_url = "http://%s:%d" % (HOST, port)
    try:
        health = wait_for_health(base_url, process)
        if not health.get("ok"):
            raise RuntimeError("健康检查返回异常：%s" % health)
    except Exception:
        stop_process(process)
        raise
    return process, base_url


def log_tail(log_path: Path, line_count: int = 30) -> str:
    try:
        lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return "（日志不可读）"
    return "\n".join(lines[-line_count:])


def run(checks: Checks, temp_root: Path) -> None:
    data_dir = temp_root / "data"
    first_log = temp_root / "server-1.log"
    second_log = temp_root / "server-2.log"
    first_process = None
    second_process = None

    utf8_ris = """TY  - JOUR
TI  - Generative AI Feedback in Graduate Academic Writing
AU  - Chen, Wei
AU  - Smith, Anna
PY  - 2024
JO  - Studies in Higher Education
AB  - This study examines how generative AI feedback influences revision behaviour.
  A wrapped abstract line verifies continuation parsing.
KW  - generative AI
KW  - feedback
DO  - 10.1000/selftest.001
ER  -
TY  - JOUR
TI  - 生成式人工智能对研究生学术写作自我效能的影响
AU  - 张敏
PY  - 2023
JO  - 研究生教育研究
KW  - 生成式人工智能
KW  - 学术写作
DO  - 10.1000/selftest.002
ER  -
TY  - JOUR
TI  - Duplicate DOI record
PY  - 2022
DO  - 10.1000/SELFTEST.001
ER  -
TY  - JOUR
TI  - 生成式人工智能对研究生学术写作自我效能的影响
PY  - 2023
ER  -
TY  - JOUR
TI  - Prompt Engineering for Academic Writers
AU  - Lee, Kim
PY  - 2022
JO  - Journal of Academic Support
AB  - A study of prompt design for academic writing support.
KW  - prompt engineering
DO  - 10.1000/selftest.003
ER  -
"""
    gbk_ris = """TY  - JOUR
TI  - 学术写作中的生成式人工智能使用边界研究
AU  - 李华
PY  - 2021
JO  - 现代教育技术
AB  - 本文讨论生成式人工智能在学术写作中的使用边界。
KW  - 生成式人工智能
ER  -
"""

    try:
        first_process, base_url = start_server(data_dir, first_log)
        health = json_request(base_url, "GET", "/api/health")
        checks.check(
            "健康检查",
            health.get("ok") is True and health.get("database") == "ok",
            json.dumps(health, ensure_ascii=False),
        )

        status, headers, page = http_request(base_url, "GET", "/")
        page_text = page.decode("utf-8", errors="replace")
        checks.check(
            "首页可访问且含应用入口",
            status == 200
            and "文献缺口挖掘助手" in page_text
            and 'id="risDropzone"' in page_text
            and "script-src 'self'" in headers.get("Content-Security-Policy", ""),
            "HTTP %s, %d bytes" % (status, len(page)),
        )

        project = json_request(
            base_url,
            "POST",
            "/api/projects",
            {
                "name": "自测项目",
                "topic": "生成式 AI 在研究生学术写作中的应用",
                "research_question": "现有研究缺少哪些可复核的证据？",
            },
        )
        project_id = project["id"]
        checks.check(
            "项目创建",
            bool(project_id) and project.get("paper_count") == 0,
            "id=%s, name=%s" % (project_id, project.get("name")),
        )

        updated = json_request(
            base_url,
            "PATCH",
            "/api/projects/" + project_id,
            {"topic": "生成式 AI 与研究生学术写作（已保存）"},
        )
        reopened = json_request(base_url, "GET", "/api/projects/" + project_id)
        checks.check(
            "项目主题保存与重新打开",
            updated.get("topic") == "生成式 AI 与研究生学术写作（已保存）"
            and reopened.get("topic") == updated.get("topic"),
            "topic=%s" % reopened.get("topic"),
        )

        first_upload = upload_ris(
            base_url,
            project_id,
            [
                ("selftest-utf8.ris", utf8_ris.encode("utf-8")),
                ("selftest-gbk.ris", gbk_ris.encode("gb18030")),
            ],
        )
        totals = first_upload.get("totals", {})
        checks.check(
            "RIS 多记录 / 多文件入库",
            totals.get("files") == 2
            and totals.get("records") == 6
            and totals.get("imported") == 4,
            "files=%(files)s records=%(records)s imported=%(imported)s" % totals,
        )
        checks.check(
            "DOI 与标题+年份去重",
            totals.get("duplicates") == 2,
            "duplicates=%s" % totals.get("duplicates"),
        )
        encodings = [item.get("encoding") for item in first_upload.get("files", [])]
        checks.check(
            "UTF-8 / GB18030 编码识别",
            encodings == ["UTF-8", "GB18030/GBK"],
            "encodings=%s" % encodings,
        )

        library = json_request(
            base_url, "GET", "/api/projects/%s/papers" % project_id
        )
        checks.check(
            "文献库计数与去重结果",
            library.get("total") == 4
            and library.get("missing_abstract") == 1
            and library.get("with_doi") == 3,
            "total=%s missing=%s with_doi=%s"
            % (
                library.get("total"),
                library.get("missing_abstract"),
                library.get("with_doi"),
            ),
        )

        titles = [paper.get("title", "") for paper in library.get("items", [])]
        checks.check(
            "GBK 中文无乱码",
            "学术写作中的生成式人工智能使用边界研究" in titles,
            "中文标题存在=%s"
            % ("学术写作中的生成式人工智能使用边界研究" in titles),
        )

        by_title = {paper.get("title"): paper for paper in library.get("items", [])}
        english = by_title.get(
            "Generative AI Feedback in Graduate Academic Writing", {}
        )
        checks.check(
            "字段映射（TI/AU/PY/JO/AB/KW/DO）",
            english.get("authors") == ["Chen, Wei", "Smith, Anna"]
            and english.get("year") == "2024"
            and english.get("journal") == "Studies in Higher Education"
            and "generative AI feedback" in english.get("abstract", "")
            and english.get("keywords") == ["generative AI", "feedback"]
            and english.get("doi") == "10.1000/selftest.001",
            "year=%s, authors=%s, doi=%s"
            % (english.get("year"), english.get("authors"), english.get("doi")),
        )

        missing_items = json_request(
            base_url,
            "GET",
            "/api/projects/%s/papers?filter=missing_abstract" % project_id,
        ).get("items", [])
        checks.check(
            "缺摘要标记与预览字段",
            len(missing_items) == 1
            and missing_items[0].get("missing_abstract") is True
            and missing_items[0].get("abstract") == "",
            "缺摘要=%d, title=%s"
            % (
                len(missing_items),
                missing_items[0].get("title") if missing_items else "—",
            ),
        )

        preview = json_request(
            base_url,
            "GET",
            "/api/projects/%s/papers/%s"
            % (project_id, english.get("id", "")),
        )
        checks.check(
            "文献预览接口",
            preview.get("id") == english.get("id")
            and preview.get("source_type") == "RIS",
            "id=%s, source_file=%s"
            % (preview.get("id"), preview.get("source_filename")),
        )

        search = json_request(
            base_url,
            "GET",
            "/api/projects/%s/papers?%s"
            % (project_id, urlencode({"q": "学术写作"})),
        )
        checks.check(
            "文献搜索",
            search.get("filtered_total") == 2,
            "filtered_total=%s, titles=%s"
            % (
                search.get("filtered_total"),
                [item.get("title") for item in search.get("items", [])],
            ),
        )

        doi_filter = json_request(
            base_url,
            "GET",
            "/api/projects/%s/papers?filter=with_doi" % project_id,
        )
        checks.check(
            "文献筛选（含 DOI）",
            doi_filter.get("filtered_total") == 3,
            "filtered_total=%s" % doi_filter.get("filtered_total"),
        )

        repeat_upload = upload_ris(
            base_url,
            project_id,
            [("selftest-utf8.ris", utf8_ris.encode("utf-8"))],
        )
        repeat_totals = repeat_upload.get("totals", {})
        checks.check(
            "重复上传不重复计数",
            repeat_totals.get("imported") == 0
            and repeat_totals.get("duplicates") == 5
            and json_request(
                base_url, "GET", "/api/projects/%s/papers" % project_id
            ).get("total")
            == 4,
            "imported=%s duplicates=%s"
            % (repeat_totals.get("imported"), repeat_totals.get("duplicates")),
        )

        deleted = json_request(
            base_url,
            "DELETE",
            "/api/projects/%s/papers/%s"
            % (project_id, missing_items[0]["id"]),
        )
        after_delete = json_request(
            base_url, "GET", "/api/projects/%s/papers" % project_id
        )
        checks.check(
            "删除文献并同步计数",
            deleted.get("ok") is True
            and after_delete.get("total") == 3
            and after_delete.get("missing_abstract") == 0,
            "total=%s missing=%s"
            % (after_delete.get("total"), after_delete.get("missing_abstract")),
        )

        stop_process(first_process)
        first_process = None

        second_process, restarted_base = start_server(data_dir, second_log)
        persisted_projects = json_request(
            restarted_base, "GET", "/api/projects"
        ).get("items", [])
        persisted_library = json_request(
            restarted_base, "GET", "/api/projects/%s/papers" % project_id
        )
        checks.check(
            "重启后项目与主题恢复",
            len(persisted_projects) == 1
            and persisted_projects[0].get("id") == project_id
            and persisted_projects[0].get("topic")
            == "生成式 AI 与研究生学术写作（已保存）",
            "projects=%d, topic=%s"
            % (
                len(persisted_projects),
                persisted_projects[0].get("topic") if persisted_projects else "—",
            ),
        )
        checks.check(
            "重启后文献库恢复",
            persisted_library.get("total") == 3
            and persisted_library.get("missing_abstract") == 0,
            "total=%s missing=%s"
            % (
                persisted_library.get("total"),
                persisted_library.get("missing_abstract"),
            ),
        )
    except Exception:
        print("\n--- 服务日志（最后 30 行）---")
        print(log_tail(first_log))
        if second_log.exists():
            print("\n--- 重启服务日志（最后 30 行）---")
            print(log_tail(second_log))
        raise
    finally:
        stop_process(first_process)
        stop_process(second_process)

    if checks.failed:
        print("\n--- 服务日志（最后 30 行）---")
        print(log_tail(first_log))
        if second_log.exists():
            print("\n--- 重启服务日志（最后 30 行）---")
            print(log_tail(second_log))


def main() -> int:
    print("文献缺口挖掘助手 MVP v0.1 · 开发自测")
    print("说明：本脚本仅用于 Dev 自检，不替代 Test / Accept 验收。")
    print("=" * 78)
    checks = Checks()
    with tempfile.TemporaryDirectory(prefix="litgap-selftest-") as temp_dir:
        try:
            run(checks, Path(temp_dir))
        except Exception as exc:
            checks.failed += 1
            print("FAIL  %-46s %s" % ("自测执行", exc))
    print("=" * 78)
    print("结果：%d 项通过，%d 项失败。" % (checks.passed, checks.failed))
    if checks.failed:
        print("状态：DEVELOPMENT SELF-TEST FAILED（不代表验收结论）")
        return 1
    print("状态：DEVELOPMENT SELF-TEST PASSED（不代表验收结论）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
