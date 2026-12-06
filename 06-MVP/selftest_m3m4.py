#!/usr/bin/env python3
"""Development self-test for M3 (LLM/privacy/audit) and M4 (4D/matrix).

Version: v0.1 (new in this round)

This is a Dev self-check, NOT a Test/Accept acceptance report. It never calls a
real external LLM. Stub mode is used for the extraction path; the privacy gate
for a real provider is exercised before any network request would be made.

Run:
    python3 06-MVP/selftest_m3m4.py
"""

import json
import os
import socket
import stat
import subprocess
import sys
import tempfile
import time
import unicodedata
import uuid
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

import dimensions

MVP_DIR = Path(__file__).resolve().parent
APP_PATH = MVP_DIR / "app.py"
HOST = "127.0.0.1"
OPENER = build_opener(ProxyHandler({}))
FAKE_KEY = "selftest-secret-key-do-not-log-7f2a"


class Checks:
    def __init__(self):
        self.passed = 0
        self.failed = 0

    def check(self, name: str, condition: bool, actual: str) -> None:
        if condition:
            self.passed += 1
            print("PASS  %-48s %s" % (name, actual))
        else:
            self.failed += 1
            print("FAIL  %-48s %s" % (name, actual))


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((HOST, 0))
        return sock.getsockname()[1]


def raw_request(
    base_url: str,
    method: str,
    path: str,
    payload: Optional[bytes] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout: float = 20.0,
) -> Tuple[int, Dict[str, str], bytes]:
    request = Request(base_url + path, data=payload, method=method)
    request.add_header("User-Agent", "LitGapMVP-M3M4-SelfTest/0.1")
    for name, value in (headers or {}).items():
        request.add_header(name, value)
    try:
        with OPENER.open(request, timeout=timeout) as response:
            return response.status, dict(response.headers), response.read()
    except HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read()


def json_call(
    base_url: str,
    method: str,
    path: str,
    payload: Optional[Dict] = None,
    expected: int = 200,
) -> Dict:
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    status, _, body = raw_request(base_url, method, path, data, headers)
    if status != expected:
        raise RuntimeError(
            "%s %s -> HTTP %s，期望 %s：%s"
            % (method, path, status, expected, body.decode("utf-8", "replace"))
        )
    return json.loads(body.decode("utf-8")) if body else {}


def wait_for_health(
    base_url: str, process: subprocess.Popen, timeout: float = 12.0
) -> Dict:
    deadline = time.time() + timeout
    last_error = ""
    while time.time() < deadline:
        if process.poll() is not None:
            raise RuntimeError("服务进程提前退出，退出码 %s。" % process.returncode)
        try:
            status, _, body = raw_request(
                base_url, "GET", "/api/health", timeout=1.0
            )
            if status == 200:
                return json.loads(body.decode("utf-8"))
            last_error = "HTTP %s" % status
        except (URLError, ConnectionError, OSError, ValueError) as exc:
            last_error = str(exc)
        time.sleep(0.15)
    raise RuntimeError("健康检查超时：%s" % last_error)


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


def start_server(
    data_dir: Path, log_path: Path
) -> Tuple[subprocess.Popen, str]:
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
            raise RuntimeError("健康检查失败：%s" % health)
    except Exception:
        stop_process(process)
        raise
    return process, base_url


def log_tail(log_path: Path, lines: int = 40) -> str:
    try:
        content = log_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "（日志不可读）"
    return "\n".join(content.splitlines()[-lines:])


def build_multipart(files: List[Tuple[str, bytes]]) -> Tuple[bytes, str]:
    boundary = "----LitGapM3M4" + uuid.uuid4().hex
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


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFKC", value or "").casefold()
    return " ".join(value.split())


def fixture_ris() -> bytes:
    text = """TY  - JOUR
TI  - A Quasi-Experimental Study of Generative AI Feedback for Graduate Academic Writers
AU  - Chen, Wei
AU  - Smith, Anna
PY  - 2024
JO  - Studies in Higher Education
AB  - This quasi-experimental study used a survey questionnaire with graduate writers to examine feedback revision.
KW  - generative AI
KW  - feedback
DO  - 10.1000/m3m4.001
ER  -
TY  - JOUR
TI  - 生成式人工智能对研究生学术写作的影响
AU  - 张敏
PY  - 2023
JO  - 研究生教育研究
KW  - 生成式人工智能
KW  - 学术写作
DO  - 10.1000/m3m4.002
ER  -
TY  - JOUR
TI  - Interview Study on Academic Writing Feedback
AU  - Lee, Kim
PY  - 2022
JO  - Journal of Academic Support
AB  - We conducted interviews with academic writers about revision feedback.
KW  - interviews
DO  - 10.1000/m3m4.003
ER  -
"""
    return text.encode("utf-8")


def labels_of(record: Dict) -> Dict[str, str]:
    dims = record.get("dimensions") or {}
    return {
        key: (dims.get(key) or {}).get("label", "")
        for key in dimensions.DIMENSION_KEYS
    }


def evidence_is_valid(record: Dict) -> bool:
    for key in dimensions.DIMENSION_KEYS:
        dim = (record.get("dimensions") or {}).get(key) or {}
        if dim.get("evidence_status") != "verified":
            continue
        field = dim.get("evidence_field", "")
        quote = dim.get("evidence_quote", "")
        paper = record.get("paper") or {}
        if field == "title":
            source = paper.get("title", "")
        elif field == "abstract":
            source = paper.get("abstract", "")
        elif field == "keywords":
            source = "；".join(paper.get("keywords") or [])
        else:
            return False
        if not quote or normalize(quote) not in normalize(source):
            return False
    return True


def run(checks: Checks, temp_root: Path) -> None:
    data_dir = temp_root / "data"
    first_log = temp_root / "server-1.log"
    second_log = temp_root / "server-2.log"
    first_process = None
    second_process = None
    try:
        first_process, base_url = start_server(data_dir, first_log)
        health = json_call(base_url, "GET", "/api/health")
        checks.check(
            "服务版本与健康检查",
            health.get("ok") is True and health.get("version") == "0.2",
            json.dumps(health, ensure_ascii=False),
        )

        project = json_call(
            base_url,
            "POST",
            "/api/projects",
            {
                "name": "M3M4 自测项目",
                "topic": "生成式 AI 与研究生学术写作",
                "research_question": "四维标签是否有证据？",
            },
            expected=201,
        )
        project_id = project["id"]
        utf8_ris = fixture_ris()
        body, content_type = build_multipart(
            [("m3m4-selftest.ris", utf8_ris)]
        )
        status, _, upload_body = raw_request(
            base_url,
            "POST",
            "/api/projects/%s/ris" % project_id,
            body,
            {"Content-Type": content_type},
        )
        upload = json.loads(upload_body.decode("utf-8"))
        checks.check(
            "测试 RIS 导入",
            status == 200
            and upload.get("totals", {}).get("records") == 3
            and upload.get("totals", {}).get("imported") == 3,
            json.dumps(upload.get("totals"), ensure_ascii=False),
        )

        config = json_call(base_url, "GET", "/api/llm/config")
        checks.check(
            "默认 Stub 与 Key 未配置",
            config.get("provider") == "stub"
            and config.get("is_stub") is True
            and config.get("api_key_configured") is False
            and "api_key" not in config,
            "provider=%s key=%s"
            % (config.get("provider"), config.get("api_key_configured")),
        )

        stub_test = json_call(base_url, "POST", "/api/llm/test")
        checks.check(
            "Stub 连接测试（无外部调用）",
            stub_test.get("ok") is True
            and stub_test.get("is_stub") is True
            and "Stub" in stub_test.get("message", ""),
            stub_test.get("message", ""),
        )

        saved = json_call(
            base_url,
            "POST",
            "/api/llm/config",
            {
                "provider": "openai_compatible",
                "base_url": "http://127.0.0.1:9/v1",
                "model": "selftest-model",
                "timeout_seconds": 5,
                "max_output_tokens": 128,
                "max_papers_per_run": 10,
                "budget_usd": 0,
                "input_price_per_million": 0,
                "output_price_per_million": 0,
                "redact_authors": True,
                "redact_journal": True,
                "api_key": FAKE_KEY,
            },
        )
        response_text = json.dumps(saved, ensure_ascii=False)
        secret_path = data_dir / "llm_secrets.json"
        file_exists = secret_path.is_file()
        file_mode = (
            stat.S_IMODE(secret_path.stat().st_mode) if file_exists else 0
        )
        db_bytes = b""
        for db_file in data_dir.glob("litgap.sqlite3*"):
            db_bytes += db_file.read_bytes()
        checks.check(
            "Key 不回显、不写入数据库",
            saved.get("api_key_configured") is True
            and FAKE_KEY not in response_text
            and "api_key" not in saved
            and FAKE_KEY.encode("utf-8") not in db_bytes,
            "configured=%s, secret_file=%s"
            % (saved.get("api_key_configured"), file_exists),
        )
        checks.check(
            "Key 文件权限 0600",
            file_exists and (os.name == "nt" or file_mode == 0o600),
            "mode=%s" % oct(file_mode),
        )

        consent = json_call(base_url, "GET", "/api/privacy/consent")
        checks.check(
            "初始隐私同意未生效",
            consent.get("accepted") is False,
            "accepted=%s" % consent.get("accepted"),
        )

        status, _, consent_gate_body = raw_request(
            base_url,
            "POST",
            "/api/projects/%s/analyze" % project_id,
            json.dumps(
                {"scope": "pending", "confirm_rerun": False}
            ).encode("utf-8"),
            {"Content-Type": "application/json; charset=utf-8"},
        )
        consent_gate = json.loads(consent_gate_body.decode("utf-8"))
        checks.check(
            "真实 Provider 未同意即拒绝",
            status == 428 and consent_gate.get("code") == "consent_required",
            "HTTP %s, code=%s"
            % (status, consent_gate.get("code")),
        )

        accepted = json_call(
            base_url, "POST", "/api/privacy/consent"
        )
        active_config = json_call(base_url, "GET", "/api/llm/config")
        checks.check(
            "隐私同意记录与读取",
            accepted.get("accepted") is True
            and active_config.get("consent", {}).get("accepted") is True,
            "accepted_at=%s" % accepted.get("accepted_at"),
        )
        privacy = json_call(base_url, "GET", "/api/llm/privacy")
        checks.check(
            "隐私范围包含用途/字段/留存/脱敏",
            "四维" in privacy.get("purpose", "")
            and "标题" in privacy.get("sent_fields", [])
            and bool(privacy.get("retention"))
            and privacy.get("authors_redacted") is True,
            "fields=%s" % privacy.get("sent_fields"),
        )

        cleared = json_call(base_url, "DELETE", "/api/llm/key")
        checks.check(
            "清除 Key 且文件删除",
            cleared.get("api_key_configured") is False
            and not secret_path.exists(),
            "configured=%s, exists=%s"
            % (cleared.get("api_key_configured"), secret_path.exists()),
        )
        reset = json_call(
            base_url,
            "POST",
            "/api/llm/config",
            {
                "provider": "stub",
                "base_url": "https://api.openai.com/v1",
                "model": "gpt-4o-mini",
                "timeout_seconds": 60,
                "max_output_tokens": 800,
                "max_papers_per_run": 10,
                "budget_usd": 0,
                "input_price_per_million": 0,
                "output_price_per_million": 0,
                "redact_authors": True,
                "redact_journal": True,
            },
        )
        reset_config = json_call(base_url, "GET", "/api/llm/config")
        revoked = json_call(
            base_url, "DELETE", "/api/privacy/consent"
        )
        checks.check(
            "发送范围变更自动撤销同意且可显式撤销",
            reset.get("provider") == "stub"
            and reset_config.get("consent", {}).get("accepted") is False
            and revoked.get("accepted") is False
            and bool(revoked.get("revoked_at")),
            "provider=%s, auto_revoked=%s, explicit=%s"
            % (
                reset.get("provider"),
                reset_config.get("consent", {}).get("accepted"),
                revoked.get("accepted"),
            ),
        )

        run_result = json_call(
            base_url,
            "POST",
            "/api/projects/%s/analyze" % project_id,
            {"scope": "pending", "confirm_rerun": False},
        )
        analysis_run = run_result.get("run", {})
        checks.check(
            "Stub 四维抽取并明确标注",
            analysis_run.get("status") == "completed"
            and analysis_run.get("is_stub") is True
            and analysis_run.get("success_count") == 3,
            "status=%s success=%s stub=%s"
            % (
                analysis_run.get("status"),
                analysis_run.get("success_count"),
                analysis_run.get("is_stub"),
            ),
        )

        dimension_payload = json_call(
            base_url,
            "GET",
            "/api/projects/%s/dimensions" % project_id,
        )
        records = dimension_payload.get("items", [])
        checks.check(
            "四维结果持久化记录数",
            len(records) == 3,
            "records=%d" % len(records),
        )
        by_title = {
            (record.get("paper") or {}).get("title", ""): record
            for record in records
        }
        english = by_title.get(
            "A Quasi-Experimental Study of Generative AI Feedback for Graduate Academic Writers",
            {},
        )
        chinese = by_title.get("生成式人工智能对研究生学术写作的影响", {})
        labels = labels_of(english)
        all_valid_labels = all(
            labels.get(key) in dimensions.ALLOWED_LABELS[key]
            for key in dimensions.DIMENSION_KEYS
        )
        checks.check(
            "受控词表标签与 Stub 结果",
            all_valid_labels
            and labels.get("method") == "准实验研究"
            and labels.get("object") == "研究生"
            and labels.get("scenario") == "写作反馈"
            and labels.get("data") == "问卷数据",
            "labels=%s" % labels,
        )
        checks.check(
            "证据可在 RIS 字段核验",
            evidence_is_valid(english) and evidence_is_valid(chinese),
            "english=%s chinese=%s"
            % (evidence_is_valid(english), evidence_is_valid(chinese)),
        )
        checks.check(
            "缺摘要记录被标低置信",
            (chinese.get("paper") or {}).get("missing_abstract") is True
            and chinese.get("analysis_status") == "low_confidence"
            and (chinese.get("dimensions") or {}).get("method", {}).get(
                "evidence_status"
            )
            in {"missing", "invalid"},
            "status=%s, missing_abstract=%s"
            % (
                chinese.get("analysis_status"),
                (chinese.get("paper") or {}).get("missing_abstract"),
            ),
        )

        matrix = json_call(
            base_url, "GET", "/api/projects/%s/matrix" % project_id
        )
        sum_cells = sum(cell.get("count", 0) for cell in matrix.get("cells", []))
        gaps_ok = all(cell.get("count") == 0 for cell in matrix.get("gaps", []))
        checks.check(
            "覆盖矩阵计数与清单同源",
            matrix.get("analyzed_total") == 3
            and matrix.get("filtered_count") == 3
            and sum_cells == 3
            and gaps_ok
            and matrix.get("gap_count") == matrix.get("total_combinations") - 3,
            "analyzed=%s filtered=%s sum_cells=%s gaps=%s"
            % (
                matrix.get("analyzed_total"),
                matrix.get("filtered_count"),
                sum_cells,
                matrix.get("gap_count"),
            ),
        )
        scenario_matrix = json_call(
            base_url,
            "GET",
            "/api/projects/%s/matrix?%s"
            % (project_id, urlencode({"scenario": "写作反馈"})),
        )
        scenario_sum = sum(
            cell.get("count", 0) for cell in scenario_matrix.get("cells", [])
        )
        checks.check(
            "场景切片过滤",
            scenario_matrix.get("filtered_count") == 2
            and scenario_sum == 2
            and scenario_matrix.get("gap_count")
            == scenario_matrix.get("total_combinations") - 2,
            "filtered=%s sum=%s"
            % (scenario_matrix.get("filtered_count"), scenario_sum),
        )
        data_matrix = json_call(
            base_url,
            "GET",
            "/api/projects/%s/matrix?%s"
            % (project_id, urlencode({"data": "问卷数据"})),
        )
        data_sum = sum(
            cell.get("count", 0) for cell in data_matrix.get("cells", [])
        )
        checks.check(
            "数据切片过滤",
            data_matrix.get("filtered_count") == 1
            and data_sum == 1
            and data_matrix.get("gap_count")
            == data_matrix.get("total_combinations") - 1,
            "filtered=%s sum=%s"
            % (data_matrix.get("filtered_count"), data_sum),
        )

        chinese_labels = labels_of(chinese)
        chinese_labels["method"] = "访谈研究"
        manual = json_call(
            base_url,
            "PATCH",
            "/api/projects/%s/papers/%s/dimensions"
            % (project_id, chinese.get("paper_id")),
            chinese_labels,
        )
        updated_chinese = manual.get("record", {})
        checks.check(
            "人工校正标签并解绑证据",
            manual.get("changed") == 1
            and labels_of(updated_chinese).get("method") == "访谈研究"
            and (updated_chinese.get("dimensions") or {})
            .get("method", {})
            .get("source")
            == "manual",
            "changed=%s method=%s"
            % (
                manual.get("changed"),
                labels_of(updated_chinese).get("method"),
            ),
        )

        history = json_call(
            base_url,
            "GET",
            "/api/projects/%s/dimensions/history?paper_id=%s"
            % (project_id, chinese.get("paper_id")),
        ).get("items", [])
        checks.check(
            "旧标签可追溯",
            len(history) >= 1
            and history[0].get("changed_by") == "user"
            and any(
                (item.get("old_dimensions") or {})
                .get("method", {})
                .get("label")
                == "其他"
                for item in history
            ),
            "history=%d, latest=%s"
            % (
                len(history),
                history[0].get("changed_by") if history else "—",
            ),
        )

        status, _, rerun_body = raw_request(
            base_url,
            "POST",
            "/api/projects/%s/analyze" % project_id,
            json.dumps(
                {"scope": "all", "confirm_rerun": False}
            ).encode("utf-8"),
            {"Content-Type": "application/json; charset=utf-8"},
        )
        rerun_error = json.loads(rerun_body.decode("utf-8"))
        checks.check(
            "重跑需显式确认",
            status == 409
            and rerun_error.get("code") == "rerun_confirmation_required",
            "HTTP %s, code=%s" % (status, rerun_error.get("code")),
        )
        rerun = json_call(
            base_url,
            "POST",
            "/api/projects/%s/analyze" % project_id,
            {"scope": "all", "confirm_rerun": True},
        )
        rerun_history = json_call(
            base_url,
            "GET",
            "/api/projects/%s/dimensions/history?paper_id=%s"
            % (project_id, chinese.get("paper_id")),
        ).get("items", [])
        checks.check(
            "确认重跑并记录修订",
            rerun.get("run", {}).get("success_count") == 3
            and len(rerun_history) >= 2
            and rerun_history[0].get("changed_by") == "rerun",
            "success=%s history=%d latest=%s"
            % (
                rerun.get("run", {}).get("success_count"),
                len(rerun_history),
                rerun_history[0].get("changed_by") if rerun_history else "—",
            ),
        )

        audit = json_call(
            base_url, "GET", "/api/llm/audit?limit=100"
        ).get("items", [])
        audit_text = json.dumps(audit, ensure_ascii=False)
        checks.check(
            "审计日志含模型/版本/Token/模式",
            len(audit) >= 7
            and all(item.get("prompt_version") for item in audit)
            and any(item.get("is_stub") is True for item in audit)
            and FAKE_KEY not in audit_text,
            "entries=%d" % len(audit),
        )

        cleared_audit = json_call(
            base_url, "DELETE", "/api/llm/audit"
        )
        after_clear = json_call(
            base_url, "GET", "/api/llm/audit?limit=100"
        ).get("items", [])
        checks.check(
            "审计日志可清除",
            cleared_audit.get("ok") is True and len(after_clear) == 0,
            "deleted=%s remaining=%s"
            % (cleared_audit.get("deleted"), len(after_clear)),
        )
        json_call(base_url, "POST", "/api/llm/test")
        stop_process(first_process)
        first_process = None

        second_process, restarted = start_server(data_dir, second_log)
        restarted_dims = json_call(
            restarted,
            "GET",
            "/api/projects/%s/dimensions" % project_id,
        )
        restarted_matrix = json_call(
            restarted,
            "GET",
            "/api/projects/%s/matrix" % project_id,
        )
        restarted_config = json_call(
            restarted, "GET", "/api/llm/config"
        )
        restarted_audit = json_call(
            restarted, "GET", "/api/llm/audit?limit=100"
        ).get("items", [])
        restarted_history = json_call(
            restarted,
            "GET",
            "/api/projects/%s/dimensions/history?paper_id=%s"
            % (project_id, chinese.get("paper_id")),
        ).get("items", [])
        checks.check(
            "重启后标签/矩阵/设置/修订/审计恢复",
            len(restarted_dims.get("items", [])) == 3
            and restarted_matrix.get("analyzed_total") == 3
            and restarted_config.get("provider") == "stub"
            and restarted_config.get("api_key_configured") is False
            and len(restarted_history) >= 2
            and len(restarted_audit) == 1,
            "dims=%s analyzed=%s provider=%s history=%s audit=%s"
            % (
                len(restarted_dims.get("items", [])),
                restarted_matrix.get("analyzed_total"),
                restarted_config.get("provider"),
                len(restarted_history),
                len(restarted_audit),
            ),
        )
        checks.check(
            "重启后撤销状态保留",
            restarted_config.get("consent", {}).get("accepted") is False
            and bool(restarted_config.get("consent", {}).get("revoked_at")),
            "consent=%s" % (restarted_config.get("consent"),),
        )

        valid_paper = {
            "title": "Evidence Test",
            "abstract": "A verified sentence exists here.",
            "keywords": ["evidence"],
        }
        valid_status, _ = dimensions.verify_evidence(
            valid_paper, "abstract", "verified sentence"
        )
        invalid_status, _ = dimensions.verify_evidence(
            valid_paper, "abstract", "invented sentence not in source"
        )
        checks.check(
            "证据子串拒绝机制",
            valid_status == "verified" and invalid_status == "invalid",
            "valid=%s invalid=%s" % (valid_status, invalid_status),
        )

        privacy_paper = {
            "title": "Privacy Test",
            "authors": ["Author One"],
            "journal": "Sensitive Journal",
            "abstract": "A private abstract.",
            "keywords": ["privacy"],
            "doi": "10.1000/private",
            "year": "2024",
        }
        redacted_system, redacted_user = dimensions.build_messages(
            privacy_paper,
            {"redact_authors": True, "redact_journal": True},
        )
        unredacted_system, unredacted_user = dimensions.build_messages(
            privacy_paper,
            {"redact_authors": False, "redact_journal": False},
        )
        checks.check(
            "脱敏提示词省略作者/期刊/DOI",
            "Author One" not in redacted_user
            and "Sensitive Journal" not in redacted_user
            and "10.1000/private" not in redacted_user
            and "Author One" in unredacted_user
            and "Sensitive Journal" in unredacted_user
            and "不可信数据" in redacted_system
            and "data_is_untrusted" in redacted_user,
            "redacted_ok=%s, unredacted_ok=%s"
            % (
                "Author One" not in redacted_user,
                "Author One" in unredacted_user,
            ),
        )
    except Exception:
        print("\n--- 服务日志（最后 40 行）---")
        print(log_tail(first_log))
        if second_log.exists():
            print("\n--- 重启服务日志（最后 40 行）---")
            print(log_tail(second_log))
        raise
    finally:
        stop_process(first_process)
        stop_process(second_process)


def main() -> int:
    print("文献缺口挖掘助手 MVP v0.2 · M3/M4 开发自测")
    print("说明：Dev 自检，不替代 Test/Accept；不调用真实外部 LLM。")
    print("=" * 82)
    checks = Checks()
    with tempfile.TemporaryDirectory(prefix="litgap-m3m4-selftest-") as temp_dir:
        try:
            run(checks, Path(temp_dir))
        except Exception as exc:
            checks.failed += 1
            print("FAIL  %-48s %s" % ("自测执行", exc))
    print("=" * 82)
    print("结果：%d 项通过，%d 项失败。" % (checks.passed, checks.failed))
    if checks.failed:
        print("状态：DEVELOPMENT SELF-TEST FAILED（不代表验收结论）")
        return 1
    print("状态：DEVELOPMENT SELF-TEST PASSED（不代表验收结论）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
