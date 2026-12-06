"use strict";

/* M3/M4 UI layer — v0.1 (new in this round).
 *
 * Loads after app.js and reuses its shared project state and toast helpers.
 * Existing M1 API-key handling and UI files are not modified.
 */

const m34State = {
  config: null,
  consent: null,
  privacyScope: null,
  dimsResponse: null,
  dimensions: [],
  dimensionMap: new Map(),
  analysisState: null,
  matrix: null,
  analysisBusy: false,
  settingsBusy: false,
  analysisSeq: 0,
  matrixSeq: 0,
  evidenceSeq: 0,
  analysisProjectId: "",
  settingsReturnView: "topic",
};

function m34ById(id) {
  return document.getElementById(id);
}

const m34Refs = {
  settingsNavButton: m34ById("settingsNavButton"),
  settingsButton: m34ById("m34SettingsButton"),
  backToProjectButton: m34ById("m34BackToProjectButton"),
  refreshButton: m34ById("m34RefreshButton"),
  modeBanner: m34ById("m34ModeBanner"),
  modeDot: m34ById("m34ModeDot"),
  modeTitle: m34ById("m34ModeTitle"),
  modeDetail: m34ById("m34ModeDetail"),
  modeBadge: m34ById("m34ModeBadge"),
  projectName: m34ById("analysisProjectName"),
  paperCount: m34ById("analysisPaperCount"),
  missingCount: m34ById("analysisMissingCount"),
  statAnalyzed: m34ById("m34StatAnalyzed"),
  statAnalyzedSub: m34ById("m34StatAnalyzedSub"),
  statLow: m34ById("m34StatLow"),
  statGaps: m34ById("m34StatGaps"),
  runStatus: m34ById("m34RunStatus"),
  runMeta: m34ById("m34RunMeta"),
  analyzePendingButton: m34ById("m34AnalyzePendingButton"),
  analyzeAllButton: m34ById("m34AnalyzeAllButton"),
  analysisMessage: m34ById("m34AnalysisMessage"),
  scenarioFilter: m34ById("m34ScenarioFilter"),
  dataFilter: m34ById("m34DataFilter"),
  matrixState: m34ById("m34MatrixState"),
  matrixScroll: m34ById("m34MatrixScroll"),
  matrix: m34ById("m34Matrix"),
  matrixSummary: m34ById("m34MatrixSummary"),
  gapSummary: m34ById("m34GapSummary"),
  gapList: m34ById("m34GapList"),
  annotationCount: m34ById("m34AnnotationCount"),
  annotationEmpty: m34ById("m34AnnotationEmpty"),
  annotationWrap: m34ById("m34AnnotationWrap"),
  annotationBody: m34ById("m34AnnotationBody"),
  configForm: m34ById("llmConfigForm"),
  provider: m34ById("m34Provider"),
  stubNotice: m34ById("m34StubNotice"),
  baseUrl: m34ById("m34BaseUrl"),
  model: m34ById("m34Model"),
  timeout: m34ById("m34Timeout"),
  apiKey: m34ById("m34ApiKey"),
  keyStatus: m34ById("m34KeyStatus"),
  clearKeyButton: m34ById("m34ClearKeyButton"),
  maxOutput: m34ById("m34MaxOutput"),
  maxPapers: m34ById("m34MaxPapers"),
  budget: m34ById("m34Budget"),
  monthlySpend: m34ById("m34MonthlySpend"),
  inputPrice: m34ById("m34InputPrice"),
  outputPrice: m34ById("m34OutputPrice"),
  redactAuthors: m34ById("m34RedactAuthors"),
  redactJournal: m34ById("m34RedactJournal"),
  configError: m34ById("m34ConfigError"),
  configStatus: m34ById("m34ConfigStatus"),
  testButton: m34ById("m34TestConnectionButton"),
  saveButton: m34ById("m34SaveConfigButton"),
  configMode: m34ById("m34ConfigMode"),
  privacyStatus: m34ById("m34PrivacyStatus"),
  privacySummary: m34ById("m34PrivacySummary"),
  privacyDetailsButton: m34ById("m34PrivacyDetailsButton"),
  acceptConsentButton: m34ById("m34AcceptConsentButton"),
  revokeConsentButton: m34ById("m34RevokeConsentButton"),
  auditCount: m34ById("m34AuditCount"),
  clearAuditButton: m34ById("m34ClearAuditButton"),
  auditWrap: m34ById("m34AuditWrap"),
  auditEmpty: m34ById("m34AuditEmpty"),
  auditBody: m34ById("m34AuditBody"),
  privacyDialog: m34ById("privacyDialog"),
  privacyDialogBody: m34ById("m34PrivacyDialogBody"),
  privacyPolicyVersion: m34ById("m34PrivacyPolicyVersion"),
  consentCheckbox: m34ById("m34ConsentCheckbox"),
  consentError: m34ById("m34ConsentError"),
  consentAcceptButton: m34ById("m34ConsentAcceptButton"),
  cellDialog: m34ById("cellDialog"),
  cellTitle: m34ById("m34CellTitle"),
  cellSub: m34ById("m34CellSub"),
  cellBody: m34ById("m34CellBody"),
  evidenceDialog: m34ById("evidenceDialog"),
  evidenceTitle: m34ById("m34EvidenceTitle"),
  evidenceSub: m34ById("m34EvidenceSub"),
  evidenceBody: m34ById("m34EvidenceBody"),
};

function m34Project() {
  try {
    return typeof state !== "undefined" && state.project ? state.project : null;
  } catch (error) {
    return null;
  }
}

function m34CurrentView() {
  try {
    return typeof state !== "undefined" && state.view ? state.view : "topic";
  } catch (error) {
    return "topic";
  }
}

function m34El(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function m34Append(parent, ...children) {
  children.forEach((child) => {
    if (child !== null && child !== undefined) parent.appendChild(child);
  });
  return parent;
}

function m34Toast(message, kind) {
  if (typeof showToast === "function") {
    showToast(message, kind || "info");
  }
}

async function m34Api(path, options = {}) {
  let response;
  try {
    response = await fetch(path, {
      credentials: "same-origin",
      cache: "no-store",
      ...options,
    });
  } catch (error) {
    throw new Error("无法连接本地服务，请确认 python3 06-MVP/app.py 正在运行。");
  }
  const contentType = response.headers.get("content-type") || "";
  let payload = null;
  if (contentType.includes("application/json")) {
    try {
      payload = await response.json();
    } catch (error) {
      payload = null;
    }
  }
  if (!response.ok) {
    const problem = new Error(
      payload && payload.error
        ? payload.error
        : "请求失败（HTTP " + response.status + "）。"
    );
    problem.status = response.status;
    problem.code = payload && payload.code ? payload.code : "request_error";
    problem.details = payload && payload.details ? payload.details : {};
    problem.errors = payload && Array.isArray(payload.errors) ? payload.errors : [];
    throw problem;
  }
  return payload;
}

function m34SendJson(method, path, payload) {
  return m34Api(path, {
    method,
    headers: { "Content-Type": "application/json; charset=utf-8" },
    body: JSON.stringify(payload),
  });
}

function m34FormatDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

function m34Money(value) {
  if (value === null || value === undefined) return "—";
  return "$" + Number(value).toFixed(6);
}

function m34Number(value) {
  const number = Number(value);
  return Number.isFinite(number) ? number : 0;
}

function m34SetTextIfPresent(node, text) {
  if (node) node.textContent = text;
}

function m34ShowSettings() {
  const page = document.querySelector('.page[data-page="settings"]');
  if (!page) return;
  let target = m34CurrentView();
  if (target === "settings") target = m34State.settingsReturnView || "topic";
  m34State.settingsReturnView = target === "settings" ? "topic" : target;
  document.querySelectorAll(".page[data-page]").forEach((item) => {
    item.hidden = item.dataset.page !== "settings";
  });
  document.querySelectorAll(".step").forEach((step) => {
    step.classList.remove("is-active");
    step.removeAttribute("aria-current");
  });
  if (m34Refs.settingsNavButton) {
    m34Refs.settingsNavButton.classList.add("is-active");
    m34Refs.settingsNavButton.setAttribute("aria-current", "page");
  }
  const main = m34ById("mainContent");
  if (main) main.scrollTop = 0;
  m34LoadSettings();
  m34LoadAudit();
}

function m34LeaveSettings() {
  if (m34Refs.settingsNavButton) {
    m34Refs.settingsNavButton.classList.remove("is-active");
    m34Refs.settingsNavButton.removeAttribute("aria-current");
  }
  const project = m34Project();
  let target = m34State.settingsReturnView || "topic";
  if (target === "settings") target = "topic";
  if (!project && target !== "topic") target = "topic";
  if (typeof showView === "function") {
    showView(target);
  }
  if (target === "analysis" && project) {
    m34LoadAnalysis();
  }
}

function m34RenderConfigMode(config) {
  if (!m34Refs.configMode) return;
  if (!config) {
    m34Refs.configMode.textContent = "未读取";
    return;
  }
  m34Refs.configMode.textContent =
    config.provider === "stub" ? "Stub 开发模式" : "OpenAI-compatible";
  m34Refs.configMode.classList.toggle("is-stub", config.provider === "stub");
  m34Refs.configMode.classList.toggle("is-real", config.provider !== "stub");
}

function m34FillConfigForm(config) {
  if (!config) return;
  m34State.config = config;
  m34State.consent = config.consent || null;
  m34Refs.provider.value = config.provider || "stub";
  m34Refs.baseUrl.value = config.base_url || "";
  m34Refs.model.value = config.model || "";
  m34Refs.timeout.value = String(config.timeout_seconds || 60);
  m34Refs.maxOutput.value = String(config.max_output_tokens || 800);
  m34Refs.maxPapers.value = String(config.max_papers_per_run || 10);
  m34Refs.budget.value = String(config.budget_usd || 0);
  m34Refs.inputPrice.value = String(config.input_price_per_million || 0);
  m34Refs.outputPrice.value = String(config.output_price_per_million || 0);
  m34Refs.redactAuthors.checked = config.redact_authors !== false;
  m34Refs.redactJournal.checked = config.redact_journal !== false;
  m34Refs.apiKey.value = "";
  m34Refs.monthlySpend.textContent = m34Money(config.monthly_spend_usd || 0);
  m34Refs.keyStatus.textContent = config.api_key_configured
    ? "已保存，Key 不回显"
    : "尚未保存";
  m34Refs.keyStatus.classList.toggle("is-set", Boolean(config.api_key_configured));
  m34Refs.clearKeyButton.disabled = !config.api_key_configured;
  m34Refs.stubNotice.hidden = config.provider !== "stub";
  m34Refs.configError.hidden = true;
  m34Refs.configError.textContent = "";
  m34RenderConfigMode(config);
  m34RenderConsent(config);
  if (Array.isArray(config.warnings) && config.warnings.length) {
    m34Refs.configStatus.textContent = config.warnings.join(" ");
    m34Refs.configStatus.classList.remove("is-ok");
  } else {
    m34Refs.configStatus.textContent = "配置已从本机读取。";
    m34Refs.configStatus.classList.remove("is-ok");
  }
  m34Refs.configStatus.classList.remove("is-error");
}

function m34RenderConsent(config) {
  if (!m34Refs.privacyStatus) return;
  const consent = (config && config.consent) || m34State.consent || {};
  const active =
    Boolean(consent.accepted) &&
    consent.policy_version === (config && config.policy_version);
  const revoked = Boolean(consent.revoked_at) && !active;
  const stub = config && config.provider === "stub";
  m34Refs.privacyStatus.classList.remove(
    "is-accepted",
    "is-revoked",
    "is-not-required"
  );
  if (active) {
    m34Refs.privacyStatus.textContent = "已同意 · " + (consent.policy_version || "");
    m34Refs.privacyStatus.classList.add("is-accepted");
  } else if (revoked) {
    m34Refs.privacyStatus.textContent = "已撤销";
    m34Refs.privacyStatus.classList.add("is-revoked");
  } else if (stub) {
    m34Refs.privacyStatus.textContent = "Stub 不发送；真实调用需同意";
    m34Refs.privacyStatus.classList.add("is-not-required");
  } else {
    m34Refs.privacyStatus.textContent = "尚未同意";
  }
  const fields = ["标题", "摘要", "关键词", "年份"];
  if (config && config.redact_authors === false) fields.push("作者");
  if (config && config.redact_journal === false) fields.push("期刊");
  m34Refs.privacySummary.textContent = active
    ? "已记录于 " +
      m34FormatDate(consent.accepted_at) +
      "。真实调用将发送：" +
      fields.join("、") +
      "；DOI、文件名与 Key 不发送。"
    : stub
    ? "当前 Stub 模式不发送文献内容；切换到真实模型并调用前需确认发送字段与第三方留存。"
    : "真实调用前需阅读发送范围、用途与第三方留存并记录同意。当前发送字段：" +
      fields.join("、") +
      "。";
  m34Refs.revokeConsentButton.disabled = !active;
  m34Refs.acceptConsentButton.textContent = active ? "重新查看/同意" : "同意并记录";
}

async function m34LoadSettings() {
  m34Refs.configError.hidden = true;
  m34Refs.configStatus.textContent = "正在读取设置…";
  m34Refs.configStatus.classList.remove("is-error", "is-ok");
  try {
    const config = await m34Api("/api/llm/config");
    m34FillConfigForm(config);
  } catch (error) {
    m34Refs.configError.textContent = error.message;
    m34Refs.configError.hidden = false;
    m34Refs.configStatus.textContent = "";
  }
}

function m34CollectConfig() {
  const payload = {
    provider: m34Refs.provider.value,
    base_url: m34Refs.baseUrl.value.trim(),
    model: m34Refs.model.value.trim(),
    timeout_seconds: m34Number(m34Refs.timeout.value),
    max_output_tokens: m34Number(m34Refs.maxOutput.value),
    max_papers_per_run: m34Number(m34Refs.maxPapers.value),
    budget_usd: m34Number(m34Refs.budget.value),
    input_price_per_million: m34Number(m34Refs.inputPrice.value),
    output_price_per_million: m34Number(m34Refs.outputPrice.value),
    redact_authors: Boolean(m34Refs.redactAuthors.checked),
    redact_journal: Boolean(m34Refs.redactJournal.checked),
  };
  const key = m34Refs.apiKey.value.trim();
  if (key) payload.api_key = key;
  return payload;
}

function m34SetSettingsBusy(busy) {
  m34State.settingsBusy = busy;
  m34Refs.saveButton.disabled = busy;
  m34Refs.testButton.disabled = busy;
  m34Refs.clearKeyButton.disabled =
    busy || !(m34State.config && m34State.config.api_key_configured);
  m34Refs.provider.disabled = busy;
  m34Refs.baseUrl.disabled = busy;
  m34Refs.model.disabled = busy;
  m34Refs.apiKey.disabled = busy;
}

async function m34SaveConfig(showSuccessToast = true) {
  if (m34State.settingsBusy) return false;
  if (!m34State.config) {
    m34Refs.configError.textContent = "设置尚未读取完成，请稍候再保存。";
    m34Refs.configError.hidden = false;
    return false;
  }
  const payload = m34CollectConfig();
  m34Refs.configError.hidden = true;
  m34Refs.configError.textContent = "";
  m34Refs.configStatus.textContent = "正在保存…";
  m34Refs.configStatus.classList.remove("is-ok", "is-error");
  m34SetSettingsBusy(true);
  try {
    const config = await m34SendJson("POST", "/api/llm/config", payload);
    m34FillConfigForm(config);
    m34Refs.configStatus.textContent =
      "设置已保存。" +
      (config.message ? " " + config.message : "") +
      (config.warnings && config.warnings.length
        ? " " + config.warnings.join(" ")
        : "");
    m34Refs.configStatus.classList.add("is-ok");
    if (showSuccessToast) m34Toast("LLM 设置已保存在本机。", "ok");
    return true;
  } catch (error) {
    m34Refs.configError.textContent = error.message;
    m34Refs.configError.hidden = false;
    m34Refs.configStatus.textContent = "";
    m34Refs.configStatus.classList.remove("is-ok");
    return false;
  } finally {
    m34SetSettingsBusy(false);
    m34Refs.apiKey.value = "";
  }
}

async function m34TestConnection() {
  if (m34State.settingsBusy) return;
  const saved = await m34SaveConfig(false);
  if (!saved) return;
  m34Refs.configError.hidden = true;
  m34Refs.configStatus.textContent = "正在测试连接…";
  m34Refs.configStatus.classList.remove("is-ok", "is-error");
  m34SetSettingsBusy(true);
  try {
    const result = await m34Api("/api/llm/test", { method: "POST" });
    m34Refs.configStatus.textContent =
      result.message +
      (result.is_stub
        ? " · 未访问外部网络"
        : " · prompt=" +
          result.prompt_tokens +
          ", completion=" +
          result.completion_tokens +
          ", cost=" +
          m34Money(result.cost_estimate));
    m34Refs.configStatus.classList.add("is-ok");
    m34Toast(result.message, "ok");
    await m34LoadSettings();
    m34Refs.configStatus.textContent = result.message;
    m34Refs.configStatus.classList.add("is-ok");
  } catch (error) {
    m34Refs.configError.textContent = error.message;
    m34Refs.configError.hidden = false;
    m34Refs.configStatus.textContent = "";
    m34Refs.configStatus.classList.remove("is-ok");
    if (error.code === "consent_required") {
      m34OpenPrivacyDialog();
    }
  } finally {
    m34SetSettingsBusy(false);
    m34LoadAudit();
  }
}

async function m34ClearApiKey() {
  if (m34State.settingsBusy) return;
  const confirmed = window.confirm(
    "从本机删除已保存的 API Key？删除后真实 LLM 调用不可用，Stub 不受影响。"
  );
  if (!confirmed) return;
  m34SetSettingsBusy(true);
  try {
    const config = await m34Api("/api/llm/key", { method: "DELETE" });
    m34FillConfigForm(config);
    m34Refs.configStatus.textContent = "API Key 已清除。";
    m34Refs.configStatus.classList.add("is-ok");
    m34Toast("API Key 已从本机清除。", "ok");
  } catch (error) {
    m34Refs.configError.textContent = error.message;
    m34Refs.configError.hidden = false;
  } finally {
    m34SetSettingsBusy(false);
    m34Refs.apiKey.value = "";
  }
}

function m34Badge(text, variant) {
  return m34El("span", "m34-badge" + (variant ? " is-" + variant : ""), text);
}

async function m34OpenPrivacyDialog() {
  if (!m34Refs.privacyDialog) return;
  m34Refs.consentCheckbox.checked = false;
  m34Refs.consentCheckbox.disabled = true;
  m34Refs.consentAcceptButton.disabled = true;
  m34Refs.consentError.hidden = true;
  m34Refs.consentError.textContent = "";
  m34Refs.privacyDialogBody.replaceChildren(
    m34El("div", "dialog-loading", "正在读取隐私与发送范围…")
  );
  if (!m34Refs.privacyDialog.open) m34Refs.privacyDialog.showModal();
  try {
    const scope = await m34Api("/api/llm/privacy");
    m34State.privacyScope = scope;
    m34RenderPrivacyScope(scope);
    m34Refs.privacyPolicyVersion.textContent = scope.policy_version || "m3-v1";
    m34Refs.consentCheckbox.disabled = false;
  } catch (error) {
    m34Refs.privacyDialogBody.replaceChildren(
      m34El("div", "form-error", error.message)
    );
  }
}

function m34PrivacySection(title, text) {
  const section = m34El("div", "m34-privacy-section");
  m34Append(section, m34El("strong", "", title), m34El("p", "", text));
  return section;
}

function m34RenderPrivacyScope(scope) {
  m34Refs.privacyDialogBody.replaceChildren();
  const consent = scope.consent || {};
  const active =
    consent.accepted && consent.policy_version === scope.policy_version;
  const sections = [
    m34PrivacySection("用途", scope.purpose || "—"),
    m34PrivacySection(
      "Provider 与模型",
      (scope.provider || "—") +
        " · " +
        (scope.model || "—") +
        "\n" +
        (scope.base_url || "—")
    ),
    m34PrivacySection(
      "发送字段",
      (scope.sent_fields || []).join("、") || "—"
    ),
    m34PrivacySection("不发送", (scope.not_sent || []).join("、") || "—"),
    m34PrivacySection("第三方留存", scope.retention || "—"),
    m34PrivacySection(
      "脱敏配置",
      "作者：" +
        (scope.authors_redacted ? "已省略" : "会发送") +
        "；期刊：" +
        (scope.journal_redacted ? "已省略" : "会发送") +
        "；" +
        (scope.affiliations_note || "RIS 无机构字段。")
    ),
  ];
  if (scope.stub_note) {
    sections.push(m34PrivacySection("Stub 说明", scope.stub_note));
  }
  sections.push(
    m34PrivacySection(
      "当前同意记录",
      active
        ? "已于 " +
            m34FormatDate(consent.accepted_at) +
            " 同意政策 " +
            (consent.policy_version || "—") +
            "。"
        : "尚未同意或已撤销。"
    )
  );
  m34Refs.privacyDialogBody.append(...sections);
}

async function m34AcceptConsent() {
  if (!m34Refs.consentCheckbox.checked) {
    m34Refs.consentError.textContent =
      "请先勾选确认已阅读发送范围与留存说明。";
    m34Refs.consentError.hidden = false;
    return;
  }
  m34Refs.consentError.hidden = true;
  m34Refs.consentAcceptButton.disabled = true;
  try {
    const consent = await m34Api("/api/privacy/consent", { method: "POST" });
    if (m34State.config) {
      m34State.config.consent = consent;
      m34State.consent = consent;
      m34RenderConsent(m34State.config);
      if (m34State.analysisState) m34RenderMode(m34State.config);
    }
    m34Refs.privacyDialog.close();
    m34Toast("隐私同意已记录；可随时在设置页撤销。", "ok");
  } catch (error) {
    m34Refs.consentError.textContent = error.message;
    m34Refs.consentError.hidden = false;
    m34Refs.consentAcceptButton.disabled = false;
  }
}

async function m34RevokeConsent() {
  const confirmed = window.confirm(
    "撤销隐私同意后，真实 LLM 连接测试与四维抽取将被阻止；Stub 仍可使用。继续？"
  );
  if (!confirmed) return;
  try {
    const consent = await m34Api("/api/privacy/consent", { method: "DELETE" });
    if (m34State.config) {
      m34State.config.consent = consent;
      m34State.consent = consent;
      m34RenderConsent(m34State.config);
      if (m34State.analysisState) m34RenderMode(m34State.config);
    }
    m34Toast("隐私同意已撤销。", "ok");
  } catch (error) {
    m34Toast(error.message, "error");
  }
}

async function m34LoadAudit() {
  m34Refs.auditCount.textContent = "读取中…";
  try {
    const data = await m34Api("/api/llm/audit?limit=100");
    m34RenderAudit(Array.isArray(data.items) ? data.items : []);
  } catch (error) {
    m34Refs.auditCount.textContent = "读取失败";
    m34Refs.auditWrap.hidden = true;
    m34Refs.auditEmpty.hidden = false;
    m34Refs.auditEmpty.replaceChildren(
      m34El("strong", "", "审计日志读取失败"),
      m34El("p", "", error.message)
    );
  }
}

function m34OperationLabel(value) {
  return (
    {
      connection_test: "连接测试",
      extract_dimensions: "四维抽取",
    }[value] || value
  );
}

function m34RenderAudit(items) {
  m34Refs.auditBody.replaceChildren();
  m34Refs.auditCount.textContent = "最近 " + items.length + " 条";
  m34Refs.auditWrap.hidden = items.length === 0;
  m34Refs.auditEmpty.hidden = items.length > 0;
  if (items.length === 0) {
    m34Refs.auditEmpty.replaceChildren(
      m34El("strong", "", "暂无审计记录"),
      m34El("p", "", "连接测试或分析后会在此出现。")
    );
  }

  items.forEach((item) => {
    const row = document.createElement("tr");
    const date = m34El("td", "cell-muted", m34FormatDate(item.created_at));
    const operation = document.createElement("td");
    operation.appendChild(
      m34El("strong", "", m34OperationLabel(item.operation))
    );
    const mode = m34El("div", "m34-status-stack");
    mode.appendChild(
      item.is_stub ? m34Badge("Stub", "stub") : m34Badge("真实 LLM", "verified")
    );
    operation.appendChild(mode);
    const model = document.createElement("td");
    model.appendChild(m34El("div", "", item.model || "—"));
    model.appendChild(m34El("div", "cell-muted", item.prompt_version || "—"));
    const usage = document.createElement("td");
    usage.className = "m34-token";
    usage.appendChild(
      m34El(
        "div",
        "",
        "输入 " +
          (item.prompt_tokens || 0) +
          " / 输出 " +
          (item.completion_tokens || 0)
      )
    );
    usage.appendChild(
      m34El(
        "div",
        "cell-muted",
        item.is_stub ? "Stub 不计费" : m34Money(item.cost_estimate)
      )
    );
    const result = document.createElement("td");
    result.appendChild(
      item.success ? m34Badge("成功", "verified") : m34Badge("失败", "error")
    );
    const summary = document.createElement("td");
    summary.className = "m34-audit-summary";
    summary.appendChild(
      m34El("div", "cell-muted", item.input_summary || "—")
    );
    if (item.error_message) {
      summary.appendChild(m34El("div", "m34-audit-error", item.error_message));
    } else if (item.output_summary) {
      summary.appendChild(m34El("div", "", item.output_summary));
    }
    row.appendChild(date);
    row.appendChild(operation);
    row.appendChild(model);
    row.appendChild(usage);
    row.appendChild(result);
    row.appendChild(summary);
    m34Refs.auditBody.appendChild(row);
  });
}

async function m34ClearAudit() {
  const confirmed = window.confirm(
    "清除全部 LLM 审计日志？该操作不删除四维标签或隐私同意记录；" +
      "本月审计估算费用将归零，预算统计会重新开始。"
  );
  if (!confirmed) return;
  try {
    const result = await m34Api("/api/llm/audit", { method: "DELETE" });
    m34Toast(result.message || "审计日志已清除。", "ok");
    await m34LoadAudit();
  } catch (error) {
    m34Toast(error.message, "error");
  }
}

function m34RenderMode(config) {
  const project = m34Project();
  const stub = config && config.provider === "stub";
  const consent = (config && config.consent) || {};
  const consentActive =
    Boolean(consent.accepted) &&
    consent.policy_version === (config && config.policy_version);
  const keyReady = Boolean(config && config.api_key_configured);
  m34Refs.modeDot.className = "m34-mode-dot";
  m34Refs.modeBadge.className = "m34-mode-badge";
  if (!config) {
    m34Refs.modeDot.classList.add("is-warning");
    m34Refs.modeBadge.classList.add("is-warning");
    m34Refs.modeBadge.textContent = "未读取";
    m34Refs.modeTitle.textContent = "无法读取 LLM 配置";
    m34Refs.modeDetail.textContent = "请打开设置页或刷新分析页。";
  } else if (stub) {
    m34Refs.modeDot.classList.add("is-stub");
    m34Refs.modeBadge.classList.add("is-stub");
    m34Refs.modeBadge.textContent = "Stub";
    m34Refs.modeTitle.textContent = "Stub 模式（不是真实 AI）";
    m34Refs.modeDetail.textContent =
      "本地确定性规则；不发送文献、无网络调用。结果仅用于流程自测，请人工复核。";
  } else if (!keyReady) {
    m34Refs.modeDot.classList.add("is-warning");
    m34Refs.modeBadge.classList.add("is-warning");
    m34Refs.modeBadge.textContent = "缺少 Key";
    m34Refs.modeTitle.textContent = "真实 LLM 尚未就绪";
    m34Refs.modeDetail.textContent =
      "尚未保存 API Key；可在设置页填写，或切换 Stub 进行流程自测。";
  } else if (!consentActive) {
    m34Refs.modeDot.classList.add("is-warning");
    m34Refs.modeBadge.classList.add("is-warning");
    m34Refs.modeBadge.textContent = "缺少同意";
    m34Refs.modeTitle.textContent = "真实 LLM 尚未就绪";
    m34Refs.modeDetail.textContent =
      "已保存 Key，但尚未记录当前隐私政策同意；真实调用会被阻止。";
  } else {
    m34Refs.modeDot.classList.add("is-real");
    m34Refs.modeBadge.classList.add("is-real");
    m34Refs.modeBadge.textContent = "真实 LLM";
    m34Refs.modeTitle.textContent = "真实 LLM · " + (config.model || "—");
    const fields = ["标题", "摘要", "关键词", "年份"];
    if (config.redact_authors === false) fields.push("作者");
    if (config.redact_journal === false) fields.push("期刊");
    m34Refs.modeDetail.textContent =
      "已记录隐私同意。发送字段：" +
      fields.join("、") +
      "；证据仍需逐条核验。";
  }
  m34Refs.projectName.textContent = project ? project.name : "尚未打开项目";
}

function m34SetAnalysisBusy(busy) {
  m34State.analysisBusy = busy;
  m34Refs.analyzePendingButton.disabled = busy;
  m34Refs.analyzeAllButton.disabled = busy;
  m34Refs.refreshButton.disabled = busy;
  m34Refs.analyzePendingButton.textContent = busy
    ? "处理中…"
    : "分析待标注文献";
}

function m34ShowAnalysisMessage(message, kind) {
  m34Refs.analysisMessage.classList.remove("is-error", "is-warning");
  if (!message) {
    m34Refs.analysisMessage.hidden = true;
    m34Refs.analysisMessage.textContent = "";
    return;
  }
  m34Refs.analysisMessage.hidden = false;
  if (kind === "error") m34Refs.analysisMessage.classList.add("is-error");
  if (kind === "warning") m34Refs.analysisMessage.classList.add("is-warning");
  m34Refs.analysisMessage.textContent = message;
}

async function m34LoadAnalysis() {
  const project = m34Project();
  if (!project) return;
  const seq = ++m34State.analysisSeq;
  const changedProject = m34State.analysisProjectId !== project.id;
  m34State.analysisProjectId = project.id;
  if (changedProject) {
    m34State.dimensions = [];
    m34State.dimensionMap = new Map();
    m34State.analysisState = null;
    m34State.matrix = null;
    m34Refs.scenarioFilter.value = "";
    m34Refs.dataFilter.value = "";
    m34ShowAnalysisMessage("", "");
  }
  m34SetAnalysisBusy(true);
  try {
    const responses = await Promise.all([
      m34Api("/api/llm/config"),
      m34Api(
        "/api/projects/" + encodeURIComponent(project.id) + "/dimensions"
      ),
    ]);
    if (seq !== m34State.analysisSeq) return;
    const config = responses[0];
    const data = responses[1];
    m34State.config = config;
    m34State.consent = config.consent || null;
    m34State.dimsResponse = data;
    m34State.dimensions = Array.isArray(data.items) ? data.items : [];
    m34State.analysisState = data.state || null;
    m34State.dimensionMap = new Map(
      m34State.dimensions.map((item) => [item.paper_id, item])
    );
    m34RenderMode(config);
    m34Refs.paperCount.textContent = String(project.paper_count || 0);
    m34Refs.missingCount.textContent = String(
      project.missing_abstract_count || 0
    );
    m34RenderAnalysisState();
    m34PopulateMatrixFilters(data.vocabulary || []);
    m34RenderAnnotations();
    await m34LoadMatrix();
  } catch (error) {
    if (seq !== m34State.analysisSeq) return;
    m34Refs.modeTitle.textContent = "分析数据读取失败";
    m34Refs.modeDetail.textContent = error.message;
    m34Refs.modeDot.className = "m34-mode-dot is-warning";
    m34Refs.modeBadge.className = "m34-mode-badge is-warning";
    m34Refs.modeBadge.textContent = "错误";
    m34ShowAnalysisMessage(error.message, "error");
  } finally {
    if (seq === m34State.analysisSeq) {
      m34SetAnalysisBusy(false);
    }
  }
}

function m34RenderAnalysisState() {
  const data = m34State.analysisState;
  const project = m34Project();
  if (!data) {
    m34Refs.statAnalyzed.textContent = "0";
    m34Refs.statAnalyzedSub.textContent = "尚未分析";
    m34Refs.statLow.textContent = "0";
    m34Refs.statGaps.textContent = "0";
    m34Refs.runStatus.textContent = "尚未运行四维抽取";
    m34Refs.runMeta.textContent = "选择设置后分析待标注文献。";
    return;
  }
  if (project) {
    m34Refs.paperCount.textContent = String(
      data.paper_count || project.paper_count || 0
    );
    m34Refs.missingCount.textContent = String(
      project.missing_abstract_count || 0
    );
  }
  m34Refs.statAnalyzed.textContent = String(data.analyzed_count || 0);
  m34Refs.statAnalyzedSub.textContent =
    data.remaining_count > 0
      ? "待标注 " + data.remaining_count + " 篇"
      : "全部文献已标注";
  m34Refs.statLow.textContent = String(data.low_confidence_count || 0);
  const run = data.last_run;
  if (!run) {
    m34Refs.runStatus.textContent = "尚未运行四维抽取";
    m34Refs.runMeta.textContent = "当前文献库可以开始 Stub 自测或真实 LLM 抽取。";
    return;
  }
  const statusMap = {
    running: "运行中",
    completed: "完成",
    partial: "部分完成",
    failed: "失败",
  };
  m34Refs.runStatus.textContent =
    "最近运行：" +
    (statusMap[run.status] || run.status) +
    " · " +
    (run.is_stub ? "Stub（不是真实 AI）" : "真实 LLM");
  const costText =
    run.cost_estimate === null || run.cost_estimate === undefined
      ? "费用未知"
      : m34Money(run.cost_estimate);
  m34Refs.runMeta.textContent =
    (run.model || "—") +
    " · " +
    (run.prompt_version || "—") +
    " · " +
    m34FormatDate(run.started_at) +
    " · 成功 " +
    (run.success_count || 0) +
    " / 低置信 " +
    (run.low_confidence_count || 0) +
    " / 失败 " +
    (run.failure_count || 0) +
    " · tokens " +
    (run.input_tokens || 0) +
    "+" +
    (run.output_tokens || 0) +
    " · " +
    costText;
  if (run.error_message) {
    m34ShowAnalysisMessage(run.error_message, "warning");
  }
}

function m34PopulateOneFilter(select, values, placeholder) {
  const current = select.value;
  select.replaceChildren();
  const all = document.createElement("option");
  all.value = "";
  all.textContent = placeholder;
  select.appendChild(all);
  values.forEach((value) => {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = value;
    select.appendChild(option);
  });
  select.value = values.includes(current) ? current : "";
}

function m34PopulateMatrixFilters(vocabulary) {
  let scenarioOptions = [];
  let dataOptions = [];
  vocabulary.forEach((dim) => {
    if (dim.key === "scenario") scenarioOptions = dim.options || [];
    if (dim.key === "data") dataOptions = dim.options || [];
  });
  m34PopulateOneFilter(m34Refs.scenarioFilter, scenarioOptions, "全部场景");
  m34PopulateOneFilter(m34Refs.dataFilter, dataOptions, "全部数据");
}

function m34RenderAnnotations() {
  const records = m34State.dimensions;
  m34Refs.annotationBody.replaceChildren();
  m34Refs.annotationCount.textContent = records.length + " 篇已标注";
  m34Refs.annotationWrap.hidden = records.length === 0;
  m34Refs.annotationEmpty.hidden = records.length > 0;
  if (records.length === 0) return;

  const vocab = {};
  (m34State.dimsResponse && m34State.dimsResponse.vocabulary
    ? m34State.dimsResponse.vocabulary
    : []
  ).forEach((dim) => {
    vocab[dim.key] = dim;
  });

  records.forEach((record) => {
    const row = document.createElement("tr");
    const paper = record.paper || {};
    const paperCell = m34El("td", "m34-annotation-paper");
    paperCell.appendChild(m34El("strong", "", paper.title || "无标题文献"));
    const authors =
      Array.isArray(paper.authors) && paper.authors.length
        ? paper.authors.join("；")
        : "作者未提供";
    paperCell.appendChild(
      m34El(
        "span",
        "",
        [paper.year, authors, paper.source_filename]
          .filter(Boolean)
          .join(" · ")
      )
    );
    row.appendChild(paperCell);

    const selects = {};
    const dimKeys = ["method", "object", "scenario", "data"];
    dimKeys.forEach((key) => {
      const cell = document.createElement("td");
      const select = document.createElement("select");
      select.className = "m34-dim-select";
      const dimension = record.dimensions && record.dimensions[key];
      const options =
        (vocab[key] && vocab[key].options) ||
        (dimension && dimension.label ? [dimension.label] : ["其他"]);
      options.forEach((optionValue) => {
        const option = document.createElement("option");
        option.value = optionValue;
        option.textContent = optionValue;
        select.appendChild(option);
      });
      select.value = (dimension && dimension.label) || options[0] || "其他";
      if (dimension && dimension.source === "manual") {
        select.classList.add("is-manual");
      }
      select.setAttribute(
        "aria-label",
        (vocab[key] ? vocab[key].label : key) + "：" + (paper.title || "")
      );
      selects[key] = select;
      cell.appendChild(select);
      row.appendChild(cell);
    });

    const statusCell = document.createElement("td");
    const statusStack = m34El("div", "m34-status-stack");
    statusStack.appendChild(m34SourceBadge(record));
    statusStack.appendChild(m34AnalysisBadge(record.analysis_status));
    const evidenceCount = Object.values(record.dimensions || {}).filter(
      (dim) => dim && dim.evidence_status === "verified"
    ).length;
    statusStack.appendChild(
      m34Badge(
        "证据 " + evidenceCount + "/4",
        evidenceCount === 4 ? "verified" : "low"
      )
    );
    statusCell.appendChild(statusStack);
    row.appendChild(statusCell);

    const actionCell = m34El("td", "right");
    const actions = m34El("div", "m34-row-actions");
    const saveButton = m34El("button", "link-btn", "保存");
    saveButton.type = "button";
    saveButton.addEventListener("click", () =>
      m34SaveManualLabels(record, selects, saveButton)
    );
    const evidenceButton = m34El("button", "link-btn", "证据");
    evidenceButton.type = "button";
    evidenceButton.addEventListener("click", () =>
      m34OpenEvidence(record.paper_id)
    );
    m34Append(actions, saveButton, evidenceButton);
    actionCell.appendChild(actions);
    row.appendChild(actionCell);
    m34Refs.annotationBody.appendChild(row);
  });
}

function m34SourceBadge(record) {
  if (record.source === "mixed") return m34Badge("混合", "manual");
  if (record.source === "manual") return m34Badge("人工", "manual");
  if (record.source === "stub" || record.is_stub)
    return m34Badge("Stub", "stub");
  return m34Badge("AI", "verified");
}

function m34AnalysisBadge(status) {
  if (status === "verified") return m34Badge("已核验", "verified");
  if (status === "manual") return m34Badge("人工校正", "manual");
  return m34Badge("低置信", "low");
}

async function m34SaveManualLabels(record, selects, saveButton) {
  if (m34State.analysisBusy) {
    m34Toast("分析正在处理中，请稍后再保存人工校正。", "error");
    return;
  }
  const keys = ["method", "object", "scenario", "data"];
  const payload = {};
  const changed = [];
  keys.forEach((key) => {
    payload[key] = selects[key].value;
    const old = record.dimensions && record.dimensions[key];
    if (!old || old.label !== payload[key]) changed.push(key);
  });
  if (changed.length === 0) {
    m34Toast("标签没有变化。", "info");
    return;
  }
  const confirmed = window.confirm(
    "保存人工校正？被修改维度的原 AI/Stub 证据会被解绑，旧标签会写入修订历史。"
  );
  if (!confirmed) return;
  saveButton.disabled = true;
  try {
    const result = await m34SendJson(
      "PATCH",
      "/api/projects/" +
        encodeURIComponent(m34State.analysisProjectId) +
        "/papers/" +
        encodeURIComponent(record.paper_id) +
        "/dimensions",
      payload
    );
    m34Toast(
      result.message || "人工校正已保存。",
      result.changed > 0 ? "ok" : "info"
    );
    await m34LoadAnalysis();
  } catch (error) {
    m34Toast(error.message, "error");
    saveButton.disabled = false;
  }
}

async function m34LoadMatrix() {
  const project = m34Project();
  if (!project) return;
  const seq = ++m34State.matrixSeq;
  const params = new URLSearchParams();
  if (m34Refs.scenarioFilter.value) {
    params.set("scenario", m34Refs.scenarioFilter.value);
  }
  if (m34Refs.dataFilter.value) {
    params.set("data", m34Refs.dataFilter.value);
  }
  m34Refs.matrixState.hidden = false;
  m34Refs.matrixState.textContent = "正在读取覆盖矩阵…";
  try {
    const data = await m34Api(
      "/api/projects/" +
        encodeURIComponent(project.id) +
        "/matrix?" +
        params.toString()
    );
    if (seq !== m34State.matrixSeq) return;
    if (m34State.analysisProjectId !== project.id) return;
    m34State.matrix = data;
    m34RenderMatrix(data);
  } catch (error) {
    if (seq !== m34State.matrixSeq) return;
    m34Refs.matrixState.hidden = false;
    m34Refs.matrixState.textContent = "覆盖矩阵读取失败：" + error.message;
    m34Refs.matrixScroll.hidden = true;
    m34Refs.statGaps.textContent = "0";
    m34Refs.gapSummary.textContent = "覆盖矩阵读取失败";
    m34Refs.gapList.replaceChildren();
    m34Refs.matrixSummary.textContent = "";
  }
}

function m34RenderMatrix(matrix) {
  m34Refs.matrix.replaceChildren();
  if (!matrix.analyzed_total) {
    m34Refs.matrixState.hidden = false;
    m34Refs.matrixState.textContent =
      "尚无四维标注。完成抽取后按方法 × 对象统计覆盖。";
    m34Refs.matrixScroll.hidden = true;
    m34Refs.statGaps.textContent = "0";
    m34Refs.gapSummary.textContent = "空缺组合 0 个";
    m34Refs.gapList.replaceChildren();
    m34Refs.matrixSummary.textContent = "";
    return;
  }
  m34Refs.matrixState.hidden = false;
  m34Refs.matrixState.textContent =
    "已标注 " +
    matrix.analyzed_total +
    " / " +
    matrix.paper_count +
    " 篇；当前切片命中 " +
    matrix.filtered_count +
    " 篇。0 篇单元格表示覆盖空缺，不是研究缺口结论。";
  m34Refs.matrixScroll.hidden = false;
  m34Refs.statGaps.textContent = String(matrix.gap_count || 0);
  m34Refs.gapSummary.textContent = "空缺组合 " + (matrix.gap_count || 0) + " 个";
  m34Refs.matrixSummary.textContent =
    "方法 " +
    matrix.methods.length +
    " × 对象 " +
    matrix.objects.length +
    "；空缺 " +
    matrix.gap_count +
    "/" +
    matrix.total_combinations;
  m34RenderGapList(matrix.gaps || []);

  const table = document.createElement("table");
  table.className = "m34-heat-table";
  const thead = document.createElement("thead");
  const headRow = document.createElement("tr");
  const corner = document.createElement("th");
  corner.textContent = "方法 \\ 对象";
  headRow.appendChild(corner);
  matrix.objects.forEach((object) => {
    const th = document.createElement("th");
    th.textContent = object;
    headRow.appendChild(th);
  });
  thead.appendChild(headRow);
  table.appendChild(thead);

  const cellMap = new Map();
  matrix.cells.forEach((cell) => {
    cellMap.set(cell.method + "\u0000" + cell.object, cell);
  });
  const tbody = document.createElement("tbody");
  matrix.methods.forEach((method) => {
    const row = document.createElement("tr");
    const rowHead = document.createElement("th");
    rowHead.textContent = method;
    row.appendChild(rowHead);
    matrix.objects.forEach((object) => {
      const cellData = cellMap.get(method + "\u0000" + object) || {
        method,
        object,
        count: 0,
        paper_ids: [],
      };
      const td = document.createElement("td");
      const button = document.createElement("button");
      button.type = "button";
      button.className =
        "m34-heat-cell " +
        (cellData.count === 0
          ? "is-zero"
          : cellData.count <= 2
          ? "is-low"
          : "is-high");
      button.appendChild(
        m34El("strong", "", cellData.count === 0 ? "0" : String(cellData.count))
      );
      button.appendChild(
        m34El("span", "", cellData.count === 0 ? "空缺" : "篇")
      );
      button.title =
        method +
        " × " +
        object +
        "：" +
        cellData.count +
        " 篇。点击查看证据与 RIS 字段。";
      button.setAttribute(
        "aria-label",
        method + " × " + object + "，" + cellData.count + " 篇"
      );
      button.addEventListener("click", () =>
        m34OpenCell(method, object, cellData)
      );
      td.appendChild(button);
      row.appendChild(td);
    });
    tbody.appendChild(row);
  });
  table.appendChild(tbody);
  m34Refs.matrix.appendChild(table);
}

function m34RenderGapList(gaps) {
  m34Refs.gapList.replaceChildren();
  const limit = Math.min(gaps.length, 40);
  for (let index = 0; index < limit; index += 1) {
    const cell = gaps[index];
    m34Refs.gapList.appendChild(
      m34El("span", "m34-gap-chip", cell.method + " × " + cell.object)
    );
  }
  if (gaps.length > limit) {
    m34Refs.gapList.appendChild(
      m34El("span", "m34-gap-more", "+" + (gaps.length - limit) + " 个")
    );
  }
}

async function m34RunAnalysis(scope) {
  const project = m34Project();
  if (!project) return;
  if (m34State.analysisBusy) return;
  if (m34State.dimensions.length && scope === "all") {
    const confirmed = window.confirm(
      "重新分析全部 " +
        m34State.dimensions.length +
        " 篇已标注文献？当前标签会被新结果覆盖，旧标签写入修订历史。"
    );
    if (!confirmed) return;
  }
  m34SetAnalysisBusy(true);
  m34ShowAnalysisMessage(
    scope === "all" ? "正在重新分析全部文献…" : "正在分析待标注文献…",
    ""
  );
  try {
    const result = await m34SendJson(
      "POST",
      "/api/projects/" + encodeURIComponent(project.id) + "/analyze",
      { scope, confirm_rerun: scope === "all" }
    );
    await m34LoadAnalysis();
    const run = result.run || {};
    const statusMap = {
      completed: "完成",
      partial: "部分完成",
      failed: "失败",
      running: "运行中",
    };
    let message =
      "四维运行" +
      (statusMap[run.status] || run.status) +
      "：成功 " +
      (run.success_count || 0) +
      " 篇，低置信 " +
      (run.low_confidence_count || 0) +
      " 篇，失败 " +
      (run.failure_count || 0) +
      " 篇。";
    if (run.is_stub) {
      message += " Stub 结果，不是真实 AI；请人工复核。";
    }
    if (Array.isArray(result.errors) && result.errors.length) {
      message += " " + result.errors.slice(0, 3).join("；");
    }
    if (Array.isArray(result.warnings) && result.warnings.length) {
      const uniqueWarnings = Array.from(new Set(result.warnings)).slice(0, 3);
      message += " " + uniqueWarnings.join(" ");
    }
    const kind =
      run.status === "failed"
        ? "error"
        : run.failure_count > 0 || run.is_stub
        ? "warning"
        : "";
    m34ShowAnalysisMessage(message, kind);
    m34Toast(
      "四维运行" + (statusMap[run.status] || run.status) + "。",
      run.status === "failed" ? "error" : "ok"
    );
  } catch (error) {
    m34ShowAnalysisMessage(error.message, "error");
    if (error.code === "consent_required") {
      await m34OpenPrivacyDialog();
    } else if (error.code === "api_key_required") {
      m34Toast("请先在设置页保存 API Key。", "error");
    } else {
      m34Toast(error.message, "error");
    }
  } finally {
    m34SetAnalysisBusy(false);
  }
}

const M34_DIMENSION_LABELS = {
  method: "研究方法",
  object: "研究对象",
  scenario: "应用场景",
  data: "数据来源",
};

const M34_FIELD_LABELS = {
  title: "标题",
  abstract: "摘要",
  keywords: "关键词",
};

function m34OpenCell(method, object, cellData) {
  m34Refs.cellTitle.textContent = method + " × " + object;
  m34Refs.cellSub.textContent =
    "规则统计：" +
    (cellData.count || 0) +
    " 篇。单元格只表示覆盖计数，不代表缺口价值。";
  m34Refs.cellBody.replaceChildren();
  if (!cellData.count) {
    const empty = m34El("div", "m34-empty");
    m34Append(
      empty,
      m34El("strong", "", "覆盖空缺：0 篇"),
      m34El(
        "p",
        "",
        "当前切片没有命中这一方法 × 对象组合。它是规则统计结果，不是候选研究缺口；是否值得研究需结合证据、邻近文献与导师判断。"
      )
    );
    m34Refs.cellBody.appendChild(empty);
  } else {
    const records = (cellData.paper_ids || [])
      .map((paperId) => m34State.dimensionMap.get(paperId))
      .filter(Boolean);
    if (records.length === 0) {
      m34Refs.cellBody.appendChild(
        m34El(
          "div",
          "m34-empty",
          "统计显示 " +
            cellData.count +
            " 篇，但当前标签缓存缺失；请刷新页面后重试。"
        )
      );
    }
    records.forEach((record) => {
      const paper = record.paper || {};
      const block = m34El("div", "m34-cell-paper");
      const head = m34El("div", "m34-cell-paper-head");
      const headCopy = document.createElement("div");
      headCopy.appendChild(
        m34El("strong", "", paper.title || "无标题文献")
      );
      const metaParts = [
        paper.year,
        paper.journal,
        paper.source_filename,
        paper.missing_abstract ? "缺摘要" : "",
      ].filter(Boolean);
      headCopy.appendChild(
        m34El("div", "m34-cell-meta", metaParts.join(" · ") || "RIS 记录")
      );
      const sourceWrap = m34El("div", "m34-status-stack");
      sourceWrap.appendChild(m34SourceBadge(record));
      sourceWrap.appendChild(m34AnalysisBadge(record.analysis_status));
      m34Append(head, headCopy, sourceWrap);
      block.appendChild(head);

      const dims = m34El("div", "m34-cell-dims");
      ["method", "object", "scenario", "data"].forEach((key) => {
        const dim = (record.dimensions && record.dimensions[key]) || {};
        const node = m34El("div", "m34-cell-dim");
        node.appendChild(
          m34El(
            "strong",
            "",
            M34_DIMENSION_LABELS[key] + "：" + (dim.label || "—")
          )
        );
        node.appendChild(
          m34El(
            "span",
            "",
            m34EvidenceStatusLabel(dim.evidence_status) +
              (dim.evidence_status === "verified" && dim.evidence_field
                ? " · " + (M34_FIELD_LABELS[dim.evidence_field] || dim.evidence_field)
                : "")
          )
        );
        dims.appendChild(node);
      });
      block.appendChild(dims);

      const details = document.createElement("details");
      details.className = "m34-cell-details";
      const summary = document.createElement("summary");
      summary.textContent = "查看摘要与关键词";
      details.appendChild(summary);
      const fulltext = m34El(
        "div",
        "m34-fulltext",
        paper.abstract || "该 RIS 记录未提供摘要。"
      );
      details.appendChild(fulltext);
      const tagList = m34El("div", "tags");
      (paper.keywords || []).forEach((keyword) => {
        tagList.appendChild(m34El("span", "tag", keyword));
      });
      if (!tagList.childNodes.length) {
        tagList.appendChild(m34El("span", "cell-muted", "未提供关键词"));
      }
      details.appendChild(tagList);
      block.appendChild(details);

      const actions = m34El("div", "m34-cell-actions");
      const evidenceButton = m34El("button", "btn btn-secondary btn-sm", "查看完整证据");
      evidenceButton.type = "button";
      evidenceButton.addEventListener("click", () =>
        m34OpenEvidence(record.paper_id)
      );
      actions.appendChild(evidenceButton);
      block.appendChild(actions);
      m34Refs.cellBody.appendChild(block);
    });
  }
  if (!m34Refs.cellDialog.open) m34Refs.cellDialog.showModal();
}

function m34EvidenceStatusLabel(status) {
  return (
    {
      verified: "证据已核验",
      missing: "证据缺失",
      invalid: "证据无法在 RIS 字段中找到",
      manual: "人工校正，无 AI 证据",
    }[status] || "证据状态未知"
  );
}

function m34DimensionSourceLabel(value) {
  return (
    {
      stub: "Stub 规则",
      llm: "AI 抽取",
      manual: "人工校正",
    }[value] || value || "—"
  );
}

function m34ConfidenceLabel(value) {
  return (
    {
      high: "高",
      medium: "中",
      low: "低",
      manual: "人工",
    }[value] || value || "—"
  );
}

function m34DimensionSummaryText(dimensions) {
  return ["method", "object", "scenario", "data"]
    .map((key) => {
      const dim = (dimensions && dimensions[key]) || {};
      return M34_DIMENSION_LABELS[key] + "：" + (dim.label || "—");
    })
    .join(" / ");
}

function m34HistoryLabels(dimensions) {
  return ["method", "object", "scenario", "data"]
    .map((key) => {
      const dim = (dimensions && dimensions[key]) || {};
      return dim.label || "—";
    })
    .join(" / ");
}

function m34RenderEvidence(record, historyHost) {
  const paper = record.paper || {};
  m34Refs.evidenceTitle.textContent = paper.title || "无标题文献";
  m34Refs.evidenceSub.textContent = [
    paper.year,
    paper.journal,
    paper.source_filename,
    "RIS 字段证据",
  ]
    .filter(Boolean)
    .join(" · ");
  m34Refs.evidenceBody.replaceChildren();

  const header = m34El("div", "m34-evidence-header");
  header.appendChild(m34SourceBadge(record));
  header.appendChild(m34AnalysisBadge(record.analysis_status));
  if (record.is_stub) {
    header.appendChild(m34Badge("Stub，不是真实 AI", "stub"));
  }
  header.appendChild(
    m34Badge("模型 " + (record.model || "—"), "manual")
  );
  header.appendChild(
    m34Badge("提示词 " + (record.prompt_version || "—"), "manual")
  );
  m34Refs.evidenceBody.appendChild(header);

  const summaryGrid = m34El("div", "m34-evidence-summary");
  ["method", "object", "scenario", "data"].forEach((key) => {
    const dim = (record.dimensions && record.dimensions[key]) || {};
    const card = m34El("div", "m34-dim-summary");
    card.appendChild(m34El("span", "", M34_DIMENSION_LABELS[key]));
    card.appendChild(m34El("strong", "", dim.label || "—"));
    summaryGrid.appendChild(card);
  });
  m34Refs.evidenceBody.appendChild(summaryGrid);

  if (paper.missing_abstract) {
    m34Refs.evidenceBody.appendChild(
      m34El(
        "div",
        "notice",
        "该 RIS 记录缺摘要。AI/Stub 只能依据标题与关键词，证据不足时标低置信；不得补写摘要。"
      )
    );
  }

  ["method", "object", "scenario", "data"].forEach((key) => {
    const dim = (record.dimensions && record.dimensions[key]) || {};
    const block = m34El("div", "m34-evidence-block");
    const head = m34El("div", "m34-evidence-block-head");
    head.appendChild(
      m34El(
        "strong",
        "",
        M34_DIMENSION_LABELS[key] + "：" + (dim.label || "—")
      )
    );
    const badges = m34El("div", "m34-status-stack");
    badges.appendChild(
      m34Badge(
        dim.evidence_status === "verified"
          ? "证据已核验"
          : dim.evidence_status === "manual"
          ? "人工校正"
          : "低置信",
        dim.evidence_status === "verified"
          ? "verified"
          : dim.evidence_status === "manual"
          ? "manual"
          : "low"
      )
    );
    if (dim.source === "stub") badges.appendChild(m34Badge("Stub", "stub"));
    head.appendChild(badges);
    block.appendChild(head);
    block.appendChild(
      m34El(
        "div",
        "m34-evidence-source",
        "来源：" +
          m34DimensionSourceLabel(dim.source) +
          " · 置信度：" +
          m34ConfidenceLabel(dim.confidence) +
          " · 证据字段：" +
          (M34_FIELD_LABELS[dim.evidence_field] || "无")
      )
    );
    if (dim.evidence_status === "verified" && dim.evidence_quote) {
      block.appendChild(
        m34El("div", "m34-evidence-quote", dim.evidence_quote)
      );
    } else {
      block.appendChild(
        m34El(
          "div",
          "m34-evidence-quote is-missing",
          dim.evidence_status === "manual"
            ? "人工校正标签未绑定 AI 证据。"
            : "没有可核验的原文证据；该标签已标低置信，不作为已证实结论。"
        )
      );
    }
    if (dim.warning) {
      block.appendChild(m34El("p", "m34-evidence-warning", dim.warning));
    }
    m34Refs.evidenceBody.appendChild(block);
  });

  const textSection = m34El("div", "m34-evidence-block");
  textSection.appendChild(
    m34El("div", "detail-label", "RIS 摘要原文")
  );
  textSection.appendChild(
    m34El(
      "div",
      "m34-fulltext",
      paper.abstract || "该 RIS 记录未提供摘要。"
    )
  );
  textSection.appendChild(m34El("div", "detail-label", "关键词"));
  const keywords = m34El("div", "tags");
  (paper.keywords || []).forEach((keyword) => {
    keywords.appendChild(m34El("span", "tag", keyword));
  });
  if (!keywords.childNodes.length) {
    keywords.appendChild(m34El("span", "cell-muted", "未提供关键词"));
  }
  textSection.appendChild(keywords);
  m34Refs.evidenceBody.appendChild(textSection);

  const note = m34El(
    "p",
    "m34-field-note",
    "证据核验规则：引用必须能在 RIS 标题、摘要或关键词中做 NFKC/大小写/空白归一化后匹配；找不到的引用不会作为证据展示。"
  );
  m34Refs.evidenceBody.appendChild(note);
  m34Refs.evidenceBody.appendChild(historyHost);
}

async function m34OpenEvidence(paperId) {
  const record = m34State.dimensionMap.get(paperId);
  if (!record) {
    m34Toast("找不到该文献的标注记录，请刷新分析页。", "error");
    return;
  }
  if (m34Refs.cellDialog.open) m34Refs.cellDialog.close();
  const historyHost = m34El("div", "m34-history-block");
  historyHost.appendChild(m34El("h3", "", "修订历史"));
  historyHost.appendChild(
    m34El("div", "m34-history-item", "正在读取历史…")
  );
  m34RenderEvidence(record, historyHost);
  if (!m34Refs.evidenceDialog.open) m34Refs.evidenceDialog.showModal();

  const seq = ++m34State.evidenceSeq;
  try {
    const params = new URLSearchParams();
    params.set("paper_id", paperId);
    params.set("limit", "20");
    const data = await m34Api(
      "/api/projects/" +
        encodeURIComponent(
          record.project_id || (m34Project() ? m34Project().id : "")
        ) +
        "/dimensions/history?" +
        params.toString()
    );
    if (seq !== m34State.evidenceSeq) return;
    historyHost.replaceChildren(m34El("h3", "", "修订历史"));
    const items = Array.isArray(data.items) ? data.items : [];
    if (items.length === 0) {
      historyHost.appendChild(
        m34El(
          "div",
          "m34-history-item",
          "暂无修订记录；当前标签来自首次抽取，可追溯至对应分析运行。"
        )
      );
      return;
    }
    const changedByLabels = {
      extraction: "自动抽取",
      rerun: "重新分析",
      user: "用户校正",
    };
    items.forEach((item) => {
      const node = m34El("div", "m34-history-item");
      node.appendChild(
        m34El(
          "strong",
          "",
          m34FormatDate(item.created_at) +
            " · " +
            (changedByLabels[item.changed_by] || item.changed_by)
        )
      );
      node.appendChild(
        m34El(
          "div",
          "",
          "旧：" +
            (m34HistoryLabels(item.old_dimensions) || "—") +
            " → 新：" +
            m34HistoryLabels(item.new_dimensions)
        )
      );
      if (item.reason) node.appendChild(m34El("div", "", item.reason));
      historyHost.appendChild(node);
    });
  } catch (error) {
    if (seq !== m34State.evidenceSeq) return;
    historyHost.replaceChildren(
      m34El("h3", "", "修订历史"),
      m34El("div", "m34-history-item", "历史读取失败：" + error.message)
    );
  }
}

function m34BindEvents() {
  if (m34Refs.settingsNavButton) {
    m34Refs.settingsNavButton.addEventListener("click", m34ShowSettings);
  }
  if (m34Refs.settingsButton) {
    m34Refs.settingsButton.addEventListener("click", m34ShowSettings);
  }
  if (m34Refs.backToProjectButton) {
    m34Refs.backToProjectButton.addEventListener("click", m34LeaveSettings);
  }

  document.querySelectorAll(".step[data-view]").forEach((step) => {
    step.addEventListener("click", () => {
      if (m34Refs.settingsNavButton) {
        m34Refs.settingsNavButton.classList.remove("is-active");
        m34Refs.settingsNavButton.removeAttribute("aria-current");
      }
      if (step.dataset.view === "analysis" && m34Project()) {
        m34LoadAnalysis();
      }
    });
  });

  const projectSwitch = m34ById("projectSwitch");
  if (projectSwitch) {
    projectSwitch.addEventListener("change", () => {
      if (m34Refs.settingsNavButton) {
        m34Refs.settingsNavButton.classList.remove("is-active");
        m34Refs.settingsNavButton.removeAttribute("aria-current");
      }
    });
  }

  if (m34Refs.refreshButton) {
    m34Refs.refreshButton.addEventListener("click", () => m34LoadAnalysis());
  }
  if (m34Refs.analyzePendingButton) {
    m34Refs.analyzePendingButton.addEventListener("click", () =>
      m34RunAnalysis("pending")
    );
  }
  if (m34Refs.analyzeAllButton) {
    m34Refs.analyzeAllButton.addEventListener("click", () =>
      m34RunAnalysis("all")
    );
  }
  if (m34Refs.scenarioFilter) {
    m34Refs.scenarioFilter.addEventListener("change", () => m34LoadMatrix());
  }
  if (m34Refs.dataFilter) {
    m34Refs.dataFilter.addEventListener("change", () => m34LoadMatrix());
  }

  if (m34Refs.configForm) {
    m34Refs.configForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      await m34SaveConfig(true);
    });
  }
  if (m34Refs.provider) {
    m34Refs.provider.addEventListener("change", () => {
      m34Refs.stubNotice.hidden = m34Refs.provider.value !== "stub";
    });
  }
  if (m34Refs.testButton) {
    m34Refs.testButton.addEventListener("click", m34TestConnection);
  }
  if (m34Refs.clearKeyButton) {
    m34Refs.clearKeyButton.addEventListener("click", m34ClearApiKey);
  }
  if (m34Refs.privacyDetailsButton) {
    m34Refs.privacyDetailsButton.addEventListener("click", m34OpenPrivacyDialog);
  }
  if (m34Refs.acceptConsentButton) {
    m34Refs.acceptConsentButton.addEventListener("click", m34OpenPrivacyDialog);
  }
  if (m34Refs.revokeConsentButton) {
    m34Refs.revokeConsentButton.addEventListener("click", m34RevokeConsent);
  }
  if (m34Refs.consentCheckbox) {
    m34Refs.consentCheckbox.addEventListener("change", () => {
      m34Refs.consentAcceptButton.disabled =
        !m34Refs.consentCheckbox.checked;
    });
  }
  if (m34Refs.consentAcceptButton) {
    m34Refs.consentAcceptButton.addEventListener("click", m34AcceptConsent);
  }
  if (m34Refs.clearAuditButton) {
    m34Refs.clearAuditButton.addEventListener("click", m34ClearAudit);
  }

  [m34Refs.privacyDialog, m34Refs.cellDialog, m34Refs.evidenceDialog].forEach(
    (dialog) => {
      if (!dialog) return;
      dialog.addEventListener("click", (event) => {
        if (event.target === dialog) dialog.close();
      });
    }
  );
}

m34BindEvents();
