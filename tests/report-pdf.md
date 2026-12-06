# PDF 导入专项测试报告

- 报告版本：v0.1（2026-12-06）
- 报告路径：`tests/report-pdf.md`
- 测试角色：独立 Test（当前会话；未参与本轮开发，未修改实现代码与验收标准）
- 被测代码基线：git HEAD `2bc28649ad73c49db8d6ba05dd06c4b0001aa779`；工作区实现代码无改动
- 测试范围：拖拽上传接线（静态核验 + 与前端同构的 multipart HTTP 上传）、元数据 + 首页文字字段提取、异常 PDF（加密 / 扫描 / 损坏）校验
- 不在本轮范围：真实浏览器拖拽手势（环境无自动化浏览器，记 BLOCKED）、批量 PDF / 混合 PDF+RIS、空文件 / 伪装 PDF / 超大 PDF、OCR、全文与页码证据、AI 四维抽取、覆盖矩阵、候选缺口、报告导出、E2E-01
- 总体结论：**12 个 HTTP / 解析用例中 11 项 PASS、0 项 FAIL、1 项 OBSERVED（实现边界）；另前端接线静态核验 1 项 PASS；真实浏览器拖拽手势 1 项 BLOCKED（未伪造 PASS）**。本轮只证明 PDF 导入的服务端 / 解析能力，**不等同于 AC-02 正式验收结论，也不等同于整个 MVP 通过**。

> 判定依据：`05-测试与三权分立验证清单.md` RT-04（单 PDF 上传 / 解析）、RT-08（损坏 / 加密 / 扫描件）；`PRD.md` v0.5 3.1 节与 AC-02。BLOCKED 不计入 PASS；OBSERVED 为已确认的实现边界，不计入 PASS。

---

## 1. 测试环境与隔离

| 项目 | 值 |
| --- | --- |
| 执行时间 | 2026-12-06 11:25:55（最终一轮） |
| 系统 | macOS（Darwin 27.2.0），zsh |
| Python | 3.9.6 |
| PDF 依赖 | pypdf 6.21.4 |
| 被测服务 | `python3 06-MVP/app.py --port 8896 --data-dir /tmp/litgap-pdf-test-20261206/data` |
| 服务地址 | `http://127.0.0.1:8896`（只绑定回环地址） |
| 服务版本 | `litgap-mvp` v0.2，`GET /api/health` → `{"ok": true, "database": "ok"}` |
| 隔离数据目录 | `/tmp/litgap-pdf-test-20261206/data`（服务日志显示真实路径 `/private/tmp/litgap-pdf-test-20261206/data`） |
| 测试项目 ID | `75f49be2cffb4f51bf1cea61052cfc92` |
| 上传请求 | `multipart/form-data`，字段名 `files`，地址 `/api/projects/{id}/ris`，与前端 `uploadFiles()` 发出的请求结构一致 |
| 真实浏览器 | 当前环境仅有 Safari，无 Chromium / Firefox / Edge / Playwright；真实拖拽手势 BLOCKED |

### 1.1 被测代码 SHA-256（测试前后一致）

```text
d82cb25a8008d1a25ea83220abe19c3a1b82505411d7d8bef6e78424c4823357  06-MVP/app.py
307b592f931439f4cbc1bcaf4f00da1cdbefa306b13ab55c3d56321c4b4bc641  06-MVP/pdf_parser.py
a342255555f87c6aaaae3da1d1681f97278061493a978bf18555ccc345316832  06-MVP/storage.py
f5c60864a5eeb58a7c12a6c4eb3045164bfbf955c6edfb3953f5e311d9970ea9  06-MVP/static/app.js
dccafd47c0d2f2fa5dbd8b4c91b9bc28943485a58c088cead81a868e9b0e1965  06-MVP/static/index.html
```

### 1.2 隔离证明

- 服务日志明确显示数据目录为 `/private/tmp/litgap-pdf-test-20261206/data`。
- `06-MVP/data/litgap.sqlite3` 测试前后 SHA-256 均为 `5d13a9b7d649e1fb2d6916ecde721aec5fb52c5a5e25551097bba977b3828efc`，未被修改。
- `06-MVP/data/llm_secrets.json` 测试前后 SHA-256 均为 `154c72afb3a06dcf50aaef86497542e7ea5baf71d47182a88a8d8cbba7d83ce8`，未被修改。
- 默认端口 8765 全程无监听；测试只使用 8896，测试结束后已停止服务，8896 无残留监听。
- 未执行 `git push`、未提交；未修改 `06-MVP/` 下任何实现代码；未修改验收标准。

### 1.3 测试过程说明

- PDF 样本生成脚本首版存在对象编号 off-by-one（页面对象编号指向不存在的对象），在正式测试前的解析预览中发现；修正生成脚本后重新生成全部 5 个样本，最终测试只使用修正后的样本。被测实现代码未改动。
- 首轮正式执行即全部符合预期，未出现脚本断言错误或需要更换隔离数据目录的情况。
- 损坏 PDF 触发 pypdf 的 `EOF marker not found` 库级诊断输出；服务未崩溃、无 Python Traceback，属于库在解析失败文件时的提示。

---

## 2. 测试数据

全部为本次自编合成 PDF，不含第三方全文；共 5 个文件。完整清单与 SHA-256 见 `/tmp/litgap-pdf-test-20261206/evidence/fixtures-manifest.json`。

| 文件 | 大小 | SHA-256（前 12 位） | 结构与用途 |
| --- | ---: | --- | --- |
| `meta_first.pdf` | 1612 B | `feb60436306a` | 2 页；元数据含 Title / Author / Subject(DOI) / Journal / CreationDate；第 1 页含摘要与关键词；第 2 页为诱饵标题 / DOI / 摘要 / 关键词 |
| `text_first.pdf` | 1671 B | `f8268217a7bd` | 2 页；元数据标题为不可用的 `Microsoft Word - manuscript`，无作者 / 日期 / DOI；第 1 页含标题 / 作者行 / 期刊行 / 年份 / DOI / 摘要 / 关键词；第 2 页为诱饵内容 |
| `scanned_no_text.pdf` | 931 B | `8b0115e5b695` | 2 页；无可提取文字；元数据含 Title / Author / CreationDate |
| `encrypted.pdf` | 2043 B | `46e4ec4b5aae` | RC4-128 加密，用户密码非空；元数据含敏感标题 / 作者 / DOI |
| `corrupted_structure.pdf` | 595 B | `2a6aa5e5ff6e` | 有 `%PDF-` 头，对象结构损坏，无法解析 |

关键预期：

- `meta_first.pdf`：标题、作者、年份、期刊、DOI 来自元数据；摘要、关键词来自第 1 页；第 2 页诱饵不得进入任何字段。
- `text_first.pdf`：元数据标题不可用时应从第 1 页识别标题；年份、DOI、摘要、关键词来自第 1 页；第 2 页诱饵不得进入字段。
- `scanned_no_text.pdf`：应降级入库，标题 / 作者 / 年份来自元数据；缺摘要、缺 DOI、缺关键词均有警告，`missing_abstract=true`。
- `encrypted.pdf`：应逐文件拒绝，响应不得泄露密码、标题、作者、DOI 或正文。
- `corrupted_structure.pdf`：应逐文件拒绝，服务不崩溃。

---

## 3. 测试方法

1. **前端接线静态核验**：读取 `06-MVP/static/index.html` 与 `06-MVP/static/app.js`，核对拖拽落区、文件选择器、`dragenter/dragover/dragleave/dragend/drop` 监听、`drop → uploadFiles(event.dataTransfer.files)`、`FormData` 字段名 `files`、上传地址 `/api/projects/{id}/ris`；`node --check` 检查语法。
2. **HTTP 传输契约测试**：用 multipart/form-data、字段名 `files`，向 `/api/projects/{id}/ris` 上传 5 个合成 PDF；该请求与前端 `uploadFiles()` 发出的请求结构一致，可验证“拖拽落区最终触发的上传链路”在服务端的完整行为。
3. **字段断言**：通过 `GET /api/projects/{id}/papers` 核对 title、authors、year、journal、abstract、keywords、doi、`missing_abstract`、`source_type`、`source_filename`；通过 `?filter=missing_abstract` / `?filter=with_doi` 核对标记与筛选。
4. **异常隔离**：加密、损坏 PDF 单独上传，检查逐文件错误、库计数、服务健康与响应内容泄露。
5. **真实浏览器拖拽手势**：BLOCKED。当前环境没有可自动化的桌面浏览器驱动，无法在会话内可靠模拟真实拖拽；不以静态核验或 HTTP 测试冒充该手势 PASS。

---

## 4. 结果汇总

| 用例 | 测试项 | 对应标准 | 结果 |
| --- | --- | --- | --- |
| PDF-T00 | 隔离服务健康检查与测试项目创建 | RT-04 前置 | PASS |
| PDF-T01 | 上传界面与拖拽接线（静态代码核验） | RT-04（上传入口） | PASS（仅静态） |
| PDF-T02 | 真实浏览器拖拽手势（E2E） | RT-04（UI 层） | **BLOCKED** |
| PDF-T03 | 元数据 + 首页文字同文件提取 | RT-04 / AC-02 | PASS |
| PDF-T04 | 首页文字提取（标题 / 年份 / 摘要 / 关键词 / DOI） | RT-04 / AC-02 | PASS |
| PDF-T05 | 第 2 页诱饵内容不污染首页 / 元数据字段 | RT-04 | PASS |
| PDF-T06 | 首页文字中的作者 / 期刊识别 | RT-04（字段来源边界） | **OBSERVED**（不计 PASS） |
| PDF-T07 | 扫描件无文字降级处理 | RT-08 / AC-02 | PASS |
| PDF-T08 | 缺摘要标记与筛选 | RT-04 / AC-02 | PASS |
| PDF-T09 | 加密 PDF 拒绝导入 | RT-08 / AC-02 | PASS |
| PDF-T10 | 加密 PDF 错误响应不泄露内容 | RT-08（不泄露内容） | PASS |
| PDF-T11 | 损坏 PDF 拒绝导入 | RT-08 / AC-02 | PASS |
| PDF-T12 | 异常用例后服务健康与库计数 | RT-08 / AC-02 | PASS |
| PDF-T13 | 实现代码与默认数据目录未被测试修改 | 隔离要求 | PASS |

**统计：14 项记录中 PASS 12、FAIL 0、BLOCKED 1、OBSERVED 1。** 其中 12 个 HTTP / 解析用例共 95 条断言，结果均符合预期；PDF-T06 的 3 条断言用于固定实现边界，该用例标记 OBSERVED，不计入 PASS。PDF-T02 的 BLOCKED 不计入 PASS。

---

## 5. 逐项证据

### 5.1 PDF-T03 元数据 + 首页文字同文件提取 — PASS

上传 `meta_first.pdf` → HTTP 200：

```json
{
  "filename": "meta_first.pdf",
  "format": "PDF",
  "records": 1,
  "imported": 1,
  "duplicates": 0,
  "invalid": 0,
  "warnings": [],
  "errors": [],
  "accepted": true
}
```

入库记录：

| 字段 | 实际值 | 来源 |
| --- | --- | --- |
| title | `Metadata First Study on PDF Import` | PDF 元数据 /Title |
| authors | `["Meta Alice", "Meta Bob"]` | PDF 元数据 /Author |
| year | `2019` | PDF 元数据 /CreationDate |
| journal | `Journal of Metadata Research` | PDF 元数据 /Journal |
| doi | `10.1000/meta.2019.001` | PDF 元数据 /Subject |
| abstract | `This paper examines metadata and first-page text extraction in academic PDFs. It reports a synthetic evaluation across multiple document layouts and field combinations.` | 第 1 页 /Abstract |
| keywords | `["metadata", "first page", "extraction"]` | 第 1 页 /Keywords |
| missing_abstract | `false` | — |
| source_type / source_filename | `PDF` / `meta_first.pdf` | — |

第 1 页同时包含诱饵标题 `A Decoy Title That Should Lose to Metadata` 与 `Published 2021`；实际标题、年份分别来自元数据，未被首页诱饵覆盖。第 2 页的诱饵标题 / DOI / 摘要 / 关键词均未进入记录（见 PDF-T05）。

### 5.2 PDF-T04 首页文字提取 — PASS

上传 `text_first.pdf` → HTTP 200，`accepted=true`、`records=1`、`imported=1`、`errors=[]`，warnings：

```text
PDF 元数据标题为空或不可用，已尝试从首页文本识别。
未识别到作者。
```

入库记录：

| 字段 | 实际值 | 来源 |
| --- | --- | --- |
| title | `Mapping Research Gaps in Academic Writing Support` | 第 1 页文本首行（元数据标题不可用） |
| authors | `[]` | 见 PDF-T06 边界 |
| year | `2023` | 第 1 页文本 |
| journal | `（空）` | 见 PDF-T06 边界 |
| doi | `10.1000/pdf.2023.001` | 第 1 页文本 |
| abstract | `This study maps research gaps in academic writing support through a systematic review of 42 studies. The findings identify methodological and contextual gaps that warrant further investigation.` | 第 1 页 /Abstract |
| keywords | `["research gap", "academic writing", "systematic review"]` | 第 1 页 /Keywords |
| missing_abstract | `false` | — |
| source_type | `PDF` | — |

### 5.3 PDF-T05 第 2 页诱饵隔离 — PASS

对 `meta_first.pdf` 与 `text_first.pdf` 的入库记录逐项断言：

- 标题集合不包含 `A Decoy Title That Should Lose to Metadata` 或 `PAGE TWO DECOY TITLE`。
- DOI 均不是 `10.1000/page2.decoy`。
- 摘要均不包含 `page-two abstract`。
- 关键词均不包含 `decoy`。
- `meta_first.pdf` 年份保持元数据 `2019`（不是第 1 页诱饵 `2021`）；`text_first.pdf` 年份保持第 1 页 `2023`。

结论：标题、摘要、关键词、年份仅取首页 / 元数据；DOI 虽扫描前 3 页，但第 1 页命中后不再采用第 2 页诱饵。

### 5.4 PDF-T06 首页文字中的作者 / 期刊识别 — OBSERVED（实现边界）

`text_first.pdf` 第 1 页明确包含：

```text
Alice Zhang, Bob Li
Journal of Academic Writing
```

实际入库：

```json
{"authors": [], "journal": ""}
```

同时给出 `未识别到作者。` 警告。

静态阅读 `06-MVP/pdf_parser.py` 可见：

- 作者只从 PDF 元数据 `author` / `authors` 读取（第 452–453 行），不从首页文字读取。
- 期刊只从 PDF 元数据 `journal` / `publication*` / `container-title` / `prism:publicationname` 读取（第 268–283 行），不从首页文字读取。

**边界结论**：本轮确认“首页文字可提取标题 / 年份 / 摘要 / 关键词 / DOI”，但**作者与期刊仅支持元数据来源**；首页文字中的作者行、期刊行不会被采用，缺失时以警告提示。该行为不崩溃、不虚构，但与“从首页文字提取全部题录字段”的严格解读存在差距，需产品确认是否接受；本轮不将其计为 PASS，也不计为 FAIL。

### 5.5 PDF-T07 扫描件无文字降级处理 — PASS

上传 `scanned_no_text.pdf` → HTTP 200，`accepted=true`、`records=1`、`imported=1`、`errors=[]`，warnings：

```text
PDF 首页未提取到可复制文字（可能是扫描件）；仅能依据元数据或文件名降级入库，请人工核对。
未识别到 DOI。
未识别到摘要；已标记为缺摘要。
未识别到关键词。
```

入库记录：title `Scanned Document Without Extractable Text`（元数据）、authors `["Scanning Lab"]`（元数据）、year `2019`（元数据）、abstract 空、doi 空、keywords 空、`missing_abstract=true`、`source_type=PDF`、`source_filename=scanned_no_text.pdf`。

### 5.6 PDF-T08 缺摘要标记与筛选 — PASS

- `GET /papers?filter=missing_abstract`：`filtered_total=1`，唯一返回 `Scanned Document Without Extractable Text`。
- `GET /papers?filter=with_doi`：`filtered_total=2`，对应 `meta_first.pdf` 与 `text_first.pdf` 两条有 DOI 记录。
- 全库统计：`total=3`、`missing_abstract=1`、`with_doi=2`。

### 5.7 PDF-T09 / PDF-T10 加密 PDF — PASS

上传 `encrypted.pdf`（RC4-128，用户密码 `secret-pass`）→ HTTP 200，逐文件报告：

- `accepted` 缺失、`records=0`、`imported=0`。
- 错误：`PDF 已加密，无法读取内容；请先解除加密后重试。`
- 库计数保持 3，未新增记录。

响应体不包含以下任何字符串：

```text
secret-pass
owner-pass
Encrypted Test Document
CONFIDENTIAL
10.1000/encrypted.2022.001
```

### 5.8 PDF-T11 损坏 PDF — PASS

上传 `corrupted_structure.pdf` → HTTP 200，逐文件报告：

- `accepted` 缺失、`records=0`、`imported=0`。
- 错误：`PDF 文件损坏或结构无法解析，未导入。`
- 库计数保持 3；服务健康检查仍为 `ok=true`、`database=ok`。
- 服务日志出现 pypdf 的 `EOF marker not found` 诊断，但无 Python Traceback、无进程退出。

### 5.9 PDF-T12 异常后服务健康与库计数 — PASS

全部异常用例结束后：

- `GET /api/health` → HTTP 200，`{"ok": true, "service": "litgap-mvp", "version": "0.2", "database": "ok"}`。
- 文献库最终 3 条，恰好是 `meta_first.pdf`、`text_first.pdf`、`scanned_no_text.pdf`；加密与损坏文件未入库，未影响正常记录。

### 5.10 PDF-T01 前端接线静态核验 — PASS（仅静态）

- `06-MVP/static/index.html:185`：存在 `id="risDropzone"` 拖拽落区。
- `06-MVP/static/index.html:193`：文件选择器 `accept=".ris,.pdf"` 且带 `multiple`。
- `06-MVP/static/app.js:798`：`uploadFiles(fileList)` 接收文件列表；`:827-828` 使用 `FormData`、字段名 `files`；`:833` POST 到 `/api/projects/{id}/ris`。
- `06-MVP/static/app.js:1022-1039`：`dragenter/dragover/dragleave/dragend` 与 `drop` 监听完整；`drop` 调用 `uploadFiles(event.dataTransfer.files)`。
- `06-MVP/static/app.js:736-790`：`renderImportSummary()` 逐文件展示 `warnings` / `errors` 与汇总。
- `node --check 06-MVP/static/app.js` 通过。

> 该用例只证明前端接线的代码路径存在且语法正确，**不等于真实浏览器拖拽手势通过**。

### 5.11 PDF-T02 真实浏览器拖拽手势 — BLOCKED

- 阻塞原因：当前环境只有 Safari，没有 Chromium / Firefox / Edge / Playwright 等可自动化桌面浏览器驱动；无法在会话内可靠执行真实拖拽手势并观察 UI。
- 影响：RT-04 的 UI 层“真实拖拽”未被验证；不能宣称 AC-02 全量通过。
- 未伪造 PASS；前端接线见 PDF-T01，服务端接收链路见 PDF-T03 / T04 / T07。

### 5.12 PDF-T13 隔离与代码未改 — PASS

测试前后实现代码 5 个文件 SHA-256 完全一致（见 1.1）；`06-MVP/data/litgap.sqlite3` 与 `llm_secrets.json` 哈希完全一致（见 1.2）；隔离库仅位于 `/tmp/litgap-pdf-test-20261206/data`；8765 / 8896 测试后均无监听。

---

## 6. 缺陷、阻塞与观察

### 6.1 阻塞

| 编号 | 用例 | 描述 | 影响 |
| --- | --- | --- | --- |
| BLOCK-01 | PDF-T02 | 环境只有 Safari，无 Chromium / Firefox / Edge / Playwright 等可自动化桌面浏览器驱动，真实拖拽手势无法执行 | RT-04 UI 层未验证；AC-02 不能据此判定全量通过 |

### 6.2 功能缺陷

本轮 HTTP / 解析用例 0 FAIL，未发现导致数据错误、崩溃、内容泄露或整体导入失败的功能缺陷。

### 6.3 实现观察

1. **作者 / 期刊仅元数据来源**（PDF-T06）：首页文字中的作者、期刊行不被解析；缺失时以警告提示。对无作者元数据的 PDF，作者会为空。是否扩展为“首页文字作者 / 期刊识别”需产品确认；本轮记 OBSERVED，不计 FAIL。
2. **摘要 / 关键词仅首页文字来源**：静态阅读可见摘要与关键词只从首页文字提取，PDF 元数据 `/Keywords` 不参与关键词提取；本轮未将元数据关键词作为 PASS 依据。
3. **扫描件 `accepted=true`**：扫描件无文字但可按元数据降级入库，逐文件报告 `accepted=true`，同时 warnings 明确列出缺摘要 / 缺 DOI / 缺关键词；属于预期的降级行为。
4. **pypdf 诊断日志**：损坏 PDF 触发 `EOF marker not found` 的 stderr 输出；服务本身无异常堆栈。若后续做日志整洁性优化，可考虑收敛库级日志，本轮不构成失败。
5. **未覆盖项**：批量 PDF、真实浏览器拖拽、空文件 / 伪装 PDF / 超大 PDF、OCR、页码 / 段落证据、性能均不在本轮范围；其中空文件 / 伪装 PDF 与批量已在 `tests/report.md` v0.2 的 PDF 专项中覆盖，超大 PDF 在 v0.2 中也未覆盖，本轮均不重复判定。

---

## 7. 验收映射与结论

| 验收标准 | 本轮证据 | 判定 |
| --- | --- | --- |
| RT-04 单 PDF 上传 / 解析 | PDF-T01（前端接线静态）、PDF-T03（元数据 + 首页文字）、PDF-T04（首页文字）、PDF-T05（诱饵隔离）、PDF-T08（缺摘要） | 服务端 / 解析 PASS；真实拖拽手势 BLOCKED，不能算完整 E2E PASS |
| RT-08 损坏 / 加密 / 扫描件 | PDF-T07（扫描件降级）、PDF-T09/T10（加密拒绝与不泄露）、PDF-T11（损坏拒绝）、PDF-T12（服务健康） | 已测异常类型 PASS；超大 PDF 未测，不计入本轮 PASS |
| PRD 3.1 元数据 + 首页文字字段 | PDF-T03 / T04 / T05 | 标题、作者、年份、期刊、DOI 的元数据路径 PASS；标题、年份、摘要、关键词、DOI 的首页文字路径 PASS；首页文字作者 / 期刊为 OBSERVED 边界 |
| AC-02 真实 PDF 导入 / 解析 / 错误提示 | 上述证据 | **不能判定全量通过**：真实浏览器拖拽 BLOCKED，批量 / 超大 / 空文件 / 伪装 PDF 未在本轮覆盖 |
| AC-15 / E2E-01 六步端到端 | 未执行 | N/A（不在本轮范围） |

**本轮结论：PDF 导入的 HTTP / 解析路径可执行用例 11/11 PASS，0 FAIL；前端接线静态核验通过；真实浏览器拖拽手势 1 项 BLOCKED；首页文字作者 / 期刊 1 项 OBSERVED（实现边界）。由于 UI E2E 未执行且批量 / 超大 PDF 未覆盖，本轮不宣称 AC-02 全量通过，也不宣称整个 MVP 通过；正式验收仍由 Accept 与用户终裁。**

---

## 8. 证据留存

| 证据 | 路径 |
| --- | --- |
| 本报告 | `tests/report-pdf.md` |
| 结构化测试结果（12 用例 / 95 断言 / 原始响应） | `/tmp/litgap-pdf-test-20261206/evidence/test-results.json` |
| 测试数据清单与 SHA-256 | `/tmp/litgap-pdf-test-20261206/evidence/fixtures-manifest.json` |
| 前端接线静态核验输出 | `/tmp/litgap-pdf-test-20261206/evidence/static-frontend-check.txt` |
| 服务日志 | `/tmp/litgap-pdf-test-20261206/server.log` |
| 测试数据 | `/tmp/litgap-pdf-test-20261206/fixtures/` |
| 生成脚本 / 执行脚本 | `/tmp/litgap-pdf-test-20261206/generate_fixtures.py`、`/tmp/litgap-pdf-test-20261206/run_tests.py` |
| 执行输出 | `/tmp/litgap-pdf-test-20261206/runner-output.txt` |

复跑命令（项目根目录）：

```bash
python3 06-MVP/app.py --port 8896 --data-dir /tmp/litgap-pdf-test-20261206/data
python3 /tmp/litgap-pdf-test-20261206/generate_fixtures.py
python3 /tmp/litgap-pdf-test-20261206/run_tests.py
```

> `/tmp` 内容可能被系统清理；本报告已内嵌关键证据。测试脚本与临时数据不属于项目实现代码，未写入项目目录。

---

## 9. 后续建议

1. 在具备 Chromium / Playwright 或可手动受控桌面的环境补测 PDF-T02 真实拖拽手势，并保留截图 / 录屏；未补测前，AC-02 的 UI 层保持未验证。
2. 由产品确认 PDF-T06 边界：是否要求从首页文字解析作者 / 期刊。若要求，需 Dev 扩展解析规则并重新测试；若不要求，建议在 PRD / README 中明确“作者 / 期刊仅元数据来源”。
3. 如需把 RT-08 判定为完整 PASS，补测 >10 MB 超大 PDF、空文件与伪装 PDF 的请求级限制；本轮不重复 `tests/report.md` v0.2 已覆盖的异常类型。
4. 本报告为 PDF 导入专项独立 Test 结果，不等同于 Accept 验收结论；正式验收仍需 Accept 对照 PRD 逐条判定并由用户终裁。
