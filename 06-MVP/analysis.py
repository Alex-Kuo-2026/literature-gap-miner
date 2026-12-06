"""M4 orchestration: four-dimension extraction, validation, runs, and matrix.

Version: v0.1 (new in this round)

Only RIS metadata is sent to a configured LLM. Candidate research gaps and
reports remain intentionally out of scope for M4.
"""

import copy
import time
from typing import Dict, List, Optional, Tuple

import dimensions
import llm_client

PRIVACY_POLICY_VERSION = "m3-v1"


class AnalysisError(Exception):
    def __init__(
        self,
        message: str,
        status: int = 400,
        code: str = "analysis_error",
        details: Optional[Dict] = None,
        errors: Optional[List[str]] = None,
    ):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code
        self.details = details or {}
        self.errors = errors or []


def privacy_scope(settings: Dict, consent: Dict, policy_version: str) -> Dict:
    fields = ["标题", "摘要", "关键词", "年份"]
    if not settings.get("redact_authors", True):
        fields.append("作者")
    if not settings.get("redact_journal", True):
        fields.append("期刊")
    return {
        "policy_version": policy_version,
        "purpose": "对 RIS 文献做方法/对象/场景/数据四维受控词表标注并定位摘要/关键词字段证据。",
        "provider": settings.get("provider"),
        "base_url": settings.get("base_url"),
        "model": settings.get("model"),
        "sent_fields": fields,
        "not_sent": ["DOI", "RIS 文件名", "数据库路径", "API Key"],
        "retention": (
            "文献内容会发送到用户配置的 OpenAI-compatible 服务商；"
            "第三方留存策略由其自身条款决定。本工具只保存四维标签、"
            "核验后的证据、运行元数据与审计摘要，不保存完整请求正文。"
        ),
        "stub_note": (
            "当前为 Stub 开发模式：不发送任何文献内容，不调用外部模型；"
            "结果仅用于流程自测，不是真实 AI 分析。"
            if settings.get("provider") == "stub"
            else ""
        ),
        "authors_redacted": bool(settings.get("redact_authors", True)),
        "journal_redacted": bool(settings.get("redact_journal", True)),
        "affiliations_note": "当前 RIS 解析不包含机构字段；不会发送机构信息。",
        "consent": consent,
    }


def _check_real_access(settings: Dict, api_key: str, consent: Dict) -> None:
    if not api_key:
        raise AnalysisError(
            "尚未保存 LLM API Key；真实调用不可用。可在设置页填写或切换 Stub。",
            400,
            "api_key_required",
        )
    if (
        not consent.get("accepted")
        or consent.get("policy_version") != PRIVACY_POLICY_VERSION
    ):
        raise AnalysisError(
            "真实 LLM 调用前必须同意当前隐私政策。请先阅读发送范围并记录同意。",
            428,
            "consent_required",
            details={"policy_version": PRIVACY_POLICY_VERSION},
        )


def _check_budget(database, settings: Dict) -> Tuple[float, List[str]]:
    warnings = []
    budget = float(settings.get("budget_usd", 0) or 0)
    spend = database.monthly_cost_spend()
    prices_configured = (
        float(settings.get("input_price_per_million", 0) or 0) > 0
        or float(settings.get("output_price_per_million", 0) or 0) > 0
    )
    if budget > 0 and not prices_configured:
        warnings.append(
            "已设置月度预算但未配置 Token 单价，无法估算费用；本次仍受单次文献上限约束。"
        )
    if budget > 0 and spend >= budget:
        raise AnalysisError(
            "本月审计估算费用已达到预算上限 $%.4f，已停止新的真实 LLM 调用。"
            % budget,
            429,
            "budget_exceeded",
            details={"budget_usd": budget, "spend_usd": round(spend, 6)},
        )
    return spend, warnings


def _run_warnings(settings: Dict) -> List[str]:
    warnings = []
    if settings.get("provider") == "stub":
        warnings.append(
            "当前为 Stub 模式：本地确定性规则，不是真实 AI；所有结果均标注 Stub。"
        )
    return warnings


def test_connection(
    database, settings: Dict, api_key: str, consent: Dict
) -> Dict:
    provider = settings.get("provider")
    model = (
        dimensions.STUB_MODEL
        if provider == "stub"
        else settings.get("model", "")
    )
    if provider == "stub":
        database.add_audit(
            operation="connection_test",
            provider="stub",
            model=model,
            prompt_version="stub-connection-v1",
            is_stub=True,
            success=True,
            input_summary="Stub 连接测试：未发送文献或外部数据。",
            output_summary="Stub 本地确定性模式可用。",
            cost_estimate=0.0,
            duration_ms=0,
        )
        return {
            "ok": True,
            "is_stub": True,
            "provider": "stub",
            "model": model,
            "message": "Stub 模式可用：不会访问外部服务，也不是真实 AI。",
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "cost_estimate": 0.0,
        }

    _check_real_access(settings, api_key, consent)
    _check_budget(database, settings)
    started = time.monotonic()
    try:
        response = llm_client.call_chat(
            settings,
            api_key,
            "你是连接测试端点。不要分析任何文献；只回复 OK。",
            "连接测试：请只回复 OK。此请求不包含任何文献内容。",
            timeout_seconds=min(int(settings.get("timeout_seconds", 60)), 30),
        )
        duration = int((time.monotonic() - started) * 1000)
        cost = llm_client.estimate_cost(
            settings, response["prompt_tokens"], response["completion_tokens"]
        )
        database.add_audit(
            operation="connection_test",
            provider=provider,
            model=settings.get("model", ""),
            prompt_version="connection-test-v1",
            is_stub=False,
            success=True,
            input_summary="连接测试：不包含文献内容。",
            output_summary=response["content"][:200],
            prompt_tokens=response["prompt_tokens"],
            completion_tokens=response["completion_tokens"],
            cost_estimate=cost,
            duration_ms=duration,
        )
        return {
            "ok": True,
            "is_stub": False,
            "provider": provider,
            "model": settings.get("model", ""),
            "message": "连接成功。测试请求未发送文献内容。",
            "prompt_tokens": response["prompt_tokens"],
            "completion_tokens": response["completion_tokens"],
            "cost_estimate": cost,
        }
    except llm_client.LLMError as exc:
        duration = int((time.monotonic() - started) * 1000)
        database.add_audit(
            operation="connection_test",
            provider=provider,
            model=settings.get("model", ""),
            prompt_version="connection-test-v1",
            is_stub=False,
            success=False,
            input_summary="连接测试：不包含文献内容。",
            error_message=exc.message,
            duration_ms=duration,
        )
        raise AnalysisError(exc.message, exc.status, exc.code)


def run_extraction(
    database,
    project_id: str,
    settings: Dict,
    api_key: str,
    scope: str = "pending",
    confirm_rerun: bool = False,
    consent: Optional[Dict] = None,
) -> Dict:
    if scope not in {"pending", "all"}:
        raise AnalysisError("scope 必须是 pending 或 all。", 400, "invalid_scope")
    if consent is None:
        consent = database.get_consent()
    project = database.get_project(project_id)
    papers_result = database.list_papers(project_id, "", "all")
    papers = papers_result.get("items", [])
    if not papers:
        raise AnalysisError("文献库为空，无法进行四维抽取。", 400, "no_papers")

    existing_records = database.list_dimensions(project_id)
    existing_map = {item["paper_id"]: item for item in existing_records}
    if scope == "all":
        if existing_map and not confirm_rerun:
            raise AnalysisError(
                "该项目已有四维标注。重新分析全部文献会覆盖当前标签，请确认后再执行。",
                409,
                "rerun_confirmation_required",
                details={
                    "analyzed_count": len(existing_map),
                    "paper_count": len(papers),
                },
            )
        targets = papers
    else:
        targets = [paper for paper in papers if paper["id"] not in existing_map]
        if not targets:
            raise AnalysisError(
                "所有文献都已有四维标注；如需覆盖请使用“重新分析全部”。",
                400,
                "nothing_to_analyze",
            )

    limit = int(settings.get("max_papers_per_run", 10))
    if len(targets) > limit:
        raise AnalysisError(
            "本次需分析 %d 篇，超过单次上限 %d 篇；请提高设置中的上限或分批处理。"
            % (len(targets), limit),
            400,
            "paper_limit_exceeded",
            details={"requested": len(targets), "limit": limit},
        )

    provider = settings.get("provider", "stub")
    is_stub = provider == "stub"
    if not is_stub:
        _check_real_access(settings, api_key, consent)
        spend, budget_warnings = _check_budget(database, settings)
    else:
        spend = 0.0
        budget_warnings = []

    model = dimensions.STUB_MODEL if is_stub else settings.get("model", "")
    prompt_version = (
        dimensions.STUB_PROMPT_VERSION
        if is_stub
        else dimensions.PROMPT_VERSION
    )
    run_id = database.create_analysis_run(
        project_id,
        provider,
        model,
        prompt_version,
        is_stub,
        scope,
        len(targets),
    )

    success_count = 0
    low_confidence_count = 0
    failure_count = 0
    input_tokens = 0
    output_tokens = 0
    costs: List[float] = []
    errors: List[str] = []
    warnings = _run_warnings(settings) + budget_warnings
    aborted_reason = ""
    budget = float(settings.get("budget_usd", 0) or 0)
    fatal_codes = {"auth", "configuration", "key", "consent", "rate_limit", "timeout", "network"}
    processed = 0

    for paper in targets:
        processed += 1
        started = time.monotonic()
        prompt_tokens = 0
        completion_tokens = 0
        estimated_cost: Optional[float] = None
        paper_warnings: List[str] = []
        try:
            if is_stub:
                extracted = dimensions.stub_extract(paper)
            else:
                paper_warnings = dimensions.input_truncation_warnings(paper)
                system_prompt, user_prompt = dimensions.build_messages(
                    paper, settings
                )
                response = llm_client.call_chat(
                    settings, api_key, system_prompt, user_prompt
                )
                prompt_tokens = response["prompt_tokens"]
                completion_tokens = response["completion_tokens"]
                estimated_cost = llm_client.estimate_cost(
                    settings, prompt_tokens, completion_tokens
                )
                extracted = dimensions.validate_model_json(
                    response["content"], paper, "llm"
                )

            analysis_status = extracted.get("analysis_status", "low_confidence")
            source = "stub" if is_stub else "llm"
            database.save_dimension_result(
                project_id,
                paper["id"],
                run_id,
                extracted["dimensions"],
                analysis_status,
                source,
                is_stub,
                model,
                prompt_version,
                changed_by="rerun" if paper["id"] in existing_map else "extraction",
                reason="自动四维抽取",
            )
            duration = int((time.monotonic() - started) * 1000)
            database.add_audit(
                operation="extract_dimensions",
                provider=provider,
                model=model,
                prompt_version=prompt_version,
                is_stub=is_stub,
                success=True,
                input_summary=dimensions.prompt_input_summary(paper, settings),
                output_summary=(
                    "labels=%s; evidence=%d/4; warnings=%d; truncated=%d"
                    % (
                        dimensions.summarize_dimensions(extracted["dimensions"]),
                        extracted.get("verified_dimensions", 0),
                        len(extracted.get("warnings", [])),
                        len(paper_warnings),
                    )
                ),
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                cost_estimate=estimated_cost if estimated_cost is not None else (0.0 if is_stub else None),
                duration_ms=duration,
                project_id=project_id,
                run_id=run_id,
            )
            success_count += 1
            if analysis_status != "verified":
                low_confidence_count += 1
            input_tokens += prompt_tokens
            output_tokens += completion_tokens
            if estimated_cost is not None:
                costs.append(estimated_cost)
                spend += estimated_cost
            warnings.extend(paper_warnings)
            warnings.extend(extracted.get("warnings", []))
        except llm_client.LLMError as exc:
            duration = int((time.monotonic() - started) * 1000)
            failure_count += 1
            message = "%s：%s" % (
                (paper.get("title") or "无标题")[:60],
                exc.message,
            )
            errors.append(message)
            database.add_audit(
                operation="extract_dimensions",
                provider=provider,
                model=model,
                prompt_version=prompt_version,
                is_stub=is_stub,
                success=False,
                input_summary=dimensions.prompt_input_summary(paper, settings),
                error_message=exc.message,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                cost_estimate=estimated_cost,
                duration_ms=duration,
                project_id=project_id,
                run_id=run_id,
            )
            if exc.code in fatal_codes:
                aborted_reason = exc.message
                break
        except ValueError as exc:
            duration = int((time.monotonic() - started) * 1000)
            failure_count += 1
            input_tokens += prompt_tokens
            output_tokens += completion_tokens
            if estimated_cost is not None:
                costs.append(estimated_cost)
                spend += estimated_cost
            message = "%s：%s" % (
                (paper.get("title") or "无标题")[:60],
                exc,
            )
            errors.append(message)
            database.add_audit(
                operation="extract_dimensions",
                provider=provider,
                model=model,
                prompt_version=prompt_version,
                is_stub=is_stub,
                success=False,
                input_summary=dimensions.prompt_input_summary(paper, settings),
                error_message=str(exc),
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                cost_estimate=estimated_cost,
                duration_ms=duration,
                project_id=project_id,
                run_id=run_id,
            )
        except Exception as exc:
            duration = int((time.monotonic() - started) * 1000)
            failure_count += 1
            input_tokens += prompt_tokens
            output_tokens += completion_tokens
            if estimated_cost is not None:
                costs.append(estimated_cost)
                spend += estimated_cost
            message = "%s：处理失败（%s）" % (
                (paper.get("title") or "无标题")[:60],
                type(exc).__name__,
            )
            errors.append(message)
            try:
                database.add_audit(
                    operation="extract_dimensions",
                    provider=provider,
                    model=model,
                    prompt_version=prompt_version,
                    is_stub=is_stub,
                    success=False,
                    input_summary=dimensions.prompt_input_summary(paper, settings),
                    error_message=message,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    cost_estimate=estimated_cost,
                    duration_ms=duration,
                    project_id=project_id,
                    run_id=run_id,
                )
            except Exception:
                pass

        if (
            not is_stub
            and budget > 0
            and estimated_cost is not None
            and spend >= budget
        ):
            aborted_reason = "达到月度预算上限，已停止后续真实 LLM 调用。"
            break

    unprocessed = max(0, len(targets) - success_count - failure_count)
    if unprocessed:
        failure_count += unprocessed
    if aborted_reason:
        warnings.append(aborted_reason)
    if success_count == 0 and failure_count:
        status = "failed"
    elif failure_count:
        status = "partial"
    else:
        status = "completed"
    error_message = ""
    if errors or aborted_reason:
        error_message = " | ".join(
            ([aborted_reason] if aborted_reason else []) + errors[:3]
        )[:1200]
    cost_total = round(sum(costs), 6) if costs else (0.0 if is_stub else None)
    run = database.finish_analysis_run(
        run_id,
        status,
        success_count,
        low_confidence_count,
        failure_count,
        input_tokens,
        output_tokens,
        cost_total,
        error_message,
    )
    return {
        "ok": status != "failed",
        "run": run,
        "warnings": _dedupe(warnings)[:20],
        "errors": errors[:20],
        "aborted_reason": aborted_reason,
    }


def _dedupe(items: List[str]) -> List[str]:
    seen = set()
    result = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def update_manual_dimensions(
    database, project_id: str, paper_id: str, labels: Dict[str, str]
) -> Dict:
    record = database.get_dimension(project_id, paper_id)
    old_dimensions = record["dimensions"]
    new_dimensions = copy.deepcopy(old_dimensions)
    changed_labels = []
    for key in dimensions.DIMENSION_KEYS:
        old = new_dimensions.get(key) or {}
        new_label = labels[key]
        if old.get("label") == new_label:
            continue
        changed_labels.append(dimensions.DIMENSION_LABELS[key])
        new_dimensions[key] = {
            "label": new_label,
            "source": "manual",
            "confidence": "manual",
            "evidence_field": "",
            "evidence_quote": "",
            "evidence_status": "manual",
            "warning": "用户人工校正；原 AI/Stub 证据已解绑，历史修订中保留旧标签。",
        }

    if not changed_labels:
        return {
            "record": record,
            "changed": 0,
            "history_written": False,
            "message": "标签没有变化。",
        }

    sources = {dim.get("source") for dim in new_dimensions.values()}
    if sources == {"manual"}:
        overall_source = "manual"
        analysis_status = "manual"
    elif "manual" in sources:
        overall_source = "mixed"
        statuses = {dim.get("evidence_status") for dim in new_dimensions.values()}
        analysis_status = (
            "low_confidence"
            if statuses.intersection({"missing", "invalid"})
            else "manual"
        )
    else:
        overall_source = record.get("source", "manual")
        statuses = {dim.get("evidence_status") for dim in new_dimensions.values()}
        analysis_status = (
            "verified"
            if statuses == {"verified"}
            else "low_confidence"
        )

    updated = database.save_dimension_result(
        project_id,
        paper_id,
        record.get("run_id"),
        new_dimensions,
        analysis_status,
        overall_source,
        bool(record.get("is_stub")),
        record.get("model", ""),
        record.get("prompt_version", ""),
        changed_by="user",
        reason="用户校正：" + "、".join(changed_labels),
    )
    return {
        "record": updated,
        "changed": len(changed_labels),
        "history_written": True,
        "message": "已保存人工校正，旧标签写入修订历史。",
    }


def build_matrix(
    database,
    project_id: str,
    scenario_filter: str = "",
    data_filter: str = "",
) -> Dict:
    if scenario_filter in {"all", None}:
        scenario_filter = ""
    if data_filter in {"all", None}:
        data_filter = ""
    options = dimensions.DIMENSION_OPTIONS
    if scenario_filter and scenario_filter not in options["scenario"]:
        raise AnalysisError("未知的场景筛选值。", 400, "invalid_filter")
    if data_filter and data_filter not in options["data"]:
        raise AnalysisError("未知的数据筛选值。", 400, "invalid_filter")

    project = database.get_project(project_id)
    records = database.list_dimensions(project_id)
    methods = options["method"]
    objects = options["object"]
    cell_map = {}
    for method in methods:
        for obj in objects:
            cell_map[(method, obj)] = {"paper_ids": [], "count": 0}

    filtered_count = 0
    low_confidence_filtered = 0
    source_counts: Dict[str, int] = {}
    for record in records:
        dims = record.get("dimensions") or {}
        scenario = (dims.get("scenario") or {}).get("label", "")
        data_value = (dims.get("data") or {}).get("label", "")
        if scenario_filter and scenario != scenario_filter:
            continue
        if data_filter and data_value != data_filter:
            continue
        method = (dims.get("method") or {}).get("label", "")
        obj = (dims.get("object") or {}).get("label", "")
        if method not in methods or obj not in objects:
            continue
        filtered_count += 1
        if record.get("analysis_status") == "low_confidence":
            low_confidence_filtered += 1
        source_counts[record.get("source", "unknown")] = (
            source_counts.get(record.get("source", "unknown"), 0) + 1
        )
        cell = cell_map[(method, obj)]
        cell["count"] += 1
        cell["paper_ids"].append(record["paper_id"])

    cells = []
    for method in methods:
        for obj in objects:
            data = cell_map[(method, obj)]
            cells.append(
                {
                    "method": method,
                    "object": obj,
                    "count": data["count"],
                    "paper_ids": data["paper_ids"],
                }
            )
    gaps = [cell for cell in cells if cell["count"] == 0]
    analyzed_total = len(records)
    return {
        "project_id": project_id,
        "paper_count": project["paper_count"],
        "analyzed_total": analyzed_total,
        "unanalyzed_count": max(0, project["paper_count"] - analyzed_total),
        "filtered_count": filtered_count,
        "low_confidence_filtered": low_confidence_filtered,
        "source_counts": source_counts,
        "scenario_filter": scenario_filter,
        "data_filter": data_filter,
        "filters": {
            "scenario": options["scenario"],
            "data": options["data"],
        },
        "methods": methods,
        "objects": objects,
        "cells": cells,
        "gaps": gaps,
        "gap_count": len(gaps),
        "total_combinations": len(cells),
    }
