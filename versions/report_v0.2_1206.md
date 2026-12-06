# PDF 导入专项测试报告

- 报告版本：v0.2（2026-12-06）
- 报告路径：`tests/report.md`（本地留存副本：`versions/report_v0.2_1206.md`）
- 测试角色：独立 Test（本轮未参与开发，未修改实现代码与验收标准）
- 被测代码基线：git HEAD `2bc28649ad73c49db8d6ba05dd06c4b0001aa779`；工作区实现代码无改动
- 测试范围：PDF 拖拽上传入口、单篇 PDF 解析、批量 PDF 解析、损坏 / 加密 / 空文件 / 伪装 PDF / 扫描件异常处理
- 不在本轮范围：RIS 导入、四维抽取、覆盖矩阵、候选缺口、报告导出、WOS、50 篇 PDF 性能、超大 PDF、真实浏览器 UI 自动化
- 总体结论：**可执行用例 14 项全部 PASS，0 项 FAIL；真实浏览器拖拽手势 1 项 BLOCKED（环境限制，未伪造 PASS）**。本轮是 PDF 导入专项测试，**不能据此判定 AC-02 全量通过，也不能作为 AC-15 / 整个 MVP 的验收结论**。

> 判定规则依据 `05-测试与三权分立验证清单.md`：RT-04（单 PDF）、RT-05（批量 PDF / 部分失败）、RT-08（损坏 / 加密 / 扫描件 / 超大 PDF）。BLOCKED 不计入 PASS。

---

## 1. 测试环境与隔离

| 项目 | 值 |
| --- | --- |
| 日期 | 2026-12-06 10:36:59（最终一轮） |
| 系统 | macOS（Darwin 27.2.0），zsh |
| Python | 3.9.6 |
| PDF 依赖 | pypdf 6.21.4 |
| 被测服务 | `python3 06-MVP/app.py --port 8899 --data-dir /tmp/litgap-test-20261206/data2` |
| 服务地址 | `http://127.0.0.1:8899`（只绑定回环地址） |
| 隔离数据目录 | `/tmp/litgap-test-20261206/data2` |
| 测试项目 ID | `99d95aa96b1b431b9f1b49f8aafeeec3` |
| 前端核验 | `GET /`、`GET /static/app.js`；`node --check 06-MVP/static/app.js` |
| 真实浏览器 | 环境仅有 Safari，无 Chromium / Playwright 等可自动化驱动；真实拖拽手势 BLOCKED |

### 1.1 被测代码 SHA-256（测试前后一致）

```text
d82cb25a8008d1a25ea83220abe19c3a1b82505411d7d8bef6e78424c4823357  06-MVP/app.py
307b592f931439f4cbc1bcaf4f00da1cdbefa306b13ab55c3d56321c4b4bc641  06-MVP/pdf_parser.py
f5c60864a5eeb58a7c12a6c4eb3045164bfbf955c6edfb3953f5e311d9970ea9  06-MVP/static/app.js
dccafd47c0d2f2fa5dbd8b4c91b9bc28943485a58c088cead81a868e9b0e1965  06-MVP/static/index.html
```

### 1.2 隔离证明

- 服务日志明确显示数据目录为 `/private/tmp/litgap-test-20261206/data2`。
- `06-MVP/data/litgap.sqlite3` 测试前后 SHA-256 均为 `5d13a9b7d649e1fb2d6916ecde721aec5fb52c5a5e25551097bba977b3828efc`，未被修改。
- `06-MVP/data/llm_secrets.json` 测试前后 SHA-256 均为 `154c72afb3a06dcf50aaef86497542e7ea5baf71d47182a88a8d8cbba7d83ce8`，未被修改。
- 默认端口 8765 全程无监听；测试只使用 8899，测试结束后已停止服务，8899 无残留监听。
- 未执行 `git push`、未提交；未修改 `06-MVP/` 下任何实现代码。

### 1.3 测试过程说明

- 首轮执行时，测试脚本自身在抓取 T09b 证据时引用了错误用例对象（测试脚本缺陷，非产品缺陷）。为保持证据干净，修正脚本后在全新的 `/tmp/litgap-test-20261206/data2` 上完整重跑；本报告只采用重跑后的证据，实现代码未改动。
- 服务 stderr 对损坏 PDF 出现 pypdf 的 `EOF marker not found` 库级提示；服务未崩溃、无 Python Traceback，属于库在解析失败文件时的诊断输出。

---

## 2. 测试数据

全部为本次自编合成 PDF，不含第三方全文。生成脚本：`/tmp/litgap-test-20261206/generate_fixtures.py`。

| 文件 | 大小 | 用途 | SHA-256（前 12 位） |
| --- | ---: | --- | --- |
| `normal.pdf` | 1237 B | 正常单篇：元数据 + 首页文字 + 摘要/关键词/DOI | `0de8610fd233` |
| `batch_01.pdf` … `batch_08.pdf` | 各 1134 B | 批量用 8 篇互不重复的正常 PDF | 见 `/tmp/litgap-test-20261206/fixtures/` |
| `corrupted_structure.pdf` | 595 B | 有 `%PDF-` 头但对象结构损坏 | `2a6aa5e5ff6e` |
| `encrypted.pdf` | 1630 B | RC4-128 加密，用户密码非空 | `39802f5c7ca7` |
| `fake_text.pdf` | 52 B | 纯文本伪装 `.pdf`，无 PDF 文件头 | `55222ce8ef1f` |
| `empty.pdf` | 0 B | 空文件 | `e3b0c44298fc` |
| `scanned_no_text.pdf` | 710 B | 无文字页面，仅元数据标题 | `21858221fec4` |
| `mixed_valid.pdf` | 1172 B | 混合批次中的正常文件 | `0de01a2b114f` |
| `retry_valid.pdf` | 1183 B | 异常后重试的正常文件 | `4bb7cdecf8e6` |

`normal.pdf` 预期字段：标题 `Mapping Research Gaps in Academic Writing Support`；作者 `Alice Zhang; Bob Li`；年份 `2023`；DOI `10.1000/test.2023.001`；摘要包含 `academic writing support`；关键词 `literature gap; academic writing; research synthesis`。

---

## 3. 测试方法

1. **前端接线静态核验**：读取首页与 `app.js`，核对拖拽落区、文件选择器、`dragenter/dragover/dragleave/dragend/drop` 监听、`drop → uploadFiles(event.dataTransfer.files)`、`FormData` 字段名 `files`、上传地址 `/api/projects/{id}/ris`；`node --check` 检查语法。
2. **HTTP 传输契约测试**：用 multipart/form-data、字段名 `files`，向 `/api/projects/{id}/ris` 上传单篇 / 多篇 PDF。该请求与前端 `uploadFiles()` 发出的请求结构一致，可验证“拖拽落区最终触发的上传链路”在服务端的完整行为。
3. **异常隔离测试**：损坏、加密、空、伪装、扫描件分别与正常文件单独或同批上传，检查逐文件错误、计数、服务健康与数据泄露。
4. **真实浏览器拖拽手势**：BLOCKED。当前环境没有可自动化的桌面浏览器驱动，无法在会话内可靠模拟真实拖拽；不以静态核验或 HTTP 测试冒充该手势 PASS。

---

## 4. 结果汇总

| 用例 | 测试项 | 对应标准 | 结果 |
| --- | --- | --- | --- |
| PDF-T00 | 隔离服务启动与健康检查 | RT-01 / AC-02 前置 | PASS |
| PDF-T00b | 创建隔离测试项目 | RT-01 前置 | PASS |
| PDF-T01 | 上传界面与拖拽接线（静态代码核验） | RT-04（上传入口） | PASS（仅静态） |
| PDF-T02 | 真实浏览器拖拽手势（E2E） | RT-04 / RT-05（UI 层） | **BLOCKED** |
| PDF-T03 | 单篇正常 PDF 上传与解析 | RT-04 / AC-02 | PASS |
| PDF-T05 | 批量 10 篇 PDF（含 1 篇损坏） | RT-05 / AC-02 | PASS |
| PDF-T06 | 混合批次：正常 + 损坏 + 加密 | RT-05 / RT-08 / AC-02 | PASS |
| PDF-T07 | 异常后重试新文件 | RT-05（失败项可重试） | PASS |
| PDF-T08 | 结构损坏 PDF | RT-08 / AC-02 | PASS |
| PDF-T09 | 加密 PDF（非空用户密码） | RT-08 / AC-02 | PASS |
| PDF-T09b | 加密 PDF 错误响应不泄露内容 | RT-08（不泄露内容） | PASS |
| PDF-T10 | 伪装为 `.pdf` 的纯文本 | RT-08 / AC-02 | PASS |
| PDF-T11 | 空 PDF 文件 | RT-08 / AC-02 | PASS |
| PDF-T12 | 无文字扫描件降级处理 | RT-08（扫描件降级提示） | PASS |
| PDF-T13 | 异常用例后服务健康与数据隔离 | RT-01 / RT-05 / RT-08 | PASS |

**统计：15 项中 PASS 14、FAIL 0、BLOCKED 1。** BLOCKED 项未计入通过。

---

## 5. 逐项证据

### PDF-T00 隔离服务启动与健康检查 — PASS

- 启动命令：`python3 06-MVP/app.py --port 8899 --data-dir /tmp/litgap-test-20261206/data2`
- `GET /api/health` → HTTP 200：

```json
{"ok": true, "service": "litgap-mvp", "version": "0.2", "database": "ok"}
```

- 服务日志前 4 行：`已启动`、`http://127.0.0.1:8899`、`数据目录：/private/tmp/litgap-test-20261206/data2`。
- 隔离数据库 `/tmp/litgap-test-20261206/data2/litgap.sqlite3` 已创建。
- 8765 未监听；`06-MVP/data` 哈希前后一致（见 1.2）。

### PDF-T00b 创建隔离测试项目 — PASS

- `POST /api/projects` → HTTP 201，返回项目 ID `99d95aa96b1b431b9f1b49f8aafeeec3`。

### PDF-T01 上传界面与拖拽接线（静态代码核验） — PASS（仅静态）

核验结果全部为真：

- `GET /` → 200，页面 34,161 B；`GET /static/app.js` → 200，35,920 B。
- 页面存在 `id="risDropzone"` 拖拽落区。
- 文件选择器为 `accept=".ris,.pdf"` 且带 `multiple`。
- 页面文案含「拖入 PDF / RIS 文件」。
- `app.js` 注册 `dragenter` / `dragover` / `dragleave` / `dragend` / `drop`。
- `drop` 事件调用 `uploadFiles(event.dataTransfer.files)`。
- 上传使用 `FormData`，字段名 `files`，地址 `/api/projects/{id}/ris`。
- `node --check 06-MVP/static/app.js` 通过。

> 该用例只证明前端接线的代码路径存在且语法正确，**不等于真实浏览器拖拽手势通过**。

### PDF-T02 真实浏览器拖拽手势（E2E） — BLOCKED

- 阻塞原因：当前环境只有 Safari，没有 Chromium / Playwright 等可自动化桌面浏览器驱动；无法在会话内可靠执行真实拖拽手势并观察 UI。
- 影响：RT-04 / RT-05 的 UI 层“真实拖拽”未被验证；不能宣称 AC-02 全量通过。
- 未伪造 PASS；前端接线见 PDF-T01，服务端接收链路见 PDF-T03 / T05 / T06。

### PDF-T03 单篇正常 PDF 上传与解析 — PASS

- 上传 `normal.pdf` → HTTP 200。
- `totals`：`{"files": 1, "accepted_files": 1, "records": 1, "imported": 1, "duplicates": 0, "invalid": 0}`。
- 逐文件报告：`accepted=true`、`format=PDF`、`errors=[]`、`warnings=[]`。
- 入库后 `GET /api/projects/{id}/papers` 返回：

| 字段 | 实际值 |
| --- | --- |
| title | `Mapping Research Gaps in Academic Writing Support` |
| authors | `["Alice Zhang", "Bob Li"]` |
| year | `2023` |
| doi | `10.1000/test.2023.001` |
| abstract | 非空，含 `academic writing support` |
| keywords | `["literature gap", "academic writing", "research synthesis"]` |
| source_type | `PDF` |
| source_filename | `normal.pdf` |
| missing_abstract | `false` |

### PDF-T05 批量 10 篇 PDF（含 1 篇损坏） — PASS

上传 10 个文件：`normal.pdf`（重复）、`batch_01.pdf` … `batch_08.pdf`（8 篇新）、`corrupted_structure.pdf`。

- HTTP 200，未整体失败；10 个文件均有逐文件报告。
- `totals`：`{"files": 10, "accepted_files": 9, "records": 9, "imported": 8, "duplicates": 1, "invalid": 0}`。
- 8 篇新文献入库，1 篇重复被识别，损坏文件单独报错：
  `PDF 文件损坏或结构无法解析，未导入。`
- 损坏文件未阻塞其余文件；文献库计数 9（此前单篇 1 + 本批新增 8）。
- 服务健康检查仍为 `ok=true`。

### PDF-T06 混合批次：正常 + 损坏 + 加密 — PASS

上传 `mixed_valid.pdf` + `corrupted_structure.pdf` + `encrypted.pdf`。

- HTTP 200。
- `totals`：`{"files": 3, "accepted_files": 1, "records": 1, "imported": 1, "duplicates": 0, "invalid": 0}`。
- `mixed_valid.pdf` 正常入库。
- `corrupted_structure.pdf`：`PDF 文件损坏或结构无法解析，未导入。`
- `encrypted.pdf`：`PDF 已加密，无法读取内容；请先解除加密后重试。`
- 文献库增至 10；同一请求内两类异常互不阻塞，服务不崩溃。

### PDF-T07 异常后重试新文件 — PASS

- 在 T06 混批出现损坏与加密失败之后，上传 `retry_valid.pdf` → HTTP 200。
- `totals`：`{"files": 1, "accepted_files": 1, "records": 1, "imported": 1, "duplicates": 0, "invalid": 0}`。
- 文献库增至 11，说明异常请求后服务与导入端点仍可正常使用。

### PDF-T08 结构损坏 PDF — PASS

- 上传 `corrupted_structure.pdf` → HTTP 200。
- 逐文件报告 `accepted` 非 true，`errors`：`["PDF 文件损坏或结构无法解析，未导入。"]`。
- `totals` 全部为 0；文献库保持 11；健康检查仍 `ok=true`。
- 服务无 Python Traceback；pypdf 输出 `EOF marker not found` 诊断，未影响服务。

### PDF-T09 加密 PDF（非空用户密码） — PASS

- 上传 `encrypted.pdf`（RC4-128，用户密码 `secret-pass`）→ HTTP 200。
- 逐文件报告 `accepted` 非 true，`errors`：`["PDF 已加密，无法读取内容；请先解除加密后重试。"]`。
- `totals` 全部为 0；文献库保持 11；健康检查仍 `ok=true`。

### PDF-T09b 加密 PDF 错误响应不泄露内容 — PASS

- 响应体不包含 `secret-pass`、`owner-pass`，也不包含加密 PDF 的元数据标题 `Encrypted Test Document`。
- 响应仅返回文件名与「已加密」错误提示。

### PDF-T10 伪装为 `.pdf` 的纯文本 — PASS

- 上传 `fake_text.pdf` → HTTP 200。
- 错误信息：`文件不是有效的 PDF（缺少 %PDF- 文件头），未导入。`
- 未入库，文献库保持 11，服务健康。

### PDF-T11 空 PDF 文件 — PASS

- 上传 `empty.pdf` → HTTP 200。
- 错误信息：`文件为空，未找到可解析的 PDF 内容。`
- 未入库，文献库保持 11，服务健康。

### PDF-T12 无文字扫描件降级处理 — PASS

- 上传 `scanned_no_text.pdf` → HTTP 200，`accepted=true`，`imported=1`。
- warnings 包含：

```text
PDF 首页未提取到可复制文字（可能是扫描件）；仅能依据元数据或文件名降级入库，请人工核对。
未识别到 DOI。
未识别到摘要；已标记为缺摘要。
未识别到关键词。
```

- 入库记录：标题 `Scanned Document Without Extractable Text`，`source_type=PDF`，`missing_abstract=true`，摘要为空。
- 文献库增至 12。

### PDF-T13 异常用例后服务健康与数据隔离 — PASS

- 全部异常用例结束后 `GET /api/health` → 200，`ok=true`，`database=ok`。
- 文献库最终 12 篇，与预期累计一致。
- 隔离数据库仅位于 `/tmp/litgap-test-20261206/data2`；`06-MVP/data` 未变化。

---

## 6. 问题与观察

### 6.1 阻塞

| 编号 | 用例 | 描述 | 影响 |
| --- | --- | --- | --- |
| BLOCK-01 | PDF-T02 | 环境无可自动化桌面浏览器驱动，真实拖拽手势无法执行 | RT-04 / RT-05 的 UI 真实手势未验证；AC-02 不能据此判定全量通过 |

### 6.2 未发现的功能缺陷

本轮执行的 14 个可执行用例全部 PASS，未发现导致数据错误、崩溃、内容泄露或整体导入失败的功能缺陷。

### 6.3 实现观察（不作为本轮 FAIL）

1. **逐文件错误设计**：导入接口在存在损坏 / 加密文件时仍返回 HTTP 200，具体失败放在逐文件 `errors` 中；前端 `renderImportSummary()` 会逐个文件展示错误，符合“部分失败不整体崩溃”的产品意图。
2. **无逐文件进度**：前端只有「正在上传并解析 N 个文件…」的忙状态与完成后的导入汇总，没有逐文件进度条；本轮按 RT-05 的预期结果（成功入库、失败可重试、不崩溃）判定 PASS，但“观察进度”这一操作描述只得到有限满足。
3. **pypdf 诊断日志**：损坏 PDF 触发 pypdf `EOF marker not found` 的 stderr 输出；服务本身无异常堆栈。若后续做日志整洁性优化，可考虑收敛库级日志，但本轮不构成失败。
4. **PDF 能力边界**：本轮只验证 PDF 前 3 页文字与元数据的确定性解析；未验证页码 / 段落级证据、全文存储、OCR、超大 PDF（>10 MB）与 50 篇性能，这些不在本轮重点范围。

---

## 7. 验收映射与结论

| 验收标准 | 本轮证据 | 判定 |
| --- | --- | --- |
| RT-04 单 PDF 上传 / 解析 | PDF-T01（前端接线静态）、PDF-T03（HTTP 单篇全字段） | 服务端 PASS；真实拖拽手势 BLOCKED，不能算完整 E2E PASS |
| RT-05 批量 PDF / 部分失败 | PDF-T05（10 文件含损坏）、PDF-T06（正常+损坏+加密）、PDF-T07（重试） | API 层 PASS；UI 真实拖拽 BLOCKED |
| RT-08 损坏 / 加密 / 扫描件 / 超大 PDF | PDF-T08 损坏、PDF-T09/T09b 加密、PDF-T10 伪装、PDF-T11 空文件、PDF-T12 扫描件 | 已测异常类型 PASS；超大 PDF 未测，不计入本轮 PASS |
| AC-02 真实 PDF 批量导入 / 解析 / 错误提示 | 上述证据 | **不能判定全量通过**：真实浏览器拖拽手势 BLOCKED，超大 PDF 未覆盖 |
| AC-15 / E2E-01 六步端到端 | 未执行 | N/A（不在本轮范围） |

**本轮结论：PDF 导入的 HTTP/解析/异常处理路径可执行用例 14/14 PASS，0 FAIL；真实浏览器拖拽手势 1 项 BLOCKED。由于 BLOCKED 项未通过且超大 PDF 未覆盖，本轮不宣称 AC-02 全量通过，也不宣称整个 MVP 通过。**

---

## 8. 证据留存

| 证据 | 路径 |
| --- | --- |
| 本报告 | `tests/report.md`（本地留存副本 `versions/report_v0.2_1206.md`） |
| 结构化测试结果 | `/tmp/litgap-test-20261206/evidence/test-results.json` |
| 最终文献库快照 | `/tmp/litgap-test-20261206/evidence/papers-final.json` |
| 服务日志（最终一轮） | `/tmp/litgap-test-20261206/server2.log` |
| 测试数据 | `/tmp/litgap-test-20261206/fixtures/` |
| 测试脚本 | `/tmp/litgap-test-20261206/generate_fixtures.py`、`/tmp/litgap-test-20261206/run_tests.py` |
| 首轮服务日志（未采用证据） | `/tmp/litgap-test-20261206/server.log` |

复跑命令（项目根目录）：

```bash
python3 06-MVP/app.py --port 8899 --data-dir /tmp/litgap-test-20261206/data2
python3 /tmp/litgap-test-20261206/generate_fixtures.py
python3 /tmp/litgap-test-20261206/run_tests.py
```

> `/tmp` 内容可能被系统清理；本报告已内嵌关键证据。测试脚本与临时数据不属于项目实现代码，未写入项目目录。

---

## 9. 后续建议

1. 在具备 Chromium / Playwright 或可手动受控桌面的环境补测 PDF-T02 真实拖拽手势，并补一张 UI 截图 / 录屏；未补测前，AC-02 的 UI 层保持未验证。
2. 若要把 RT-08 判定为完整 PASS，补测 >10 MB 超大 PDF 的请求级限制（预期 413 与前端提示）。
3. 真实浏览器补测时可同时观察逐文件进度与错误展示；当前报告只对前端展示逻辑做了静态核验。
4. 本报告为 PDF 导入专项独立 Test 结果，不等同于 Accept 验收结论；正式验收仍需 Accept 对照 PRD 逐条判定并由用户终裁。
