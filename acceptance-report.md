# 独立验收报告：RIS / PDF 文献导入模块

| 项目 | 内容 |
| --- | --- |
| 报告编号 | ACC-20261206-03 |
| 报告路径 | `acceptance-report.md` |
| 报告版本 | v0.2（上一版 v0.1 快照：`versions/acceptance-report_v0.1_1206.md`） |
| 验收角色 | 独立 Accept（3 个只读核验代理，分别负责 RIS、PDF、导入支撑与证据链）；主会话仅汇总与留痕，未修改业务代码、测试报告或验收标准 |
| 验收日期 | 2026-12-06 11:38 CST |
| 本次验收范围 | `PRD.md` v0.5 §1.1「文献导入模块」：RIS 批量导入、PDF 上传/批量解析/异常处理、导入支撑（项目/主题、文献库、去重、本地持久化） |
| 需求基线 | `PRD.md` v0.5（SHA-256 `06731a0d…8ff6`）；`05-测试与三权分立验证清单.md` v0.3 的 RIS-01/RIS-02、RT-01/04/05/07/08/22（05 仍为旧口径，见 §8） |
| 被测代码 | git HEAD `2bc28649ad73c49db8d6ba05dd06c4b0001aa779`；`06-MVP/app.py` v0.4、`pdf_parser.py` v0.2、`ris_parser.py` v0.1、`storage.py` v0.2、`static/app.js` v0.3、`static/index.html` v0.5 |
| 测试证据 | `tests/report.md` v0.2（PDF 专项，14 PASS/0 FAIL/1 BLOCKED）；`tests/report-ris.md` v0.1（RIS 专项，31 项检查/169 断言 PASS）；`tests/report-pdf.md` v0.1（PDF 字段与异常专项，11 PASS/0 FAIL/1 OBSERVED + 静态 PASS/1 BLOCKED） |
| 验收方式 | 只读核对 PRD、源码、三份 Test 报告、结构化 JSON 证据、版本记录与三权分立台账；主会话仅执行只读哈希/状态检查；未启动服务、未新增测试、未调用真实 LLM、未修改 `06-MVP/` 与 `tests/` |
| 总体结论 | **有条件通过（Conditional PASS）**；不签发 AC-02/AC-03 无条件 PASS，不宣称整个文献导入模块或 MVP 正式验收通过。若严格按 05 v0.3 §4.2 的核心 P0 放行规则，证据链仍未闭合，正式放行应判**不通过**。最终验收权归用户 |

> 本报告只新增/改写 `acceptance-report.md`，并按 CLAUDE.md 第 1/2 条在 `dialog.md` 追加决策记录、在 `CHANGELOG.md` 登记版本；未修改业务代码、测试报告、验收标准或 05 清单。所有核验结论、差异点与证据路径均写在下文。

## 0. 结论摘要

1. **RIS 导入：有条件通过（服务端/API 层）。** `tests/report-ris.md` v0.1 报告 31 项检查、169 条断言全部 PASS；结构化证据 `/tmp/litgap-ris-test-20261206/evidence/test-results.json` 的 `summary` 为 `total=31, pass=31, fail=0`。字段映射、UTF-8/BOM/GBK/GB18030、DOI/标题+年份去重、缺摘要标记、异常文件逐文件报告均与 PRD §3.2/AC-03 相符；未发现 API/数据层功能 FAIL。真实浏览器 RIS 上传/多选/拖拽为 **BLOCKED**，不计 PASS，因此不能签发 AC-03 无条件 PASS。
2. **PDF 导入：有条件通过（服务端/解析/异常层）。** 两份 PDF 专项报告合计 25 项已执行用例（含健康检查/项目创建/静态接线）PASS、0 FAIL（`tests/report.md` 14 PASS + `tests/report-pdf.md` 11 PASS；两者重叠的 T01 静态接线/T02 BLOCKED 不重复计数）。单篇、批量 10 篇含损坏、正常+损坏+加密混批、异常后重试、损坏/加密/空/伪装/扫描件、缺摘要、重复识别均有可复核证据。真实浏览器拖拽 **BLOCKED**；超大 PDF 未实测；中文 PDF 本轮未复测；首页文字中的作者/期刊不被解析（OBSERVED）。因此 AC-02 不能判定为全量 PASS。
3. **导入支撑：部分通过。** 项目新建、文献库列表/筛选、同格式去重、缺摘要筛选有 Test 证据；项目打开/编辑、搜索、预览、删除、跨格式去重、重启恢复仅有源码或开发自测/上一轮 Accept 旁证，不能算独立 Test 通过。PRD §1.1 将这些列为导入支撑，故完整交付仍有证据缺口。
4. **三权分立/证据链：未闭合。** RIS/PDF 专项 Test 由主会话以 Test 角色执行（用户明确要求“不启动子代理、直接在当前会话跑完测试”）；PDF v0.2 轮次由外部独立会话执行但曾越权修改 CHANGELOG/dialog（主会话已回退并重新登记）；05 §5 与 `过程证据/` 仍空白；用户终裁尚未发生。功能证据可用，但不能据此宣称三权分立流程合规。
5. **总体：有条件通过。** 核心 RIS/PDF 导入功能的服务端能力已达到本次交付的实质要求；条件集中在真实 UI、超大/中文 PDF、导入支撑补测、产品边界确认、05/文档更新与用户终裁。条件未满足前，不应把本报告当作“整个文献导入模块正式验收通过”。

## 1. 范围、判定口径与不在范围

### 1.1 本次范围（In Scope）

依据 `PRD.md` v0.5 §1.1（`:33-48`）、§3.1（`:93-99`）、§3.2（`:101-109`）、F1–F4/F13（`:291-303`）、AC-01（仅启动）/AC-02/AC-03/AC-04（`:330-333`）：

| 能力 | 具体内容 | 验收依据 |
| --- | --- | --- |
| RIS 批量导入 | `.ris` 单/多文件、字段映射、UTF-8/GBK/GB18030、去重、缺摘要标记 | PRD §3.2/AC-03；05 RIS-01、RIS-02 |
| PDF 上传/批量解析 | 拖拽或选择 `.pdf`、单篇/批量、元数据 + 前 3 页文字、入库 | PRD §3.1/AC-02；05 RT-04、RT-05 |
| PDF 异常处理 | 损坏、加密、空文件、伪装 PDF、扫描件、超大文件逐文件提示，不整体崩溃 | PRD §3.1；05 RT-08 |
| 导入支撑 | 项目/主题、文献库预览/搜索/筛选/删除、去重、本地持久化 | PRD §1.1；05 RT-01、RT-07、RT-22（导入部分） |

### 1.2 不在本次范围（N/A）

以下能力按 PRD v0.5 §1.2（`:50-62`）与 §9 注（`:347`）处理为 **N/A**，本报告不作 PASS/FAIL 判定：

- AI 四维抽取、覆盖矩阵、候选研究缺口、缺口清单/详情、报告导出、课堂示例模式、真实 LLM 配置/调用/审计。
- 全文存储、PDF 页码/段落证据、OCR、LLM 元数据抽取。
- 6 步端到端验收（AC-15）、WOS 在线检索（AC-16，二期）。
- AC-05–AC-15、AC-16；AC-01 仅验“安装/启动”，LLM 配置/连接测试/隐私同意为 N/A。
- 上一轮 `acceptance-report.md` v0.1 中关于 AI 标注质量、覆盖矩阵、候选缺口的 ISSUE-01–06 属于旧的全产品范围，本报告不重新裁决；其风险不因本次导入模块验收而自动关闭。

### 1.3 判定定义

| 判定 | 含义 |
| --- | --- |
| PASS | 有可复核的 Test 证据或源码+运行证据，满足对应 PRD/05 要求 |
| PASS（API/服务端） | 服务端/API/数据层通过；不包含真实浏览器 UI 层 |
| BLOCKED | 因环境/依赖无法执行，不计 PASS；不得用静态核验冒充 |
| OBSERVED | 已确认的实现边界，不计 PASS/FAIL；需产品确认是否接受 |
| 证据不足 | 源码存在或仅有开发自测/旧轮旁证，但无本轮可复核 Test 证据；不计 PASS |
| FAIL | 有证据表明不满足要求，或存在可复现的功能缺陷 |
| N/A | 不在本次交付范围 |

### 1.4 计数口径

- RIS：31 项检查 = 29 项功能/异常用例（T01–T29）+ 1 项服务健康（T30）+ 1 项代码/数据隔离（T31）；报告统称“31 项 API 用例”略宽，本报告按“31 项检查”表述。
- PDF：`tests/report.md` 15 条记录（14 PASS + 1 BLOCKED）；`tests/report-pdf.md` 14 条记录（11 PASS + 1 OBSERVED + 1 静态 PASS + 1 BLOCKED）。两份报告重叠的 T01（前端静态接线）与 T02（真实拖拽 BLOCKED）不重复计数；合并后“已执行用例（含健康检查/项目创建/静态接线）”为 14 + 11 = 25 项 PASS，0 FAIL。
- 05 清单仍为 v0.3 旧口径（要求 RT-04“正文/段落”、§4.2 全量 RT+E2E-01），与 PRD v0.5 已收窄的范围冲突；本报告以 PRD v0.5 为需求基线，05 仅引用其导入用例，不把 E2E-01/AI 作为本次阻断项（详见 §8）。

## 2. 验收方法与独立性

- **只读核验。** 3 个独立 Accept 代理分别核验 RIS、PDF、导入支撑/证据链；代理工具限定为 Read/Glob/Grep，未启动服务、未运行测试、未修改文件。主会话仅执行 `shasum`、`git status`、端口/进程检查等只读命令，用于核对报告/代码/证据哈希。
- **证据复核。** 核对三份 Test 报告的 SHA-256 与 CHANGELOG 登记一致；核对三份结构化 JSON 的 summary 与报告数字；抽查 RIS 字段/编码/去重/异常用例、PDF 单篇/批量/异常用例的 `actual` 与原始 `uploads`/`papers` 快照是否一致。
- **代码基线。** 三份 Test 报告的代码 SHA-256 与当前工作区一致；`git status` 显示 `06-MVP/` 实现代码无未提交改动。
- **未新增测试。** 本报告不新增测试用例、不启动应用、不调用 API；所有 PASS/FAIL 均引用既有 Test 报告与 JSON 证据。因此本报告不能替代 Test，也不能替代用户终裁。
- **独立性边界。** 本轮 Accept 代理独立于 Dev/Test；但 RIS/PDF 专项 Test 本身是否为“独立上下文”存在瑕疵（详见 §7），不能把本报告写成“完全独立第二方复测”。

## 3. 验收对象与基线核验

### 3.1 文档与报告哈希

| 文件 | 版本/大小 | SHA-256 | 核对结果 |
| --- | --- | --- | --- |
| `PRD.md` | v0.5 | `06731a0d8894a54ebeeb249400ce3f90607debb55040f5d543d999dadbac8ff6` | 与验收基线一致 |
| `tests/report.md` | v0.2 / 17,879 B | `1d4db39e03c21d9024165dc3ee3a4314196d318b082007dd23825137b69c6255` | 与 `versions/report_v0.2_1206.md` 及 CHANGELOG 一致 |
| `tests/report-ris.md` | v0.1 / 26,378 B | `e68a070b9f0e7bf1fe0904b36284b2a61efaac0c9e93c5b12c4a4630e815cc7d` | 与 CHANGELOG v0.11 一致 |
| `tests/report-pdf.md` | v0.1 / 21,833 B | `6bbcebe0e461166828a4172cb8f2e05f730255d0a21a2abfa7b1833b3dd537d8` | 与 CHANGELOG v0.12 一致 |
| `acceptance-report.md`（上一版） | v0.1 / 23,404 B | `6a7a012636e546f0ba4e0904a7e3e6008ff7fe3443a7e393c973a7408df90e3d` | 快照 `versions/acceptance-report_v0.1_1206.md` |

### 3.2 被测代码哈希

```text
d82cb25a8008d1a25ea83220abe19c3a1b82505411d7d8bef6e78424c4823357  06-MVP/app.py
307b592f931439f4cbc1bcaf4f00da1cdbefa306b13ab55c3d56321c4b4bc641  06-MVP/pdf_parser.py
624aefef507e0a2e2dbbeac31e9fdf34d6fd360152827761c1f6fe77ebf8c294  06-MVP/ris_parser.py
a342255555f87c6aaaae3da1d1681f97278061493a978bf18555ccc345316832  06-MVP/storage.py
f5c60864a5eeb58a7c12a6c4eb3045164bfbf955c6edfb3953f5e311d9970ea9  06-MVP/static/app.js
dccafd47c0d2f2fa5dbd8b4c91b9bc28943485a58c088cead81a868e9b0e1965  06-MVP/static/index.html
```

上述哈希与 `tests/report.md` v0.2、`tests/report-ris.md` v0.1、`tests/report-pdf.md` v0.1 的测试基线一致；三份报告均记录测试前后实现代码哈希一致，默认 `06-MVP/data/litgap.sqlite3`（`5d13a9b7…8efc`）与 `llm_secrets.json`（`154c72af…3ce8`）未被测试修改。

### 3.3 结构化证据

| 证据 | 大小/SHA-256 | 摘要 |
| --- | --- | --- |
| `/tmp/litgap-ris-test-20261206/evidence/test-results.json` | 74,921 B / `de23b0cd68a42684313b7e15c7a0519f468f928bc635de2140eddb89295debcc` | `summary: total=31, pass=31, fail=0` |
| `/tmp/litgap-pdf-test-20261206/evidence/test-results.json` | 34,340 B / `8949f7a70282efe6149bd158ac584dd2234c80a5d04ecb83d4be378a62df33d9` | `summary: total=12, pass=11, fail=0, observed=1` |
| `/tmp/litgap-test-20261206/evidence/test-results.json` | 30,443 B / `8344996c3dc5dfb1c35709d4ca832ae9d26e68b6e9514cc3f0e9827a6aff169a` | `tests/report.md` v0.2 的逐用例结果与 `papers-final.json` 旁证 |
| `acceptance-evidence.json`（上一轮） | 533,342 B / `16e608a790d454f9baf121feabf9dd131663f0c863826a81a3a2ebf5b4af20f6` | 旧轮 Accept 的 32 项 HTTP 证据；仅作旁证，不作为本轮 Test |

> `/tmp` 内容可能被系统清理；本报告已内嵌关键结论与路径，三份 Test 报告本身也内嵌了关键证据。正式提交前建议把 `/tmp` 证据复制到项目受控目录并保留哈希/截图（见 §8 D-11）。

## 4. RIS 导入逐项核验

### 4.1 判定表

| 需求/用例 | 要求摘要 | 证据 | 判定 | 说明 |
| --- | --- | --- | --- | --- |
| PRD §1.1 / AC-03 单文件导入 | `.ris` 单文件；≥10 条；入库 | `tests/report-ris.md:119-230`（T01–T10）；`/tmp/litgap-ris-test-20261206/evidence/test-results.json` T01–T10 | **PASS（API/数据层）** | 10 条 UTF-8 记录全部入库；`total=10`、`missing_abstract=1`、`with_doi=9` |
| 单文件多条记录 | 一个文件含多条 RIS 记录 | `tests/report-ris.md:123-135`；`ris_parser.py:206-246` | **PASS** | 记录数、入库数与样本一致 |
| `TI/T1` 标题 | 支持 TI 与 T1 | `tests/report-ris.md:223`（T03）；`ris_parser.py:147-148` | **PASS** | TI 与 T1 同时存在时取 TI；T1 别名记录正常 |
| `AU/A1` 作者 | 支持 AU/A1、多作者 | `tests/report-ris.md:224`（T04）；`ris_parser.py:148-149` | **PASS** | AU/A1 合并；大小写重复作者去重 |
| `PY/Y1` 年份 | 支持 PY/Y1、日期归一化 | `tests/report-ris.md:225`（T05）；`ris_parser.py:124-127,149` | **PASS** | `2021/05/01` 归一化为 `2021` |
| `JO/JF/T2` 期刊 | 三种期刊标签 | `tests/report-ris.md:225`（T05）；`ris_parser.py:150` | **PASS** | 三种标签均映射正确 |
| `AB` 摘要 | 摘要、多行续行 | `tests/report-ris.md:226`（T06）；`ris_parser.py:151` | **PASS** | 多行摘要拼接；伪标签行未误判；中文摘要正常 |
| `KW` 关键词 | 拆分、去重 | `tests/report-ris.md:227`（T07）；`ris_parser.py:136-143,152` | **PASS** | `;` 与 `；` 均可拆分；重复关键词去重 |
| `DO` DOI | DOI 归一化 | `tests/report-ris.md:228`（T08）；`ris_parser.py:130-133,153` | **PASS** | URL/`doi:`/`DOI:` 前缀、大小写、尾点均归一化 |
| `ER` 记录结束 | ER 分条；缺 ER 容错 | `tests/report-ris.md:316`（T28）；`ris_parser.py:215-246` | **PASS（文件末尾缺 ER）** | 文件末尾缺 ER 时容错并警告；文件中段/多条缺 ER 未单测（见 D-13） |
| 缺摘要标记 | `missing_abstract` 标记、可筛选 | `tests/report-ris.md:229`（T09）；`app.py:807`；`storage.py:471-474` | **PASS（API/数据层）** | `missing_abstract=true`；`?filter=missing_abstract` 仅返回该记录 |
| UTF-8/BOM | UTF-8 优先；BOM 不进入字段 | `tests/report-ris.md:238-246`（T11–T12）；`ris_parser.py:76-77` | **PASS** | BOM 文件标题首字符不是 `﻿` |
| GBK/GB18030 | 兼容 GBK/GB18030，中文不乱码 | `tests/report-ris.md:238-260`（T11–T12）；`ris_parser.py:81-82` | **PASS** | GBK 中文正常；GB18030 四字节区字符 `𠀀` 正常；无 `�` |
| 无法识别编码 | 明确报错，不静默乱码 | `tests/report-ris.md:246`（T11）；`ris_parser.py:83-86` | **PASS（已测分支）** | 4 个 `0xFF` 字节触发「无法识别文件编码」；GB18030 回退较宽，见 D-13 |
| 批量多文件 | 一次请求多文件；逐文件报告 | `tests/report-ris.md:161,302-307`（T11/T24）；`app.py:720-770` | **PASS（API）** | 7 文件、2 文件、5 文件批次均 HTTP 200；有效文件入库，异常文件不阻塞 |
| DOI 去重 | DOI 优先；变体归一化 | `tests/report-ris.md:270-275`（T14/T18/T19）；`storage.py:367-385` | **PASS** | 大小写、URL 前缀、尾点、同文件/跨文件重复均识别 |
| 标题+年份去重 | 无 DOI 时标题+年份归一化 | `tests/report-ris.md:276-280`（T15/T20–T22）；`ris_parser.py:254-260` | **PASS** | 大小写/标点/空白/全角 NFKC 变体均去重 |
| 去重反例 | 同标题不同年份/不同 DOI 不误判 | `tests/report-ris.md:277-278`（T16/T17） | **PASS** | 两条反例均正常入库 |
| 异常文件 | 无有效记录/仅 TY、ER/无标题/错误扩展名 | `tests/report-ris.md:313-319`（T25–T29）；`app.py:750-753,789-795` | **PASS** | 逐文件/逐条提示；有效记录正常入库 |
| 异常后服务健康 | 不崩溃 | `tests/report-ris.md:321-323`（T30） | **PASS** | `/api/health` 为 `ok=true, database=ok`；无 Traceback |
| 代码/数据隔离 | 测试不修改实现与默认库 | `tests/report-ris.md:30-46,325-327`（T31） | **PASS（自证）** | 5 个实现文件与默认数据哈希前后一致；隔离目录 `/private/tmp/litgap-ris-test-20261206/data2` |
| 真实浏览器 RIS 上传/多选/拖拽 | 从 UI 完成单/多文件上传并看到逐文件结果 | `tests/report-ris.md:329-348`（BLOCK-01）；`static/app.js:798-860,1006-1039`；`static/index.html:185,193` | **BLOCKED** | 环境仅 Safari，无 Chromium/Playwright；报告未伪造 PASS；静态接线不等于真实浏览器通过 |
| 缺摘要 UI 可见性 | 文献库显示「缺摘要」徽标/提示 | `static/app.js:524-525,663-668` | **BLOCKED（视觉验证）** | 代码存在徽标与提示，但未在真实浏览器观察；API 标记本身 PASS |

### 4.2 RIS 结论

- **服务端/API/数据层：PASS。** 31 项检查中 29 项功能/异常用例 + 健康检查 + 隔离检查全部 PASS，169 条断言全部通过；字段、编码、去重、缺摘要、异常逐文件处理均符合 PRD §3.2/AC-03。
- **UI 层：BLOCKED。** 真实浏览器上传/多选/拖拽与缺摘要徽标未验证；按 05 §4.1 不计 PASS。
- **综合：有条件 PASS（仅服务端/API 层）。** 不签发 AC-03 无条件 PASS。条件见 §9。
- **残余风险（次要）：** 文件中段/多条缺 ER 的警告计数可能偏小（`ris_parser.py:201-225`）；GB18030 回退较宽，其他编码可能被解成乱码而不报错（`ris_parser.py:81-86`）；`accepted`/`totals.invalid` 语义偏弱（`app.py:755-760`）；未测大写 `.RIS`、真实 WOS/水木/CNKI 导出样本。以上不影响本次已测 PASS，但不应宣称“所有 RIS 变体全量通过”。

## 5. PDF 导入逐项核验

### 5.1 判定表

| 需求/用例 | 要求摘要 | 证据 | 判定 | 说明 |
| --- | --- | --- | --- | --- |
| 前端拖拽落区 + 文件选择 + 多选 | PRD §3.1「含拖拽入口」；05 RT-04 | `static/index.html:185-193`（`risDropzone`、`accept=".ris,.pdf"`、`multiple`）；`static/app.js:1020-1040`；`tests/report-pdf.md:260-269`（PDF-T01） | **PASS（仅静态）** | 落区、选择器、`drop → uploadFiles(event.dataTransfer.files)` 代码路径存在；不证明真实手势 |
| 真实浏览器拖拽手势 | PRD §3.1；05 RT-04/05 | `tests/report.md:141-145`（PDF-T02）；`tests/report-pdf.md:271-275`（PDF-T02）；`PRD.md:48` 已披露该限制 | **BLOCKED** | 环境仅 Safari，无可自动化桌面浏览器；两轮均如实记录 BLOCKED |
| 单篇正常 PDF | RT-04/AC-02 | `tests/report.md:147-166`（T03）；`tests/report-pdf.md:114-146`（T03） | **PASS（HTTP/解析）** | 1/1 导入；标题/作者/年份/期刊/摘要/关键词/DOI 与样本一致 |
| 批量 10 篇（含 1 篇损坏） | RT-05/AC-02 | `tests/report.md:166-175`（T05）；JSON `PDF-T05` | **PASS（HTTP/解析）** | `files=10, accepted_files=9, records=9, imported=8, duplicates=1, invalid=0`；损坏文件逐文件报错 |
| 正常+损坏+加密混批 | RT-05/RT-08 | `tests/report.md:177-186`（T06）；JSON `PDF-T06` | **PASS（HTTP/解析）** | 正常文件入库；损坏/加密各自报错；互不阻塞 |
| 异常后重试 | RT-05「失败项可重试」 | `tests/report.md:188-192`（T07）；JSON `PDF-T07` | **PASS（间接证据）** | 异常请求后端点仍可用，库计数增加；未直接重传同一失败文件，但端点无失败黑名单 |
| 元数据 + 前 3 页文字 | PRD §3.1 第 96 行 | `pdf_parser.py:17`（`MAX_TEXT_PAGES=3`）、`:413-419`；测试样本均为 2 页（`tests/report-pdf.md:63-65`） | **PASS（源码；第 3 页边界未实测）** | 源码明确最多读 3 页且不存全文；无 3 页以上样本，截断边界仅有源码证据 |
| 标题提取 | 元数据→首页→文件名→跳过 | `pdf_parser.py:434-448`；`tests/report-pdf.md:114-169`（T03/T04） | **PASS** | 元数据标题、首页文字标题、无标题跳过路径均有证据 |
| 作者提取 | PRD 3.1「解析作者」 | 元数据路径：`pdf_parser.py:452-455`；`tests/report-pdf.md:114-146`（T03）；首页文字路径：`tests/report-pdf.md:183-205`（T06 OBSERVED） | **元数据 PASS；首页文字 OBSERVED** | `text_first.pdf` 首页有 `Alice Zhang, Bob Li`，入库 `authors=[]`，有“未识别到作者”警告；需产品确认 |
| 年份提取 | PRD 3.1「解析年份」 | `pdf_parser.py:214-241,460-461`；`tests/report.md:147-166`（2019）；`tests/report-pdf.md:148-169`（2023） | **PASS** | 元数据与首页两条路径均有用例；CreationDate 可能不等于发表年份（次要风险） |
| 期刊提取 | PRD 3.1「解析期刊」 | 元数据路径：`pdf_parser.py:268-283,465`；`tests/report-pdf.md:114-146`（T03）；首页文字：`tests/report-pdf.md:183-205`（T06） | **元数据 PASS；首页文字 OBSERVED** | 元数据期刊通过；首页期刊行不被采用，与作者边界相同 |
| 摘要提取 | PRD 3.1「解析摘要」 | `pdf_parser.py:286-310,466`（仅首页）；`tests/report.md:147-166`；`tests/report-pdf.md:114-169` | **PASS** | 首页摘要提取正确；无摘要置空并标记，不虚构 |
| 关键词提取 | PRD 3.1「解析关键词」 | `pdf_parser.py:313-352,471`（仅首页）；`tests/report.md:147-166`；`tests/report-pdf.md:148-169` | **PASS** | 首页关键词路径通过；元数据 `/Keywords` 不参与，PRD 未要求双来源 |
| DOI 提取 | PRD 3.1「解析 DOI」 | `pdf_parser.py:244-265,463-464`；`tests/report.md:147-166`；`tests/report-pdf.md:148-169` | **PASS** | 元数据与首页文字路径均有证据；DOI 扫描前 3 页 |
| 第 2 页诱饵隔离 | 只读前 3 页；不污染字段 | `tests/report-pdf.md:171-181`（T05）；JSON `PDF-T05` | **PASS（限当前样本）** | 标题/DOI/摘要/关键词/年份未被第 2 页诱饵污染；首页无 DOI 时源码会继续扫描第 2/3 页，PRD 允许 |
| 中文 PDF | PRD §3.1「支持中英文 PDF」 | 两份 Test 样本均为英文（`tests/report.md:56-70`；`tests/report-pdf.md:57-67`）；旁证 `acceptance-evidence.json` ACC-PDF-02 | **证据不足（本轮）** | 旧 Accept 证据显示中文记录字段非空，但正文有康熙部首码位；不是本轮独立 Test |
| 损坏 PDF | RT-08/AC-02 | `tests/report.md:194-199`（T08）；`tests/report-pdf.md:244-251`（T11） | **PASS** | 逐文件错误、未入库、服务健康 |
| 加密 PDF | RT-08/AC-02 | `tests/report.md:201-205`（T09）；`tests/report-pdf.md:226-233`（T09） | **PASS** | 非空用户密码被拒绝；库计数不变 |
| 加密内容不泄露 | RT-08「不泄露内容」 | `tests/report.md:207-210`（T09b）；`tests/report-pdf.md:234-242`（T10） | **PASS** | 响应不含密码、加密标题、CONFIDENTIAL、加密 DOI |
| 空文件 | RT-08/AC-02 | `tests/report.md:218-222`（T11）；JSON `PDF-T11` | **PASS** | 「文件为空，未找到可解析的 PDF 内容。」 |
| 伪装 PDF | RT-08/AC-02 | `tests/report.md:212-216`（T10）；JSON `PDF-T10` | **PASS** | 「文件不是有效的 PDF（缺少 %PDF- 文件头），未导入。」 |
| 扫描件 | RT-08「扫描件降级提示」 | `tests/report.md:224-237`（T12）；`tests/report-pdf.md:207-218`（T07） | **PASS** | 无文字页面降级入库；warnings 明确；`missing_abstract=true` |
| 超大 PDF | PRD §3.1 第 97 行「超大文件须逐文件明确提示，不整体崩溃」 | `app.py:41-44`（10 MB/30 MB/20 文件）、`:163-168`（总大小 413）、`:195-206`（单文件 413/文件数 400）；`static/app.js:806-819`（前端预检 toast）；报告明确未覆盖：`tests/report.md:264,274`；`tests/report-pdf.md:301,310,348` | **证据不足，且存在潜在口径差异** | 源码有确定性限制和明确提示，无证据显示崩溃；但未执行 >10 MB 用例；服务端超限为整请求 413，不是逐文件 `files` 报告，前端预检也阻断整批。若产品要求同批其余文件继续处理，当前实现不满足（见 D-02） |
| 不整体崩溃/服务健康 | RT-05/RT-08 | `tests/report.md:239-243`（T13）；`tests/report-pdf.md:253-258`（T12） | **PASS** | 异常后 health `ok=true`、`database=ok`；库计数符合预期 |
| 逐文件提示 | PRD §3.1 第 97 行 | 服务端 `app.py:731-770`；前端 `static/app.js:736-796` | **服务端 PASS；前端静态 PASS；真实 UI BLOCKED** | 损坏/加密/空/伪装/扫描件均有逐文件 errors/warnings；真实浏览器展示未验证 |
| 缺摘要标记 | PRD §3.1/§1.1 | `tests/report.md:224-237`；`tests/report-pdf.md:207-224` | **PASS** | `missing_abstract=true`；`filter=missing_abstract` 可用 |
| 重复 PDF 识别 | PRD §1.1「去重」；RT-07 导入部分 | `tests/report.md:166-175`（T05 `duplicates=1`）；`storage.py:336-435` | **PASS** | 重复文件未重复计数；去重与 RIS 共用 |
| PDF 与 RIS 混批 | PRD §1.1 同时交付 PDF/RIS | 源码 `app.py:743-753`；开发自检 `06-MVP/README.md:164`；两份 Test 均未覆盖（`tests/report.md:8`；`tests/report-pdf.md:8`） | **证据不足（非阻断）** | 源码按扩展名逐文件分派；无独立 Test；05 未列为独立用例 |

### 5.2 PDF 结论

- **服务端/HTTP/解析/异常：PASS。** 两份报告合并 25 项已执行用例（含健康检查/项目创建/静态接线）PASS、0 FAIL；单篇、批量、混批、重试、损坏/加密/空/伪装/扫描件、缺摘要、重复识别均有可复核证据。
- **真实浏览器拖拽：BLOCKED。** 两轮报告均未伪造 PASS；AC-02 不能全量 PASS。
- **未测/证据不足：** 超大 PDF（且存在整请求 413 与“逐文件提示”要求的潜在差异）、中文 PDF（本轮未复测）、PDF+RIS 混批（仅开发自检）。
- **实现边界：** 首页文字作者/期刊不被解析（OBSERVED），需产品确认；摘要/关键词仅首页、DOI 扫描前 3 页、年份取 CreationDate/ModDate 为已知启发式限制。
- **综合：有条件 PASS（仅服务端/HTTP 层）。** 不签发 AC-02 无条件 PASS。条件见 §9。

## 6. 导入支撑逐项核验

| 需求/用例 | 要求摘要 | 证据 | 判定 | 说明 |
| --- | --- | --- | --- | --- |
| F1 新建项目 | 新建并保存项目/主题 | `app.py:357-369`；`storage.py:256-292`；`tests/report.md:122-124`（PDF-T00b）；`tests/report-ris.md:26` | **PASS（功能）** | 接口与 Test 均有；Test 独立性另评 |
| F1 打开/切换项目 | 读取已有项目 | `app.py:377-381`；`static/app.js:379`；`selftest.py:291-296` | **证据不足** | 仅开发自测，无独立 Test |
| F1 保存/编辑主题 | PATCH 保存并可重读 | `app.py:382-389`；`static/app.js:919-963`；`selftest.py:275-296` | **证据不足** | 无 Test 覆盖编辑保存 |
| F4 文献库列表 | 列表与计数 | `app.py:488-501`；`storage.py:437-507`；`tests/report-ris.md:206-219`；`tests/report-pdf.md:220-224` | **PASS（功能）** | 两轮专项 Test 均以库列表断言 |
| F4 搜索 | 多字段搜索 | `storage.py:446-469`；上一轮 `acceptance-report.md:78`（ACC-LIB-01）；`selftest.py:398-410` | **证据不足** | 只有上一轮 Accept 代测与开发自测；RIS/PDF 专项 Test 未测 `q` 搜索 |
| F4 筛选 | 缺摘要/有 DOI | `tests/report-ris.md:229`（T09）；`tests/report-pdf.md:222-224`（T08） | **PASS（功能）** | Test 断言 `filtered_total` 与返回集合 |
| F4 预览 | 单条文献详情 | `static/app.js:608-683`；`static/index.html:616-627` | **证据不足** | 仅源码/静态页面，无运行断言 |
| F4 删除 | 删除并同步计数/分析集合 | `app.py:509-511`；`storage.py:520-533`；`storage.py:131-135`（CASCADE）；`selftest.py:443-456` | **证据不足** | 仅开发自测；删除同步分析集合未验证 |
| 去重-PDF | 重复 PDF 识别 | `tests/report.md:166-175`（T05 `duplicates=1`） | **PASS（功能）** | Test 断言重复计数与库计数 |
| 去重-RIS | DOI、标题+年份、跨文件、反例 | `tests/report-ris.md:262-296`（T13–T23） | **PASS（功能）** | 11 个去重场景含不误判反例 |
| 去重-跨格式 | PDF 与 RIS 之间去重 | `storage.py:336-435`（共用 `add_papers`）；`docs/测试记录_v1.md:33`（D-05 开发自测） | **证据不足** | 源码共用逻辑，仅开发自测，无独立 Test |
| F13/AC-13 导入部分 | 本地保存、重启恢复 | `storage.py:63-67`（WAL）、`:68-207`；`selftest.py:464-484`；`06-MVP/README.md:155-156` | **证据不足** | 重启恢复仅开发自测；专项 Test 均未重启 |
| AC-01 启动部分 | 启动、health、首页、启动说明 | `app.py:702-715,951-990`；`README.md:51-83`；`tests/report.md:109-139`；`tests/report-ris.md:321-323`；`tests/report-pdf.md:93` | **PASS（仅启动部分）** | health、首页/静态资源、启动说明有证据；控制台/空状态未独立验证 |

**导入支撑结论：部分通过。** 新建项目、文献库列表/筛选、同格式去重、缺摘要筛选有 Test 证据；打开/编辑、搜索、预览、删除、跨格式去重、重启恢复证据不足。PRD §1.1 将这些列为导入支撑能力，完整交付仍需补测或用户明确收窄范围。

## 7. 三权分立与证据链核验

### 7.1 Test 报告证据强度

| 报告 | 结构/摘要 | 证据一致性 | 评价 |
| --- | --- | --- | --- |
| `tests/report.md` v0.2 | 15 条记录：14 PASS/0 FAIL/1 BLOCKED；PDF 专项 | JSON `counts` 与报告一致；代码/数据哈希一致；T03 保留完整入库字段 | 覆盖面强（单篇/批量/混批/重试/异常/隔离）；未覆盖中文、超大、真实 UI；T05/T06 逐文件原始响应未全部留存 |
| `tests/report-ris.md` v0.1 | 31 项检查/169 断言全 PASS；RIS 专项 | JSON `summary` 与报告一致；逐用例 checks 求和 169；抽查字段/编码/去重/异常与 `uploads`/`papers` 一致 | API/数据层证据强；UI BLOCKED 未计入；未覆盖超大/文件数上限/真实 UI |
| `tests/report-pdf.md` v0.1 | 12 个 HTTP/解析用例：11 PASS/0 FAIL/1 OBSERVED；95 条断言；前端静态 PASS；UI BLOCKED | JSON `summary` 与报告一致；JSON 保留全部 uploads/papers；静态核验给出精确行号 | 字段来源与证据深度强（元数据 vs 首页、第 2 页诱饵、扫描件、加密泄露）；不覆盖批量/空/伪装/重试/重复；T06 OBSERVED |

### 7.2 三权分立流程

| 环节 | 事实 | 评价 |
| --- | --- | --- |
| Dev | 导入功能由 Dev 实现；PDF 增量轮次 Dev 被环境停止后主会话修复（`dialog.md:139-144`、`CHANGELOG.md` v0.5） | 功能有实质工作；PDF 增量 Dev 独立性不完整 |
| Test（PDF v0.2） | 外部独立 Test 会话执行；曾越权修改 CHANGELOG/dialog/versions，主会话按 CLAUDE.md 第 4 条回退 CHANGELOG 并重新登记（`dialog.md:179-188`） | 上下文独立成立；角色边界被突破，流程有瑕疵 |
| Test（RIS/PDF v0.1） | 主会话以 Test 角色直接执行，用户明确要求“不启动子代理、直接在当前会话跑完测试”（`dialog.md:196`、`:207`） | 功能证据可用；严格按 CLAUDE.md §3“独立上下文 Agent”未成立；用户授权可解释，但不能写成“完全独立 Test” |
| Accept（上一轮） | `acceptance-report.md` v0.1 自行启动服务并执行 32 项黑盒用例（`:3`、`:11`） | Accept 代 Test，越权；其功能证据仅作旁证 |
| Accept（本轮） | 3 个只读 Accept 代理，仅 Read/Glob/Grep；主会话仅只读哈希/状态检查与汇总 | 本轮 Accept 未代 Test；但报告由主会话落盘，不能替代用户终裁 |
| 05 §5/过程证据 | 05 §5 执行记录与三权验证仍空白/待验证（`05:216-251`）；`过程证据/` 为空 | 证据链未闭合 |
| 用户终裁 | 未发生（05 §5.5 仍“待执行”） | 最终验收权仍在用户 |

### 7.3 证据链结论

- **功能证据链：基本可用。** 三份 Test 报告 + 结构化 JSON + 代码/数据哈希 + 隔离记录，能支撑 RIS/PDF 服务端能力判定。
- **流程证据链：未闭合。** Test 独立上下文、05 §5 记录、`过程证据/`、用户终裁均未补齐；按 05 §1.2「缺任一环视为未完成」，不能宣称三权分立合规。
- **不得夸大：** 两份 PDF 报告不是独立重复实验，而是“广度 + 深度”互补；重叠的 T01/T02 只有静态接线与同一环境 BLOCKED，不能用“两份报告都通过”夸大交叉验证强度。

## 8. 差异点、问题与风险清单

> 严重度：**阻断** = 影响正式放行/AC 全量判定；**重要** = 影响交付完整度或证据链；**次要** = 残余风险/口径问题。

### D-01（阻断，正式放行）真实浏览器 RIS/PDF 上传/拖拽 BLOCKED

- 证据：`tests/report.md:141-145`；`tests/report-pdf.md:271-275`；`tests/report-ris.md:344-348`；`PRD.md:48` 已披露该限制。
- 影响：RT-04/RT-05/RIS-01/RIS-02 的 UI 层未验证；按 05 §4.1 BLOCKED 不计 PASS，AC-02/AC-03 不能无条件 PASS。
- 建议：在有 Chromium/Playwright 或人工受控桌面环境补测并保留截图/录屏；或由用户书面接受 PRD §1.1 已披露的环境限制，以“前端静态接线 + 同构 HTTP 上传”作为本次替代证据。

### D-02（重要）超大 PDF 未实测，且整请求 413 与“逐文件提示”存在潜在口径差异

- 证据：`PRD.md:97`；`app.py:41-44,163-168,195-206`；`static/app.js:806-819`；`tests/report.md:264,274`；`tests/report-pdf.md:301,310,348`。
- 影响：未执行 >10 MB 用例；服务端超限直接 413 整请求，不是逐文件 `files` 报告；前端预检也阻断整批。若产品要求“同批其余文件继续处理”，当前实现不满足 PRD §3.1 的字面要求。
- 建议：补测 >10 MB 单文件（及 30 MB 总量/21 文件），核对 413 JSON 与前端 toast；明确产品期望是“整批拒绝”还是“逐文件继续”，必要时 Dev 修复后重测，或用户书面豁免。

### D-03（重要）中文 PDF 本轮未复测，旧证据有文本保真度风险

- 证据：两份 PDF Test 样本均为英文（`tests/report.md:56-70`；`tests/report-pdf.md:57-67`）；PRD §3.1 第 95 行/F2 要求中英文；旧 Accept 旁证 `acceptance-evidence.json` ACC-PDF-02；旧报告 `acceptance-report.md:128` 记录康熙部首码位问题。
- 影响：中文 PDF 字段提取未在本轮独立 Test 中复现；文本保真度可能影响摘要/关键词质量。
- 建议：补一个中文 PDF 样本，至少断言标题/作者/年份/期刊/摘要/关键词/DOI；或用户接受旧旁证并记录文本保真度风险。

### D-04（重要）PDF 首页文字中的作者/期刊不被解析（OBSERVED）

- 证据：`tests/report-pdf.md:183-205`（PDF-T06）；`pdf_parser.py:452-455`（作者仅元数据）、`:268-283,465`（期刊仅元数据）；`dialog.md:211` 记录“待产品确认”。
- 影响：`text_first.pdf` 首页明确有作者/期刊行，入库 `authors=[]`、`journal=""`；不崩溃、不虚构，但严格解读下“从已读取的首页文字解析全部题录字段”不满足。元数据路径本身 PASS。
- 建议：产品书面确认是否接受“作者/期刊仅元数据来源”；若接受，写入 PRD/README 作为已知限制；若不接受，退回 Dev 扩展首页作者/期刊识别并重测。

### D-05（重要）AC-04 搜索/预览/删除与 AC-13 重启恢复无独立 Test

- 证据：`app.py:488-514`、`storage.py:446-469,520-533`；`selftest.py:398-410,443-456,464-484`；上一轮 `acceptance-report.md:78`（搜索旁证）；RIS/PDF 专项 Test 未覆盖。
- 影响：PRD §1.1 将文献库预览/搜索/筛选/删除、本地持久化列为导入支撑；当前只有列表/筛选/同格式去重有 Test 证据，完整交付不能宣称全部 PASS。
- 建议：补测 RT-07（搜索/预览/删除）与 RT-22（重启恢复）；或用户明确本次只验收 RIS/PDF 解析与入库，把支撑能力列为已知未测项。

### D-06（重要）跨格式去重仅开发自测

- 证据：`storage.py:336-435`；`docs/测试记录_v1.md:33`（D-05）；两份 Test 均未覆盖 PDF+RIS 混批去重。
- 影响：源码共用去重逻辑，但“PDF 与 RIS 互相去重”无独立 Test 证据。
- 建议：补一个 PDF+RIS 混批重复样本；或用户接受开发自检旁证。

### D-07（次要）PDF 与 RIS 混批无独立 Test

- 证据：`app.py:743-753`；`06-MVP/README.md:164` 开发自检；`tests/report.md:8`、`tests/report-pdf.md:8` 明确排除 RIS。
- 影响：源码支持逐文件分派；05 未把混批列为独立验收项，暂不阻断。
- 建议：补测或用户接受。

### D-08（阻断，流程）05 清单仍为 v0.3 旧口径，与 PRD v0.5 冲突

- 证据：`05:5,10,57-59`（状态/基线）；`05:115`（RT-04 要求“正文/段落”）；`05:184`（§4.2 要求全量 RT+E2E-01）；`05:216-251`（§5 空白）；`05:262-264`（§7.1 称 MVP 尚未开发）；PRD v0.5 §1.2 已将段落/AI/E2E 移出。
- 影响：正式放行口径不唯一；若直接按 05 原规则，会把本次不要求的 AI/E2E 当阻断项；若按 PRD v0.5，05 又不能作为完整验收记录。
- 建议：升 05 到 v0.4：写明本次范围、RT-04 “元数据 + 前 3 页文字”口径、§4.2 只对导入用例生效、§5 填实际记录、§5.3 填三权证据、§5.5 填 Accept/用户结论。

### D-09（重要/文档）06-MVP README、02-产品形态说明书、根 README 仍为旧口径

- 证据：`06-MVP/README.md:167-168,221,234` 仍称“正式 Test/Accept 未执行、tests/report 外部改写无效”；`02-产品形态说明书.md:3,13-23` 仍按 01 v0.3 全量 MVP；`README.md:109-123` 仍写 CHANGELOG v0.10、RIS 未覆盖，未列 report-ris/report-pdf。
- 影响：评审者可能误读交付范围与测试状态；不改变功能结论，但影响文档一致性。
- 建议：更新或标注“历史文档，本次范围以 PRD v0.5/01 v0.4 为准”；README 补列三份 Test 报告与当前状态。

### D-10（阻断，流程）Test 独立上下文未完全成立

- 证据：`tests/report-ris.md:5`、`tests/report-pdf.md:5` 自述“独立 Test”；`dialog.md:196,207` 记录由“主会话（Test 角色）”执行；用户 10:33/11:16 明确要求“不启动子代理、直接在当前会话跑完测试”；CLAUDE.md §3 要求三角色由独立上下文 Agent 承担。
- 影响：功能证据可用；严格三权分立口径下，RIS/PDF 专项 Test 的独立性弱于 report.md v0.2；不能写成“完全独立第二方复测”。
- 建议：由独立上下文 Test 重跑，或在 `dialog.md` 明确记录“本轮用户授权当前会话执行 Test”的偏差；05 §5.3 如实登记。

### D-11（次要）证据在 `/tmp`、无截图，05 要求截图

- 证据：三份报告证据路径均在 `/tmp`（`tests/report-ris.md:377-390`；`tests/report-pdf.md:319-330`；`tests/report.md:282-292`）；05 §3.2 要求截图（`05:159-169`）。
- 影响：`/tmp` 可能被清理；UI 截图要求未满足，与 UI BLOCKED 一并构成证据形式缺口。
- 建议：把关键 JSON/日志复制到项目受控目录（如 `过程证据/`），保留哈希；补测 UI 时留截图/录屏。

### D-12（次要）两份 PDF 报告用例编号冲突

- 证据：`PDF-T05/T06/T07/T08/T10/T11/T12/T13` 在 `tests/report.md` 与 `tests/report-pdf.md` 中含义不同（如 report.md 的 T05 是批量 10 篇，report-pdf 的 T05 是第 2 页诱饵）。
- 影响：汇总时若不带报告路径会串号，削弱证据可追溯性；此外 `tests/report.md` 的 T05/T06 仅保留 totals 与异常文件报告，未保留全部逐文件原始响应；`tests/report-pdf.md` 的 JSON 保留了全部 uploads/papers，证据更完整。
- 建议：后续报告使用命名空间（如 `RPT05` / `RPF05`）或在验收报告中始终带报告路径；补存批量用例的完整逐文件响应。

### D-13（次要）RIS 残余风险与口径

- 证据：`ris_parser.py:201-225`（多条缺 ER 时警告计数可能偏小）；`:81-86`（GB18030 回退较宽）；`app.py:755-760`（`accepted`/`invalid` 语义偏弱）；`tests/report-ris.md:356-359`（观察/未覆盖）。
- 影响：不丢失记录，但提示完整性/指标可读性一般；未测大写 `.RIS`、真实 WOS/水木/CNKI 导出样本。
- 建议：后续补测/优化，不阻断本次 API 层 PASS。

### D-14（次要）PRD §11/签认状态仍滞后

- 证据：`PRD.md:381` 仍只引用 `tests/report.md` v0.2，未引用 report-ris/report-pdf；`PRD.md:6` 状态“待用户复核”；`01-需求确认清单.md:391-393` 确认框未勾选。
- 影响：文档状态与现有测试证据不一致；形式签认缺项。
- 建议：PRD §11 补列三份报告；用户终裁时补签。

### D-15（次要）CHANGELOG/dialog 对 acceptance 产物登记不全

- 证据：`CHANGELOG.md:7-39` 在本轮登记前无 `acceptance-report.md`、`accept/report.md`、`accept/report-v2.md`；本轮已补登 `acceptance-report.md` v0.2（见 §10），`accept/report.md`、`accept/report-v2.md` 仍未登记；`dialog.md` 未记录 10:51 的 `accept/report.md` 与 11:05 的 `accept/report-v2.md`。
- 影响：验收产物版本链不完整；本报告已补登自身版本，历史验收产物仍缺登记。
- 建议：补登记历史验收报告，或在 CHANGELOG 中标注“历史验收产物，仅留存”。

### D-16（次要）PDF 年份取 CreationDate/ModDate，可能不等于发表年份

- 证据：`pdf_parser.py:214-233`；`tests/report.md:147-166` 用 CreationDate 年 2019 作为“年份”断言。
- 影响：启发式质量风险，可能影响按年份筛选/统计。
- 建议：后续优先 `citation_date`/`prism:publicationdate` 等发表年份字段；不阻断本次。

### D-17（次要）批量 PDF 无逐文件进度

- 证据：`tests/report.md:262` 观察 2；`static/app.js:823` 只有“正在上传并解析 N 个文件…”忙状态。
- 影响：05 RT-05 的预期结果未强制要求进度，仅 UX 限制，不判 FAIL。
- 建议：后续增加逐文件进度/状态。

## 9. 验收结论、条件与用户终裁

### 9.1 分域结论

| 验收对象 | 结论 | 依据 |
| --- | --- | --- |
| RIS 批量导入 | **有条件 PASS（服务端/API 层）** | 31 项检查/169 断言 PASS；字段/编码/去重/缺摘要/异常均通过；UI BLOCKED |
| PDF 上传/批量解析/异常 | **有条件 PASS（服务端/HTTP/解析层）** | 25 项已执行用例（含健康检查/项目创建/静态接线）PASS/0 FAIL；UI BLOCKED；超大/中文 PDF 未测；作者/期刊首页文字 OBSERVED |
| 导入支撑 | **部分通过（证据不足）** | 新建/列表/筛选/同格式去重 PASS；搜索/预览/删除/跨格式去重/重启恢复无独立 Test |
| 三权分立/证据链 | **未闭合（流程不通过）** | Test 独立上下文、05 §5、过程证据、用户终裁缺失 |
| 整个文献导入模块正式 PASS | **不签发** | AC-02/AC-03 不能无条件 PASS；AC-04/AC-13 证据不足 |

### 9.2 总体结论

**有条件通过（Conditional PASS）。**

- **功能层：** 用户本轮指定的 RIS、PDF 文献导入核心功能，服务端/解析能力已达到本次交付的实质要求；未发现阻断性功能缺陷；25 项 PDF 已执行用例与 31 项 RIS 检查均 0 FAIL。
- **不签发：** AC-02/AC-03 无条件 PASS；不宣称“整个文献导入模块正式验收通过”或“MVP 通过”。
- **严格按 05 §4.2：** 因真实拖拽 BLOCKED、超大 PDF/中文 PDF/导入支撑未测、05 记录空白、用户终裁未发生，正式放行应判 **不通过（证据链未闭合）**。本报告的“有条件 PASS”是功能层建议，不是 05 意义上的正式放行。

### 9.3 转为正式 PASS 的条件

1. **UI 替代证据或补测。** 用户书面接受 PRD §1.1 已披露的“真实浏览器拖拽 BLOCKED”，以“前端静态接线 + 同构 HTTP 上传”作为本次替代证据；或补一次 Chromium/Playwright/人工受控桌面的 RIS/PDF 上传/拖拽截图/录屏。
2. **超大 PDF 补测或豁免。** 至少 1 个 >10 MB 单文件，核对 413 JSON 与前端 toast；明确“整批拒绝”还是“逐文件继续”；必要时补 30 MB 总量/21 文件上限。未补测则需用户书面豁免，不能直接计 PASS。
3. **中文 PDF 补测或旁证接受。** 至少 1 个中文 PDF，断言标题/作者/年份/期刊/摘要/关键词/DOI；或用户接受旧 Accept 旁证并记录康熙部首码位/文本保真度风险。
4. **产品确认 PDF-T06 边界。** 确认“作者/期刊仅元数据来源”是否可接受；接受则写入 PRD/README 作为已知限制，不接受则退回 Dev 扩展首页作者/期刊识别并重测。
5. **导入支撑补测或范围收窄。** 补测 RT-07 搜索/预览/删除、RT-22 重启恢复、跨格式去重；或用户明确本次只验收 RIS/PDF 解析与入库，把支撑能力列为已知未测项。
6. **05 与文档更新。** 05 升 v0.4，对齐 PRD v0.5；更新 06-MVP README、02-产品形态说明书、根 README；PRD §11 补列 report-ris/report-pdf。
7. **流程补证与终裁。** 由独立上下文 Test 重跑，或在 dialog 明确记录用户授权当前会话执行 Test 的偏差；05 §5/§5.3/§5.5 填实际记录；用户在 `dialog.md` 完成终裁并补签 01/PRD。

### 9.4 用户终裁

| 角色 | 结论/签字 | 日期 |
| --- | --- | --- |
| 独立 Accept（3 个只读核验代理汇总） | **有条件通过（功能层）；正式 05 放行不通过（证据链未闭合）** | 2026-12-06 11:38 CST |
| 用户终裁 | **待终裁** | —— |

> 本结论只是独立 Accept 的建议；最终验收权归用户。用户可选择“接受条件、按有条件通过收口”，或“要求严格按 05 补测后再放行”。

## 10. 版本、本地留存与回滚

| 项目 | 内容 |
| --- | --- |
| 当前报告版本 | `acceptance-report.md` v0.2 |
| 上一版快照 | `versions/acceptance-report_v0.1_1206.md`（SHA-256 `6a7a012636e546f0ba4e0904a7e3e6008ff7fe3443a7e393c973a7408df90e3d`） |
| 台账 | `CHANGELOG.md` 升 v0.13；`dialog.md` 追加本轮用户输入、范围、快照、Agent 结论、总体结论与版本发布记录 |
| 回滚方法 | 从 `versions/` 复制 `acceptance-report_v0.1_1206.md` 回项目根，重命名为 `acceptance-report.md`（去掉版本与日期后缀），并在 `dialog.md` 登记回滚原因与目标版本 |
| 未改动 | `06-MVP/` 业务代码、`tests/` 测试报告、`05-测试与三权分立验证清单.md`、PRD/01/README 等需求文档 |

**交付前可回答：** 当前版本是 `acceptance-report.md` v0.2；上一版快照在 `versions/acceptance-report_v0.1_1206.md`；回滚方法见上表。

## 11. 证据索引

| 证据 | 路径 | 用途 |
| --- | --- | --- |
| 需求基线 | `PRD.md`（v0.5） | §1.1/§3.1/§3.2/F2/F3/AC-02/03/04 |
| 测试计划（旧口径） | `05-测试与三权分立验证清单.md`（v0.3） | RIS-01/02、RT-01/04/05/07/08/22、§4.1/§4.2 |
| PDF 专项 Test v0.2 | `tests/report.md` | 单篇/批量/混批/重试/异常/隔离 |
| RIS 专项 Test v0.1 | `tests/report-ris.md` | 字段/编码/去重/异常/批量 |
| PDF 字段与异常 Test v0.1 | `tests/report-pdf.md` | 元数据 vs 首页、第 2 页诱饵、扫描件、加密泄露 |
| RIS 结构化证据 | `/tmp/litgap-ris-test-20261206/evidence/test-results.json` | 31 项/169 断言原始结果 |
| PDF 结构化证据（report-pdf） | `/tmp/litgap-pdf-test-20261206/evidence/test-results.json` | 12 用例/95 断言原始结果 |
| PDF 结构化证据（report.md） | `/tmp/litgap-test-20261206/evidence/test-results.json` | 14 PASS/1 BLOCKED 原始结果 |
| 旧轮 Accept 证据 | `acceptance-evidence.json` | 上一轮 32 项 HTTP 旁证；非本轮 Test |
| 上一轮 Accept 报告 | `acceptance-report.md` v0.1 / `versions/acceptance-report_v0.1_1206.md` | 旧范围验收记录；本报告已取代其工作区版本 |
| 上一轮 Accept v2 | `accept/report-v2.md` | 2026-12-06 11:05 有条件通过报告；本报告在其后新增 RIS/PDF 专项 Test |
| 实现代码 | `06-MVP/app.py`、`pdf_parser.py`、`ris_parser.py`、`storage.py`、`static/app.js`、`static/index.html` | 源码证据 |
| 版本台账 | `CHANGELOG.md`（v0.13）、`versions/CHANGELOG_v0.12_1206.md` | 版本对照与变更记录 |
| 决策台账 | `dialog.md` | 用户输入、范围、Agent 结论、版本发布、用户终裁状态 |

### 11.1 关键代码定位

| 主题 | 位置 |
| --- | --- |
| 上传限制 | `06-MVP/app.py:41-44`（10 MB/30 MB/20 文件）、`:146-211`（multipart 解析与 413/400） |
| 导入分派 | `06-MVP/app.py:720-770`（逐文件报告）、`:743-753`（按扩展名分派） |
| RIS 解码 | `06-MVP/ris_parser.py:63-86` |
| RIS 字段映射 | `06-MVP/ris_parser.py:146-163` |
| RIS 去重键 | `06-MVP/ris_parser.py:249-268`；`06-MVP/storage.py:336-435` |
| PDF 解析范围 | `06-MVP/pdf_parser.py:17`（`MAX_TEXT_PAGES=3`）、`:413-419` |
| PDF 字段提取 | `06-MVP/pdf_parser.py:433-492`；作者仅元数据 `:452-455`；期刊仅元数据 `:268-283`；摘要/关键词仅首页 `:466,:471` |
| 文献库/项目 API | `06-MVP/app.py:357-389`（项目）、`:488-514`（文献库） |
| 持久化 | `06-MVP/storage.py:63-207` |
| 前端接线 | `06-MVP/static/app.js:736-796`（逐文件展示）、`:798-860`（上传）、`:1006-1039`（拖拽）；`static/index.html:185-193` |

### 11.2 未执行/未读取

- 未启动 `06-MVP/app.py`，未调用 HTTP API，未运行 `selftest*.py` / `run_tests.py`，未新增测试。
- 未做浏览器 UI 操作，未模拟真实拖拽，未上传超大/中文 PDF。
- 未读取 `06-MVP/data/llm_secrets.json` 内容。
- 未修改任何业务代码、测试报告、验收标准、05/PRD/01/README。

---

**验收执行：** 独立 Accept（3 个只读核验代理：RIS、PDF、导入支撑/证据链）
**汇总/落盘：** 主会话（仅汇总与留痕，未参与功能判定）
**验收日期：** 2026-12-06 11:38 CST
**最终验收权：** 用户
