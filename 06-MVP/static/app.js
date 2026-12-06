"use strict";

const STORAGE_KEY = "litgap.lastProjectId";
const MAX_FILES = 20;
const MAX_FILE_BYTES = 10 * 1024 * 1024;
const MAX_TOTAL_BYTES = 30 * 1024 * 1024;

const state = {
  view: "topic",
  projects: [],
  project: null,
  library: null,
  libraryProjectId: null,
  libraryLoading: false,
  libraryError: "",
  libraryRequestNo: 0,
  query: "",
  filter: "all",
  uploadBusy: false,
  activePaperId: null,
  activePaper: null,
  dirty: false,
  creatingProject: false,
  savingProject: false,
  deletingPaper: false,
  searchTimer: null,
};

const refs = {
  healthBadge: byId("healthBadge"),
  healthText: byId("healthText"),
  projectSwitch: byId("projectSwitch"),
  newProjectButton: byId("newProjectButton"),
  sideProjectName: byId("sideProjectName"),
  sideTopic: byId("sideTopic"),
  sidePaperCount: byId("sidePaperCount"),
  sideUpdated: byId("sideUpdated"),
  topicNewProjectButton: byId("topicNewProjectButton"),
  emptyNewProjectButton: byId("emptyNewProjectButton"),
  topicEmpty: byId("topicEmpty"),
  topicContent: byId("topicContent"),
  projectForm: byId("projectForm"),
  projectNameInput: byId("projectNameInput"),
  projectTopicInput: byId("projectTopicInput"),
  projectQuestionInput: byId("projectQuestionInput"),
  projectFormError: byId("projectFormError"),
  projectSaveState: byId("projectSaveState"),
  saveProjectButton: byId("saveProjectButton"),
  savedProjectsSection: byId("savedProjectsSection"),
  projectList: byId("projectList"),
  projectCountLabel: byId("projectCountLabel"),
  uploadRisButton: byId("uploadRisButton"),
  refreshLibraryButton: byId("refreshLibraryButton"),
  risDropzone: byId("risDropzone"),
  risInput: byId("risInput"),
  uploadStatus: byId("uploadStatus"),
  importSummary: byId("importSummary"),
  statTotal: byId("statTotal"),
  statMissing: byId("statMissing"),
  statDoi: byId("statDoi"),
  statFiltered: byId("statFiltered"),
  librarySearch: byId("librarySearch"),
  libraryFilter: byId("libraryFilter"),
  libraryCount: byId("libraryCount"),
  paperTableWrap: byId("paperTableWrap"),
  paperTableBody: byId("paperTableBody"),
  libraryEmpty: byId("libraryEmpty"),
  analysisProjectName: byId("analysisProjectName"),
  analysisPaperCount: byId("analysisPaperCount"),
  analysisMissingCount: byId("analysisMissingCount"),
  reportProjectName: byId("reportProjectName"),
  reportPaperCount: byId("reportPaperCount"),
  projectDialog: byId("projectDialog"),
  newProjectForm: byId("newProjectForm"),
  newProjectName: byId("newProjectName"),
  newProjectTopic: byId("newProjectTopic"),
  newProjectQuestion: byId("newProjectQuestion"),
  newProjectError: byId("newProjectError"),
  newProjectSubmit: byId("newProjectSubmit"),
  paperDialog: byId("paperDialog"),
  paperDialogTitle: byId("paperDialogTitle"),
  paperDialogSub: byId("paperDialogSub"),
  paperDialogBody: byId("paperDialogBody"),
  deletePaperButton: byId("deletePaperButton"),
  toastRegion: byId("toastRegion"),
};

const stepButtons = Array.from(document.querySelectorAll(".step[data-view]"));
const pages = Array.from(document.querySelectorAll(".page[data-page]"));

function byId(id) {
  return document.getElementById(id);
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function append(parent, ...children) {
  children.forEach((child) => {
    if (child) parent.appendChild(child);
  });
  return parent;
}

async function api(path, options = {}) {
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
    const message =
      payload && payload.error
        ? payload.error
        : "请求失败（HTTP " + response.status + "）。";
    throw new Error(message);
  }
  return payload;
}

function showToast(message, kind = "info") {
  const toast = el("div", "toast" + (kind === "error" ? " is-error" : kind === "ok" ? " is-ok" : ""));
  toast.textContent = message;
  if (kind === "error") toast.setAttribute("role", "alert");
  refs.toastRegion.appendChild(toast);
  window.setTimeout(() => {
    toast.classList.add("is-leaving");
    window.setTimeout(() => toast.remove(), 220);
  }, 4600);
}

function setHealth(ok, text) {
  refs.healthBadge.classList.remove("is-pending", "is-ok", "is-error");
  refs.healthBadge.classList.add(ok ? "is-ok" : "is-error");
  refs.healthText.textContent = text;
}

async function checkHealth() {
  try {
    const data = await api("/api/health");
    if (data && data.ok) {
      setHealth(true, "本地服务正常 · v" + data.version);
    } else {
      setHealth(false, "本地服务异常");
    }
  } catch (error) {
    setHealth(false, "本地服务未连接");
  }
}

function readStoredProjectId() {
  try {
    return window.localStorage.getItem(STORAGE_KEY) || "";
  } catch (error) {
    return "";
  }
}

function storeProjectId(projectId) {
  try {
    if (projectId) window.localStorage.setItem(STORAGE_KEY, projectId);
    else window.localStorage.removeItem(STORAGE_KEY);
  } catch (error) {
    // Local storage may be unavailable in hardened browser profiles.
  }
}

function formatDate(value) {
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

function updateProjectFormState(text, kind) {
  refs.projectSaveState.textContent = text;
  refs.projectSaveState.classList.remove("is-dirty", "is-saving", "is-error");
  if (kind) refs.projectSaveState.classList.add(kind);
}

function fillProjectForm(project) {
  refs.projectNameInput.value = project ? project.name : "";
  refs.projectTopicInput.value = project ? project.topic : "";
  refs.projectQuestionInput.value = project ? project.research_question : "";
  refs.projectFormError.hidden = true;
  refs.projectFormError.textContent = "";
  state.dirty = false;
  updateProjectFormState("已保存");
}

function renderProjectSwitch() {
  const currentId = state.project ? state.project.id : "";
  refs.projectSwitch.replaceChildren();
  const placeholder = document.createElement("option");
  placeholder.value = "";
  placeholder.textContent =
    state.projects.length === 0 ? "尚未选择项目" : "选择项目";
  placeholder.disabled = true;
  refs.projectSwitch.appendChild(placeholder);

  state.projects.forEach((project) => {
    const option = document.createElement("option");
    option.value = project.id;
    option.textContent = project.name;
    refs.projectSwitch.appendChild(option);
  });

  if (currentId) refs.projectSwitch.value = currentId;
  refs.projectSwitch.disabled = state.projects.length === 0;
}

function renderProjectList() {
  refs.projectList.replaceChildren();
  refs.projectCountLabel.textContent = state.projects.length + " 个项目";
  refs.savedProjectsSection.hidden = state.projects.length === 0;

  if (state.projects.length === 0) {
    refs.projectList.appendChild(
      el("div", "project-empty", "还没有已保存项目。点击“新建项目”开始。")
    );
    return;
  }

  state.projects.forEach((project) => {
    const isCurrent = state.project && state.project.id === project.id;
    const item = el("div", "project-item" + (isCurrent ? " is-current" : ""));
    const main = el("div", "project-main");
    const nameLine = el("div", "project-name-line");
    append(
      nameLine,
      el("span", "project-name", project.name),
      isCurrent ? el("span", "current-badge", "当前") : null
    );
    const topic = el("div", "project-topic", project.topic);
    topic.title = project.topic;
    const meta = el("div", "project-meta");
    append(
      meta,
      el("span", "", (project.paper_count || 0) + " 篇文献"),
      el("span", "", (project.missing_abstract_count || 0) + " 篇缺摘要"),
      el("span", "", "更新于 " + formatDate(project.updated_at))
    );
    append(main, nameLine, topic, meta);
    const openButton = el("button", "btn btn-secondary btn-sm project-open", "打开");
    openButton.type = "button";
    openButton.addEventListener("click", () => openProject(project.id));
    append(item, main, openButton);
    refs.projectList.appendChild(item);
  });
}

function renderProjectState() {
  const hasProject = Boolean(state.project);
  refs.topicEmpty.hidden = hasProject;
  refs.topicContent.hidden = !hasProject;
  renderProjectList();
  renderProjectSwitch();
  renderSidebar();
  renderReadiness();
  renderLibraryAvailability();
}

function renderSidebar() {
  if (!state.project) {
    refs.sideProjectName.textContent = "尚未打开项目";
    refs.sideTopic.textContent = "创建或打开一个项目开始。";
    refs.sidePaperCount.textContent = "0 篇文献";
    refs.sideUpdated.textContent = "—";
    return;
  }
  refs.sideProjectName.textContent = state.project.name;
  refs.sideTopic.textContent = state.project.topic || "未填写研究主题";
  refs.sideTopic.title = state.project.topic || "";
  refs.sidePaperCount.textContent = (state.project.paper_count || 0) + " 篇文献";
  refs.sideUpdated.textContent = "更新于 " + formatDate(state.project.updated_at);
}

function renderReadiness() {
  const name = state.project ? state.project.name : "尚未打开项目";
  const count = state.project ? state.project.paper_count || 0 : 0;
  const missing = state.project ? state.project.missing_abstract_count || 0 : 0;
  refs.analysisProjectName.textContent = name;
  refs.analysisPaperCount.textContent = String(count);
  refs.analysisMissingCount.textContent = String(missing);
  refs.reportProjectName.textContent = name;
  refs.reportPaperCount.textContent = String(count);
}

function renderLibraryAvailability() {
  const disabled = !state.project;
  refs.librarySearch.disabled = disabled;
  refs.libraryFilter.disabled = disabled;
  refs.uploadRisButton.disabled = disabled || state.uploadBusy;
  refs.refreshLibraryButton.disabled = disabled;
}

function showView(view) {
  if (view !== "topic" && !state.project) {
    showToast("请先创建或打开一个项目。", "error");
    view = "topic";
  }
  state.view = view;
  stepButtons.forEach((button) => {
    const active = button.dataset.view === view;
    button.classList.toggle("is-active", active);
    if (active) button.setAttribute("aria-current", "step");
    else button.removeAttribute("aria-current");
  });
  pages.forEach((page) => {
    page.hidden = page.dataset.page !== view;
  });
  byId("mainContent").scrollTop = 0;

  if (view === "literature") {
    if (state.library && state.libraryProjectId === state.project.id) renderLibrary();
    else loadPapers();
  }
}

async function loadProjects() {
  try {
    const data = await api("/api/projects");
    state.projects = Array.isArray(data.items) ? data.items : [];
    if (state.project) {
      const summary = state.projects.find((item) => item.id === state.project.id);
      if (summary) {
        state.project.paper_count = summary.paper_count;
        state.project.missing_abstract_count = summary.missing_abstract_count;
        state.project.updated_at = summary.updated_at;
        state.project.name = summary.name;
        state.project.topic = summary.topic;
      } else {
        state.project = null;
        storeProjectId("");
      }
    }
    renderProjectState();
    return true;
  } catch (error) {
    showToast(error.message, "error");
    return false;
  }
}

async function openProject(projectId, options = {}) {
  if (!projectId) return;
  if (state.uploadBusy) {
    showToast("正在导入 PDF / RIS，请等待本次导入完成后再切换项目。", "error");
    renderProjectSwitch();
    return;
  }
  try {
    const project = await api("/api/projects/" + encodeURIComponent(projectId));
    state.project = project;
    state.library = null;
    state.libraryProjectId = null;
    state.libraryError = "";
    state.libraryRequestNo += 1;
    window.clearTimeout(state.searchTimer);
    state.query = "";
    state.filter = "all";
    state.activePaperId = null;
    state.activePaper = null;
    refs.librarySearch.value = "";
    refs.libraryFilter.value = "all";
    refs.importSummary.hidden = true;
    refs.importSummary.replaceChildren();
    refs.uploadStatus.hidden = true;
    refs.uploadStatus.classList.remove("is-error");
    if (refs.paperDialog.open) refs.paperDialog.close();
    storeProjectId(project.id);
    fillProjectForm(project);
    renderProjectState();
    showView(options.view || "topic");
  } catch (error) {
    showToast(error.message, "error");
    renderProjectSwitch();
    renderProjectList();
  }
}

function syncProjectCountsFromLibrary(data) {
  if (!state.project) return;
  state.project.paper_count = data.total;
  state.project.missing_abstract_count = data.missing_abstract;
  const summary = state.projects.find((item) => item.id === state.project.id);
  if (summary) {
    summary.paper_count = data.total;
    summary.missing_abstract_count = data.missing_abstract;
  }
  renderProjectList();
  renderSidebar();
  renderReadiness();
}

function setLibraryEmpty(title, description) {
  const strong = refs.libraryEmpty.querySelector("strong");
  const paragraph = refs.libraryEmpty.querySelector("p");
  if (strong) strong.textContent = title;
  if (paragraph) paragraph.textContent = description;
}

function renderLibrary() {
  const data = state.library;
  const items = data && Array.isArray(data.items) ? data.items : [];

  refs.statTotal.textContent = String(data ? data.total : 0);
  refs.statMissing.textContent = String(data ? data.missing_abstract : 0);
  refs.statDoi.textContent = String(data ? data.with_doi : 0);
  refs.statFiltered.textContent = String(data ? data.filtered_total : 0);

  if (state.libraryLoading) {
    refs.libraryCount.textContent = data ? "正在刷新…" : "正在读取…";
  } else if (data) {
    const filtered = state.query || state.filter !== "all";
    refs.libraryCount.textContent = filtered
      ? "显示 " + data.filtered_total + " / " + data.total + " 篇"
      : "共 " + data.total + " 篇";
  } else {
    refs.libraryCount.textContent = "共 0 篇";
  }

  refs.paperTableBody.replaceChildren();
  items.forEach((paper) => {
    refs.paperTableBody.appendChild(createPaperRow(paper));
  });

  refs.paperTableWrap.hidden = items.length === 0;
  refs.libraryEmpty.hidden = items.length > 0;

  if (items.length > 0) return;

  if (!state.project) {
    setLibraryEmpty("尚未打开项目", "请先从“研究主题”创建或打开一个项目。");
  } else if (state.libraryLoading) {
    setLibraryEmpty("正在读取文献库", "请稍候。");
  } else if (state.libraryError && !data) {
    setLibraryEmpty("无法读取文献库", state.libraryError);
  } else if (!data) {
    setLibraryEmpty("文献库尚未载入", "点击“刷新文献库”重试。");
  } else if (data.total === 0) {
    setLibraryEmpty("文献库为空", "上传 PDF / RIS 文件后，解析结果会出现在这里。");
  } else {
    setLibraryEmpty(
      "没有符合条件的文献",
      "调整搜索关键词、切换筛选条件，或清空筛选后重试。"
    );
  }
}

function createPaperRow(paper) {
  const row = document.createElement("tr");

  const paperCell = document.createElement("td");
  const titleButton = el("button", "paper-title", paper.title || "无标题记录");
  titleButton.type = "button";
  titleButton.title = paper.title || "";
  titleButton.addEventListener("click", () => openPaperPreview(paper.id));
  const subtitleParts = [];
  if (paper.authors && paper.authors.length) {
    subtitleParts.push(paper.authors.join("；"));
  }
  if (paper.journal) subtitleParts.push(paper.journal);
  const subtitle = el(
    "div",
    "paper-sub",
    subtitleParts.length ? subtitleParts.join(" · ") : "作者 / 期刊未提供"
  );
  subtitle.title = subtitle.textContent;
  const tags = el("div", "tags");
  append(tags, el("span", "tag tag-source", paper.source_type || "RIS"));
  if (paper.source_filename) {
    const fileTag = el("span", "tag", paper.source_filename);
    fileTag.title = paper.source_filename;
    tags.appendChild(fileTag);
  }
  append(paperCell, titleButton, subtitle, tags);

  const yearCell = el("td", "cell-year", paper.year || "—");
  const keywordCell = el("td", "cell-keywords");
  if (paper.keywords && paper.keywords.length) {
    const list = el("div", "keyword-list");
    paper.keywords.slice(0, 4).forEach((keyword) => {
      const tag = el("span", "tag", keyword);
      tag.title = keyword;
      list.appendChild(tag);
    });
    if (paper.keywords.length > 4) {
      list.appendChild(el("span", "tag", "+" + (paper.keywords.length - 4)));
    }
    keywordCell.appendChild(list);
  } else {
    keywordCell.appendChild(el("span", "cell-muted", "—"));
  }

  const abstractCell = document.createElement("td");
  abstractCell.appendChild(
    paper.missing_abstract
      ? el("span", "badge badge-missing", "缺摘要")
      : el("span", "badge badge-ok", "有摘要")
  );

  const doiCell = document.createElement("td");
  const doi = el("span", "doi-text", paper.doi || "—");
  if (paper.doi) doi.title = paper.doi;
  doiCell.appendChild(doi);

  const actionCell = el("td", "right");
  const actions = el("div", "row-actions");
  const previewButton = el("button", "link-btn", "预览");
  previewButton.type = "button";
  previewButton.addEventListener("click", () => openPaperPreview(paper.id));
  const deleteButton = el("button", "link-btn danger", "删除");
  deleteButton.type = "button";
  deleteButton.addEventListener("click", () => deletePaper(paper.id, false));
  append(actions, previewButton, deleteButton);
  actionCell.appendChild(actions);

  append(row, paperCell, yearCell, keywordCell, abstractCell, doiCell, actionCell);
  return row;
}

async function loadPapers() {
  if (!state.project) return;
  const projectId = state.project.id;
  if (state.libraryProjectId !== projectId) {
    state.library = null;
    state.libraryProjectId = projectId;
  }
  const requestNo = ++state.libraryRequestNo;
  state.libraryLoading = true;
  state.libraryError = "";
  renderLibrary();

  try {
    const params = new URLSearchParams();
    if (state.query) params.set("q", state.query);
    if (state.filter) params.set("filter", state.filter);
    const data = await api(
      "/api/projects/" + encodeURIComponent(projectId) + "/papers?" + params.toString()
    );
    if (requestNo !== state.libraryRequestNo || !state.project || state.project.id !== projectId) {
      return;
    }
    state.library = data;
    state.libraryProjectId = projectId;
    syncProjectCountsFromLibrary(data);
  } catch (error) {
    if (requestNo !== state.libraryRequestNo) return;
    state.libraryError = error.message;
    showToast(error.message, "error");
  } finally {
    if (requestNo === state.libraryRequestNo) {
      state.libraryLoading = false;
      renderLibrary();
    }
  }
}

function tagList(keywords) {
  const list = el("div", "keyword-list");
  if (!keywords || keywords.length === 0) {
    list.appendChild(el("span", "cell-muted", "未提供关键词"));
    return list;
  }
  keywords.forEach((keyword) => list.appendChild(el("span", "tag", keyword)));
  return list;
}

function detailBlock(label, value, options = {}) {
  const block = el("div", "detail-block" + (options.wide ? " is-wide" : ""));
  block.appendChild(el("div", "detail-label", label));
  if (value instanceof Node) block.appendChild(value);
  else {
    block.appendChild(
      el("div", "detail-value" + (options.preWrap ? " pre-wrap" : ""), value || "—")
    );
  }
  return block;
}

async function openPaperPreview(paperId) {
  if (!state.project) return;
  state.activePaperId = paperId;
  state.activePaper = null;
  refs.paperDialogTitle.textContent = "正在读取文献";
  refs.paperDialogSub.textContent = "文献记录";
  refs.paperDialogBody.replaceChildren(el("div", "dialog-loading", "正在读取文献记录…"));
  refs.deletePaperButton.disabled = true;
  if (!refs.paperDialog.open) refs.paperDialog.showModal();

  try {
    const paper = await api(
      "/api/projects/" +
        encodeURIComponent(state.project.id) +
        "/papers/" +
        encodeURIComponent(paperId)
    );
    if (state.activePaperId !== paperId) return;
    state.activePaper = paper;
    renderPaperDialog(paper);
  } catch (error) {
    if (refs.paperDialog.open) refs.paperDialog.close();
    showToast(error.message, "error");
  }
}

function renderPaperDialog(paper) {
  refs.paperDialogTitle.textContent = paper.title || "无标题记录";
  refs.paperDialogSub.textContent = [paper.year, paper.journal, paper.source_type]
    .filter(Boolean)
    .join(" · ");
  refs.paperDialogBody.replaceChildren();

  const grid = el("div", "paper-detail-grid");
  append(
    grid,
    detailBlock("作者", paper.authors && paper.authors.length ? paper.authors.join("；") : "—", { wide: true }),
    detailBlock("年份", paper.year || "—"),
    detailBlock("期刊", paper.journal || "—"),
    detailBlock("DOI", paper.doi || "—"),
    detailBlock("来源文件", paper.source_filename || "—"),
    detailBlock("关键词", tagList(paper.keywords), { wide: true }),
    detailBlock("导入时间", formatDate(paper.created_at))
  );
  refs.paperDialogBody.appendChild(grid);

  const abstractHeader = el("div", "detail-label", "摘要");
  refs.paperDialogBody.appendChild(abstractHeader);
  refs.paperDialogBody.appendChild(
    el(
      "div",
      "abstract-text",
      paper.abstract || "该文献未提供摘要。"
    )
  );
  if (paper.missing_abstract) {
    refs.paperDialogBody.appendChild(
      el(
        "div",
        "notice",
        "缺摘要：后续 AI 分析只能使用标题、关键词与题录字段，并须降低置信度；不得生成或补写摘要内容。"
      )
    );
  }

  const divider = el("hr", "detail-divider");
  refs.paperDialogBody.appendChild(divider);
  refs.paperDialogBody.appendChild(
    el(
      "div",
      "detail-footnote",
      "证据粒度：题录字段（标题、摘要、关键词、DOI），无 PDF 全文页码。当前版本未执行 AI 分析，也不生成研究缺口结论。"
    )
  );
  refs.deletePaperButton.disabled = false;
}

async function deletePaper(paperId, fromDialog) {
  if (!state.project || state.deletingPaper) return;
  const source =
    (state.activePaper && state.activePaper.id === paperId ? state.activePaper : null) ||
    (state.library && state.library.items
      ? state.library.items.find((item) => item.id === paperId)
      : null);
  const title = source && source.title ? source.title : "这篇文献";
  const confirmed = window.confirm(
    "从当前项目删除《" + title.slice(0, 60) + "》？\n只从本地项目移除，不会改动原始文件。"
  );
  if (!confirmed) return;

  state.deletingPaper = true;
  refs.deletePaperButton.disabled = true;
  try {
    await api(
      "/api/projects/" +
        encodeURIComponent(state.project.id) +
        "/papers/" +
        encodeURIComponent(paperId),
      { method: "DELETE" }
    );
    if (refs.paperDialog.open) refs.paperDialog.close();
    state.activePaperId = null;
    state.activePaper = null;
    showToast("文献已从当前项目删除。", "ok");
    await loadPapers();
    await loadProjects();
  } catch (error) {
    showToast(error.message, "error");
    if (fromDialog) refs.deletePaperButton.disabled = false;
  } finally {
    state.deletingPaper = false;
  }
}

function setUploadBusy(busy) {
  state.uploadBusy = busy;
  refs.uploadRisButton.disabled = busy || !state.project;
  refs.risDropzone.classList.toggle("is-uploading", busy);
  refs.risInput.disabled = busy;
  refs.risDropzone.setAttribute("aria-disabled", busy ? "true" : "false");
}

function showUploadStatus(message, isError) {
  refs.uploadStatus.textContent = message;
  refs.uploadStatus.hidden = !message;
  refs.uploadStatus.classList.toggle("is-error", Boolean(isError));
}

function renderImportSummary(result) {
  refs.importSummary.replaceChildren();
  const totals = result && result.totals ? result.totals : {};
  const files = result && Array.isArray(result.files) ? result.files : [];
  const head = el("div", "import-head");
  append(
    head,
    el("strong", "", "最近一次导入"),
    el("span", "section-count", (totals.files || 0) + " 个文件")
  );
  const totalsLine = el(
    "p",
    "import-totals",
    "解析记录 " +
      (totals.records || 0) +
      " 条 · 新增 " +
      (totals.imported || 0) +
      " 篇 · 重复 " +
      (totals.duplicates || 0) +
      " 篇 · 跳过 " +
      (totals.invalid || 0) +
      " 条"
  );
  const list = el("div", "import-files");
  files.forEach((file) => {
    const accepted = Boolean(file.accepted);
    const fileNode = el(
      "div",
      "import-file" + (!accepted ? " is-error" : "")
    );
    const fileHead = el("div", "import-file-head");
    const name = el("span", "import-file-name", file.filename || "未命名文件");
    name.title = file.filename || "";
    const metaText = accepted
      ? (file.encoding || file.format || "—") +
        " · 记录 " +
        (file.records || 0) +
        " · 新增 " +
        (file.imported || 0) +
        " · 重复 " +
        (file.duplicates || 0) +
        (file.invalid ? " · 跳过 " + file.invalid : "")
      : "未导入";
    append(fileHead, name, el("span", "import-file-meta", metaText));
    fileNode.appendChild(fileHead);

    if (Array.isArray(file.warnings) && file.warnings.length) {
      const warnings = el("ul", "import-issues is-warning");
      file.warnings.forEach((warning) => warnings.appendChild(el("li", "", warning)));
      fileNode.appendChild(warnings);
    }
    if (Array.isArray(file.errors) && file.errors.length) {
      const errors = el("ul", "import-issues");
      file.errors.forEach((error) => errors.appendChild(el("li", "", error)));
      fileNode.appendChild(errors);
    }
    list.appendChild(fileNode);
  });
  append(refs.importSummary, head, totalsLine, list);
  refs.importSummary.hidden = false;
}

async function uploadFiles(fileList) {
  if (!state.project) {
    showToast("请先创建或打开一个项目。", "error");
    return;
  }
  if (state.uploadBusy) return;
  const files = Array.from(fileList || []);
  if (files.length === 0) return;
  if (files.length > MAX_FILES) {
    showToast("单次最多上传 " + MAX_FILES + " 个文件。", "error");
    return;
  }
  const oversized = files.find((file) => file.size > MAX_FILE_BYTES);
  if (oversized) {
    showToast("文件「" + oversized.name + "」超过 10 MB 限制。", "error");
    return;
  }
  const totalBytes = files.reduce((sum, file) => sum + file.size, 0);
  if (totalBytes > MAX_TOTAL_BYTES) {
    showToast("本次上传总大小超过 30 MB 限制。", "error");
    return;
  }

  const projectId = state.project.id;
  setUploadBusy(true);
  showUploadStatus("正在上传并解析 " + files.length + " 个文件…", false);
  refs.importSummary.hidden = true;
  refs.importSummary.replaceChildren();

  const formData = new FormData();
  files.forEach((file) => formData.append("files", file, file.name));

  let failed = false;
  try {
    const result = await api(
      "/api/projects/" + encodeURIComponent(projectId) + "/ris",
      { method: "POST", body: formData }
    );
    renderImportSummary(result);
    const totals = result.totals || {};
    showToast(
      "导入完成：新增 " +
        (totals.imported || 0) +
        " 篇，重复 " +
        (totals.duplicates || 0) +
        " 篇。",
      totals.imported > 0 ? "ok" : "info"
    );
    showUploadStatus("", false);
    if (state.project && state.project.id === projectId) {
      await loadPapers();
      await loadProjects();
    }
  } catch (error) {
    failed = true;
    showUploadStatus(error.message, true);
    showToast(error.message, "error");
  } finally {
    setUploadBusy(false);
    refs.risInput.value = "";
    if (!failed) showUploadStatus("", false);
  }
}

function openProjectDialog() {
  refs.newProjectForm.reset();
  refs.newProjectError.hidden = true;
  refs.newProjectError.textContent = "";
  refs.newProjectSubmit.disabled = false;
  refs.newProjectSubmit.textContent = "创建并打开";
  if (!refs.projectDialog.open) refs.projectDialog.showModal();
  window.setTimeout(() => refs.newProjectName.focus(), 30);
}

async function submitNewProject(event) {
  event.preventDefault();
  if (state.creatingProject) return;
  const name = refs.newProjectName.value.trim();
  const topic = refs.newProjectTopic.value.trim();
  const question = refs.newProjectQuestion.value.trim();
  if (!name || !topic) {
    refs.newProjectError.textContent = "项目名称和研究主题不能为空。";
    refs.newProjectError.hidden = false;
    return;
  }

  state.creatingProject = true;
  refs.newProjectSubmit.disabled = true;
  refs.newProjectSubmit.textContent = "正在创建…";
  refs.newProjectError.hidden = true;

  try {
    const project = await api("/api/projects", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name,
        topic,
        research_question: question,
      }),
    });
    refs.projectDialog.close();
    await loadProjects();
    await openProject(project.id, { view: "topic" });
    showToast("项目已创建并保存在本机。", "ok");
  } catch (error) {
    refs.newProjectError.textContent = error.message;
    refs.newProjectError.hidden = false;
  } finally {
    state.creatingProject = false;
    refs.newProjectSubmit.disabled = false;
    refs.newProjectSubmit.textContent = "创建并打开";
  }
}

function markProjectDirty() {
  if (!state.project) return;
  state.dirty = true;
  updateProjectFormState("有未保存修改", "is-dirty");
}

async function saveProject(event) {
  event.preventDefault();
  if (!state.project || state.savingProject) return;
  const name = refs.projectNameInput.value.trim();
  const topic = refs.projectTopicInput.value.trim();
  const question = refs.projectQuestionInput.value.trim();
  if (!name || !topic) {
    refs.projectFormError.textContent = "项目名称和研究主题不能为空。";
    refs.projectFormError.hidden = false;
    return;
  }

  state.savingProject = true;
  refs.projectFormError.hidden = true;
  refs.saveProjectButton.disabled = true;
  updateProjectFormState("正在保存…", "is-saving");

  try {
    const updated = await api(
      "/api/projects/" + encodeURIComponent(state.project.id),
      {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name,
          topic,
          research_question: question,
        }),
      }
    );
    state.project = updated;
    state.dirty = false;
    fillProjectForm(updated);
    await loadProjects();
    showToast("主题已保存。", "ok");
  } catch (error) {
    updateProjectFormState("保存失败", "is-error");
    refs.projectFormError.textContent = error.message;
    refs.projectFormError.hidden = false;
    showToast(error.message, "error");
  } finally {
    state.savingProject = false;
    refs.saveProjectButton.disabled = false;
  }
}

function bindEvents() {
  refs.newProjectButton.addEventListener("click", openProjectDialog);
  refs.topicNewProjectButton.addEventListener("click", openProjectDialog);
  refs.emptyNewProjectButton.addEventListener("click", openProjectDialog);
  refs.newProjectForm.addEventListener("submit", submitNewProject);
  refs.projectForm.addEventListener("submit", saveProject);

  [refs.projectNameInput, refs.projectTopicInput, refs.projectQuestionInput].forEach(
    (input) => input.addEventListener("input", markProjectDirty)
  );

  document.querySelectorAll("[data-close-dialog]").forEach((button) => {
    button.addEventListener("click", () => {
      const dialog = byId(button.dataset.closeDialog);
      if (dialog && dialog.open) dialog.close();
    });
  });

  [refs.projectDialog, refs.paperDialog].forEach((dialog) => {
    dialog.addEventListener("click", (event) => {
      if (event.target === dialog) dialog.close();
    });
  });

  stepButtons.forEach((button) => {
    button.addEventListener("click", () => showView(button.dataset.view));
  });

  refs.projectSwitch.addEventListener("change", async () => {
    const projectId = refs.projectSwitch.value;
    if (!projectId || (state.project && state.project.id === projectId)) return;
    await openProject(projectId);
  });

  refs.refreshLibraryButton.addEventListener("click", () => loadPapers());
  refs.uploadRisButton.addEventListener("click", () => {
    if (!state.project || state.uploadBusy) return;
    refs.risInput.value = "";
    refs.risInput.click();
  });

  refs.risDropzone.addEventListener("click", () => {
    if (!state.project || state.uploadBusy) return;
    refs.risInput.value = "";
    refs.risInput.click();
  });
  refs.risDropzone.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      if (!state.uploadBusy) {
        refs.risInput.value = "";
        refs.risInput.click();
      }
    }
  });
  refs.risInput.addEventListener("change", () => uploadFiles(refs.risInput.files));

  ["dragenter", "dragover"].forEach((eventName) => {
    refs.risDropzone.addEventListener(eventName, (event) => {
      event.preventDefault();
      event.stopPropagation();
      if (!state.uploadBusy) refs.risDropzone.classList.add("is-dragover");
    });
  });
  ["dragleave", "dragend"].forEach((eventName) => {
    refs.risDropzone.addEventListener(eventName, (event) => {
      event.preventDefault();
      refs.risDropzone.classList.remove("is-dragover");
    });
  });
  refs.risDropzone.addEventListener("drop", (event) => {
    event.preventDefault();
    event.stopPropagation();
    refs.risDropzone.classList.remove("is-dragover");
    if (!state.uploadBusy) uploadFiles(event.dataTransfer.files);
  });

  refs.librarySearch.addEventListener("input", () => {
    window.clearTimeout(state.searchTimer);
    state.searchTimer = window.setTimeout(() => {
      state.query = refs.librarySearch.value.trim();
      loadPapers();
    }, 260);
  });
  refs.libraryFilter.addEventListener("change", () => {
    state.filter = refs.libraryFilter.value;
    loadPapers();
  });

  refs.deletePaperButton.addEventListener("click", () => {
    if (state.activePaperId) deletePaper(state.activePaperId, true);
  });

  refs.paperDialog.addEventListener("close", () => {
    state.activePaperId = null;
    state.activePaper = null;
    refs.deletePaperButton.disabled = true;
  });
}

async function init() {
  bindEvents();
  await checkHealth();
  const loaded = await loadProjects();
  if (!loaded) {
    renderProjectState();
    showView("topic");
    return;
  }
  const storedId = readStoredProjectId();
  const target =
    state.projects.find((project) => project.id === storedId) ||
    state.projects[0] ||
    null;
  if (target) {
    await openProject(target.id, { view: "topic" });
  } else {
    renderProjectState();
    showView("topic");
  }
}

init().catch((error) => {
  showToast("页面初始化失败：" + error.message, "error");
});
