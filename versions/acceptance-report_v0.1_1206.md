# 独立验收报告：研究生论文文献缺口挖掘网页工具（MVP v0.2）

**本验收由独立验收代理完成，独立于开发代理、测试代理。** 验收代理未参与开发与 Test 环节，未修改任何实现代码、测试用例或验收标准；仅执行黑盒访问、记录证据，并新增本报告与 `acceptance-evidence.json`。

- 项目：研究生论文文献缺口挖掘网页工具（MEM 课程 AI Agent 作业）
- 被测对象：`06-MVP/` MVP v0.2（`/api/health` 返回 version 0.2；含 2026-12-04 PDF 元数据导入增量）
- 服务地址：`http://127.0.0.1:8765`
- 验收时间：2026-12-06 03:08 CST
- 需求基线：`PRD.md` v0.4、`01-需求确认清单.md` v0.3、`05-测试与三权分立验证清单.md` v0.3
- 验收范围：用户指定的六项能力——RIS 文件导入解析；PDF 文件批量上传与解析；文献信息提取；文献标注；覆盖矩阵生成；异常文件（损坏/加密 PDF 等）容错提示
- 验收方式：按 README 启动交付代码（未修改）；使用隔离临时数据目录；通过 HTTP API 自动发起验证；全程未调用外部网络与真实 LLM
- 证据文件：`acceptance-evidence.json`（SHA-256：`16e608a790d454f9baf121feabf9dd131663f0c863826a81a3a2ebf5b4af20f6`）

> 服务启动说明：验收开始时 `127.0.0.1:8765` 无监听。验收代理按 `06-MVP/README.md` 启动交付代码，数据目录为 `/tmp/litgap-accept-20261206/data5`（与项目默认数据隔离）；最终一轮验收完成后已停止服务。测试过程中未修改项目代码、数据库 schema 或测试文件。

## 1. 测试环境与夹具

| 项目 | 内容 |
| --- | --- |
| 操作系统 | macOS Darwin 25.6.0 |
| Python | 3.9.6 |
| PDF 解析依赖 | pypdf 6.21.4 |
| 被测版本 | MVP v0.2（app.py v0.4；需求文档所述一期 MVP 的中间版本） |
| LLM 模式 | 默认 Stub（provider=stub，model=stub-deterministic，prompt_version=stub-heuristic-v1）；未配置真实 API Key，未取得真实 LLM 调用同意 |
| 单次分析上限 | 默认 10 篇；为完成 14 篇项目的标注，通过配置接口将 `max_papers_per_run` 调为 20（配置变更属正常用户设置，非代码修改） |
| 浏览器 UI | 未做浏览器自动化；本次为接口级黑盒验收，界面交互与文案不在判定范围内 |

验收夹具（均由验收代理生成，存放于 `/tmp/litgap-accept-20261206/fixtures/`）：

- RIS：`ris_main_utf8.ris`（12 条，中英文混合，含 1 条缺摘要，含 DOI/关键词/期刊）、`ris_duplicates.ris`（2 条：1 条 DOI 重复、1 条标题+年份重复）、`ris_gbk.ris`（2 条，GB18030/GBK）、`ris_malformed.ris`（无有效记录）、批量上传使用上述 UTF-8 + GBK 两文件。
- PDF：`pdf_normal_en.pdf`（英文，元数据+首页摘要/关键词/DOI）、`pdf_normal_en2.pdf`、`pdf_normal_en3.pdf`、`pdf_normal_cn.pdf`（中文，cupsfilter 生成并写入中文元数据）、`pdf_scanned.pdf`（空白页/无文字，带标题元数据）、`untitled.pdf`（无标题、无元数据）、`pdf_corrupted.pdf`（损坏结构）、`pdf_encrypted.pdf`（用户口令加密）、`pdf_fake.pdf`（无 `%PDF-` 文件头）、`notes.txt`（不支持类型）。

## 2. 逐项验收记录

### 2.1 环境与基线

| 用例编号 | 需求映射 | 预期结果 | 实际结果 | 是否通过 |
| --- | --- | --- | --- | --- |
| ACC-ENV-01 | RT-01 / AC-01 | `/api/health` 返回 200，ok=true、version=0.2、database=ok；首页 200 | health HTTP 200：`{"ok": true, "version": "0.2", "database": "ok"}`；首页 HTTP 200 | 通过 |
| ACC-ENV-02 | RT-08 | 完成全部异常上传后服务仍可用 | 全部异常用例后 health 仍为 ok=true | 通过 |

### 2.2 RIS 文件导入解析

| 用例编号 | 需求映射 | 预期结果 | 实际结果 | 是否通过 |
| --- | --- | --- | --- | --- |
| ACC-RIS-01 | RIS-01 / AC-03 / F3 | UTF-8 单文件 ≥10 条全部解析入库；records=12、imported=12、duplicates=0、invalid=0、无错误 | HTTP 200；records=12、imported=12、duplicates=0、invalid=0；encoding=UTF-8；errors=[] | 通过 |
| ACC-RIS-02 | RIS-01 / AC-03 | TI/AU/PY/JO/AB/KW/DO 字段映射正确；中文无乱码；source_type=RIS | 标题、作者（2 人）、年份 2023、期刊、摘要、4 个关键词、DOI 均与夹具一致；中文正常；source_type=RIS、source_filename 正确 | 通过 |
| ACC-RIS-03 | RIS-01 / AC-03 | 库 total=12、missing_abstract=1；缺摘要记录摘要为空且标记 true | 库 total=12、missing_abstract=1、with_doi=12；对应记录 abstract=""、missing_abstract=true | 通过 |
| ACC-RIS-04 | RIS-02 / AC-03 | DOI 重复与标题+年份重复均被去重；imported=0、duplicates=2 | records=2、imported=0、duplicates=2；库 total 保持 12 | 通过 |
| ACC-RIS-05 | RIS-02 / AC-03 | GBK/GB18030 可识别；records=2、imported=2；中文正确 | encoding=GB18030/GBK；records=2、imported=2、errors=[]；中文标题/摘要正确；库 total=14 | 通过 |
| ACC-RIS-06 | RIS-02 / RT-08 | 无有效记录 RIS 逐文件报错，不导入、不崩溃 | 返回“未找到有效 RIS 记录；请检查文件是否包含 TY/ER 标签。”；imported=0；库计数不变；服务健康 | 通过 |
| ACC-RIS-07 | RIS-02 / F3 | 一次请求上传多个 RIS 均处理；两种编码均识别 | files=2、accepted_files=2、records=14、imported=14、duplicates=0；UTF-8 与 GB18030/GBK 均识别 | 通过 |

### 2.3 PDF 文件批量上传与解析

| 用例编号 | 需求映射 | 预期结果 | 实际结果 | 是否通过 |
| --- | --- | --- | --- | --- |
| ACC-PDF-01 | RT-04 / AC-02 / F2 | 单篇正常 PDF 解析标题/作者/年份/期刊/摘要/关键词/DOI；source_type=PDF | 1/1 导入；标题、作者 `["Alice Zhang","Bob Li"]`、年份 2023、期刊、摘要、4 个关键词、DOI 均正确；source_type=PDF | 通过 |
| ACC-PDF-02 | RT-05 / AC-02 / F2 | 3 个 PDF 批量上传全部处理，中英文混合；中文 PDF 字段可提取 | files=3、accepted_files=3、imported=3、errors=[]；中文记录标题/作者/年份/期刊/摘要/关键词/DOI 均提取成功 | 通过（见 2.9 中文文本编码说明） |
| ACC-PDF-03 | RT-08 / F2 | 扫描件/无文字 PDF 明确降级提示；可入库；missing_abstract=true | warnings 含“未提取到可复制文字（可能是扫描件）…降级入库”；按元数据标题入库；missing_abstract=true | 通过 |
| ACC-PDF-04 | F2 / RT-08 | 无标题 PDF 跳过并提示 | invalid=1、imported=0；errors=“未能确定 PDF 标题，已跳过（未导入无标题文献）。” | 通过 |
| ACC-PDF-05 | AC-02 / F4 | PDF 项目库计数与缺摘要统计正确 | total=5、missing_abstract=1（扫描件）、with_doi=4 | 通过 |

### 2.4 异常文件容错

| 用例编号 | 需求映射 | 预期结果 | 实际结果 | 是否通过 |
| --- | --- | --- | --- | --- |
| ACC-ERR-01 | RT-08 / AC-02 | 损坏 PDF 逐文件报错；imported=0；不崩溃 | HTTP 200；errors=“PDF 文件损坏或结构无法解析，未导入。”；imported=0；事后服务健康 | 通过 |
| ACC-ERR-02 | RT-08 / AC-02 | 加密 PDF 逐文件提示；imported=0；不崩溃 | HTTP 200；errors=“PDF 已加密，无法读取内容；请先解除加密后重试。”；imported=0；事后服务健康 | 通过 |
| ACC-ERR-03 | RT-05 / RT-08 | 正常+损坏+加密混批：正常文件入库，异常各自报错 | files=3、accepted_files=1、imported=1；正常文件导入 1，损坏/加密文件各自返回错误；互不影响 | 通过 |
| ACC-ERR-04 | RT-08 / F2 | 伪造 `.pdf` 扩展名给出明确错误 | errors=“文件不是有效的 PDF（缺少 %PDF- 文件头），未导入。” | 通过 |
| ACC-ERR-05 | F2 / F3 | 不支持的文件类型有提示 | errors=“仅支持 .ris 与 .pdf 文件；该文件未处理。” | 通过 |

### 2.5 文献信息提取（文献库侧）

| 用例编号 | 需求映射 | 预期结果 | 实际结果 | 是否通过 |
| --- | --- | --- | --- | --- |
| ACC-LIB-01 | RT-07 / AC-04 | 搜索“准实验”命中对应中文记录 1 条 | filtered_total=1；标题为“准实验研究：本科生教学与学习中的问卷调查” | 通过 |
| ACC-LIB-02 | RT-07 / AC-04 | 缺摘要筛选=1；有 DOI 筛选=14 | missing_abstract=1；with_doi=14 | 通过 |

### 2.6 文献标注（四维标注、证据、人工校正）

| 用例编号 | 需求映射 | 预期结果 | 实际结果 | 是否通过 |
| --- | --- | --- | --- | --- |
| ACC-DIM-01 | RT-09 / AC-05 / F5 | Stub 模式分析 HTTP 200；run.status=completed；累计 success=14、failure=0；Stub/模型/提示词版本明确标注 | 配置 `max_papers_per_run=20` 成功；分析调用 HTTP 200、ok=true；run.status=completed、success_count=14、failure_count=0、low_confidence_count=1；is_stub=true、provider=stub、model=stub-deterministic、prompt_version=stub-heuristic-v1 | 通过 |
| ACC-DIM-02 | RT-09 / AC-05 | 14 条均有四维标签；标签属受控词表；verified 证据字段仅 title/abstract/keywords 且 quote 为原文子串 | 14 条、4 维齐全；标签均在受控词表；证据字段与引文子串核验全部通过；结构问题=[] | 通过 |
| ACC-DIM-03 | RT-09 / F5 | 四维标签与依据受控词表及原文关键词推导的预期一致；明显错误可识别 | 5 条不一致：`Mixed Methods…` 期望混合方法、实际问卷调查；`Experiment…Undergraduate` 期望本科生、实际研究生；`Case Study…` 期望案例研究、实际访谈研究；`访谈研究：教师…` 期望教师、实际研究生；`A Survey…Undergraduate` 期望本科生、实际研究生 | **不通过** |
| ACC-DIM-04 | AC-03 / F3 / PRD 3.2 | 缺摘要记录不虚构摘要；只用标题/关键词/元数据；**降低置信度** | `missing_abstract=true`、`abstract=""`、证据字段仅 title，均符合；但 `analysis_status=verified`，未降低置信度 | **不通过** |
| ACC-DIM-05 | RT-10 / AC-05 | 人工校正保存成功；changed=1、history_written=true；object=本科生、source=manual | HTTP 200；changed=1、history_written=true；object 标签=本科生、source=manual、evidence_status=manual | 通过 |
| ACC-DIM-06 | RT-10 / AC-13 | 修订历史保留旧标签与新标签 | history_count=1；历史记录同时包含旧 object“研究生”与校正后“本科生” | 通过 |

### 2.7 覆盖矩阵生成

| 用例编号 | 需求映射 | 预期结果 | 实际结果 | 是否通过 |
| --- | --- | --- | --- | --- |
| ACC-MAT-00 | RT-11 / AC-06 | 未标注时 72 组合、analyzed_total=0、unanalyzed_count=14、gap_count=72、计数和=0 | 全部符合：72 组合、0 已分析、14 未分析、72 空缺、计数和 0 | 通过 |
| ACC-MAT-01 | RT-11 / RT-12 / AC-06 | 标注后 72 组合；analyzed_total=14、unanalyzed=0、filtered=14；计数和=14；非空=10、gap_count=62；每格 count/paper_ids 与四维标注重建一致；空缺 paper_ids 为空 | 全部符合：72 组合、14 已分析、0 未分析、filtered=14、计数和=14、非空=10、gap_count=62、单元格不一致=[] | 通过 |
| ACC-MAT-02 | RT-11 / AC-06 | 切片与四维标注一致：写作反馈 filtered=5、访谈数据 filtered=3、联合 filtered=3；计数和/paper_ids 一致；非法筛选 400 invalid_filter | 写作反馈 5/5/5；访谈数据 3/3；联合 3/3；非法筛选 HTTP 400、code=invalid_filter | 通过 |
| ACC-MAT-03 | RT-10 / RT-12 / AC-06 | 人工校正后矩阵同步：问卷调查×本科生=1；矩阵每格与校正后标注一致；计数和=14、gap_count=62 | 问卷调查×本科生=1；计数和=14、非空=10、gap_count=62、单元格不一致=[]。复核判定为通过；脚本“4→3”基线口径说明见 2.10 | 通过（复核） |
| ACC-MAT-04 | RT-12 / AC-06 | 矩阵各格 paper_ids 与 dimensions 重建集合完全一致；analyzed_total=标注记录数 | 14 条标注；analyzed_total=14；不一致单元格=[] | 通过 |

### 2.8 结果汇总

| 领域 | 用例数 | 通过 | 不通过 |
| --- | --- | --- | --- |
| 环境与健康检查 | 2 | 2 | 0 |
| RIS 导入解析 | 7 | 7 | 0 |
| PDF 上传与解析 | 5 | 5 | 0 |
| 异常文件容错 | 5 | 5 | 0 |
| 文献信息提取（库） | 2 | 2 | 0 |
| 文献标注 | 6 | 4 | 2（ACC-DIM-03、ACC-DIM-04） |
| 覆盖矩阵 | 5 | 5（含 1 项复核） | 0 |
| **合计** | **32** | **30** | **2** |

> 原始自动化脚本对 ACC-MAT-03 的判定为 FAIL（29 通过 / 3 不通过），原因是脚本在人工校正之后才采集“校正前”基线，导致“4→3”期望无法成立；复核矩阵与校正后 dimensions 完全一致、问卷调查×本科生=1、无单元格不一致，故本报告按实质判定为通过。原始结果保留在 `acceptance-evidence.json`，未篡改。

### 2.9 补充核验：未实现或未验证项（不计入上述 32 项）

| 编号 | 需求映射 | 核验内容 | 实际结果 | 判定 |
| --- | --- | --- | --- | --- |
| SUP-01 | PRD 3.1 / AC-02 / AC-08 | PDF 正文段落、页码、全文存储与页码级证据 | 仅读取前 3 页文字用于元数据启发式提取，不保存全文，无页码/段落证据（`06-MVP/README.md` 已披露；2026-12-04 方案 A 将正文存储与页码证据列为非目标） | 未实现（需求缺口） |
| SUP-02 | AC-05 / PRD 4.4、非功能 2 | 真实 LLM 四维标注（真实 API 调用、模型版本、Token/费用） | 未配置真实 API Key/隐私同意；全部标注均为 Stub（is_stub=true），不是真实 AI；无法验证真实模型输出与证据质量 | BLOCKED（未验证） |
| SUP-03 | 05 §1.2 证据链 | 独立 Test 报告作为 Accept 输入 | `tests/report.md` 为 2026-12-04 外部改写内容，声称“满足验收要求”，但无独立 Test 证据，且当时候选缺口尚未实现；不能作为本轮验收依据 | 证据链缺失 |

### 2.10 测试口径与夹具说明

- **ACC-MAT-03 基线口径**：自动化脚本在人工 PATCH 之后才计算“校正前”单元格计数，故出现“问卷调查×研究生 3→3”；这不是矩阵缺陷。复核证据：PATCH 返回 object=本科生、history_written=true；矩阵中“问卷调查×本科生”=1，且全部单元格与校正后 dimensions 一致。
- **中文 PDF 文本编码**：中文 PDF 夹具由 `cupsfilter` 生成后写入中文元数据。pypdf 提取的正文中，部分汉字表现为康熙部首码位（如“⽣”“⼈”“⼯”），但标题/作者/年份/期刊元数据正确，摘要/关键词/DOI 均非空且可提取。该现象可能来自夹具字体映射，不宜单独判定为产品缺陷；真实中文 PDF 的文本保真度需另用授权样本复核。
- **默认分析上限**：默认 `max_papers_per_run=10`；14 篇项目直接分析会返回 400 `paper_limit_exceeded`，提示明确。本次为完成 14 篇标注，通过配置接口调至 20，属正常设置操作。
- **范围外**：候选研究缺口生成（M5）、报告导出、项目导入/导出、课堂示例模式、WOS 二期、浏览器 UI 自动化未纳入本次验收；项目 README 已说明这些能力尚未实现。

## 3. 全部问题清单

### ISSUE-01（高，功能/需求不符）：缺摘要文献未降低置信度

- 对应用例：ACC-DIM-04（失败）。
- 证据：文献《研究生学术发表中的问卷调查》`missing_abstract=true`、`abstract=""`；四维证据全部来自 title；`analysis_status=verified`，而需求要求缺摘要时“降低置信度”（PRD 3.2、01 F3、AC-03）。
- 影响：缺摘要文献的标注被系统当作与有摘要文献同等可信，用户复核时缺少应有的风险提示。
- 建议：在标注落库/运行统计时，对 `missing_abstract=true` 的文献强制将整体 `analysis_status` 上限设为 `low_confidence`（或至少降低每个仅由标题/关键词支撑的维度置信度），并补充回归用例。

### ISSUE-02（高，标注质量）：Stub 四维标签 5 条与原文语义不符

| 文献 | 期望 | 实际 | 可能原因 |
| --- | --- | --- | --- |
| A Survey of Academic Writing Support for Undergraduate Students | 本科生 | 研究生 | 规则按子串匹配，`undergraduate` 命中 `graduate` |
| Experiment on Revision Behavior of Undergraduate Students | 本科生 | 研究生 | 同上 |
| 访谈研究：教师对研究生写作反馈的认知 | 教师 | 研究生 | 对象规则中“研究生”优先于“教师”，且两者同时出现 |
| Case Study of Writing Feedback for Professional Practitioners | 案例研究 | 访谈研究 | 方法规则按关键词顺序命中摘要中的 `interview`，先于案例研究 |
| Mixed Methods Study of Graduate Students' Thesis Proposal Writing | 混合方法 | 问卷调查 | 摘要含 `survey`，问卷调查规则先于混合方法命中 |

- 对应用例：ACC-DIM-03（失败）。
- 影响：矩阵组合计数随错误标签偏移；部分证据引文与标签语义矛盾（例如引文含 `undergraduate` 却标为“研究生”）。Stub 已明确标注为“不是真实 AI”，用户可人工校正（ACC-DIM-05/06 通过），但默认结果质量不满足验收预期。
- 建议：英文对象匹配改用词边界；对同一文本命中多个候选标签时按显式优先级/得分排序（如“教师”“案例研究”“混合方法”优先于泛化的“研究生”“访谈”“问卷调查”）；为上述 5 条建立回归测试。

### ISSUE-03（中高，需求缺口）：PDF 正文段落与页码证据未实现

- 对应补充核验 SUP-01；PRD 3.1 要求解析“正文段落、页码”，AC-08 要求缺口可定位到 PDF 段落/页码。
- 现状：仅读取前 3 页文字用于标题/摘要/关键词启发式提取，不保存全文，无页码/段落级证据；`06-MVP/README.md` 已披露，2026-12-04 方案 A 将其列为非目标。
- 影响：当前 PDF 只能支撑元数据级证据，无法满足 PRD 的 PDF 证据粒度；这也是项目 README 所述“M5 候选缺口”尚未实现的前置缺口之一。
- 建议：要么按 PRD 实现全文/页码证据；要么在需求文档中正式收窄一期 PDF 证据范围并同步 AC-02/AC-08，避免验收口径不一致。

### ISSUE-04（高，BLOCKED）：真实 LLM 标注路径未验证

- 对应补充核验 SUP-02；AC-05 及 PRD“真实可用”原则要求真实 AI 调用，不以 Mock 交付。
- 现状：未配置真实 API Key/隐私同意；标注均为 Stub，`is_stub=true`、`model=stub-deterministic`，系统明确标注“不是真实 AI”。本次只验证了 Stub 功能链路，未验证真实模型输出稳定性、JSON 解析、证据绑定、Token/费用与隐私同意流程。
- 建议：由用户配置真实 OpenAI-compatible Key，完成隐私同意与真实小样本冒烟（记录模型、提示词版本、Token/费用、执行时间）；在此之前，AC-05 不能判定为“真实可用”。

### ISSUE-05（中，流程/证据链）：独立 Test 报告缺失或无效

- 对应补充核验 SUP-03；05 §1.2 要求 Test 报告 → Accept 清单 → 用户终裁，缺任一环视为未完成。
- 现状：`tests/report.md`（2026-12-04 00:07）为外部改写内容，声称“缺口识别主线流程正常、满足验收要求”，但没有独立 Test 的可复核证据；该结论与当前 MVP 未实现候选缺口生成的事实冲突。本次 Accept 由独立代理直接执行，但 Test 环节的证据链仍缺失。
- 建议：由独立 Test Agent 按 05 v0.3 重新执行并填写 `tests/report.md`，再由 Accept 复审；不要把本次报告或开发自测当作三权分立的完整闭环。

### ISSUE-06（低中，已知限制/残余风险）：PDF 启发式与中文文本保真度

- PDF 标题启发式在无 `/Title` 元数据时可能误取机构行（如 2026-12-05 记录的 N28 案例）；摘要仅从首页识别（如 W07 摘要位于第 2 页时被标记缺摘要）；扫描件无 OCR；这些限制已在 `06-MVP/README.md` 与 `dialog.md` 披露，本次未重新构造失败样本复现。
- 中文 PDF 夹具的正文提取出现康熙部首码位替代（如“⽣”“⼈”“⼯”），元数据字段正确；可能是夹具字体映射问题，但提示真实中文 PDF 的文本提取需用授权样本复核。
- 建议：补充真实中文 PDF 回归样本；标题启发式增加机构行/地址行惩罚；摘要识别扩展到前 3 页；将已知限制保留在交付说明中。

## 4. 整改建议（按优先级）

1. **P0**：修复缺摘要未降置信度（ISSUE-01），补回归测试。
2. **P0**：修复 Stub 标签优先级/英文词边界（ISSUE-02），用本次 5 条误标建立回归集；修复后重跑 ACC-DIM-03。
3. **P0**：完成真实 LLM 小样本冒烟（ISSUE-04），记录模型/提示词/Token/费用/同意。
4. **P1**：明确 PDF 正文/页码证据的范围（实现或正式收窄需求，ISSUE-03），并同步 PRD/01/05 验收口径。
5. **P1**：由独立 Test Agent 重新执行测试并填写 `tests/report.md`（ISSUE-05），补齐三权分立证据链。
6. **P2**：用真实中文 PDF 样本复核文本提取，改进标题/摘要启发式（ISSUE-06）。

## 5. 整体验收结论

### 结论：**不通过**

**判定依据**：本次六项功能共执行 32 项用例，30 项通过、2 项不通过（ACC-DIM-03、ACC-DIM-04）；另有 1 项需求缺口（PDF 正文/页码证据未实现）、1 项 BLOCKED（真实 LLM 未验证）、1 项流程缺口（独立 Test 报告缺失）。按 `05-测试与三权分立验证清单.md` §4.4，“任一核心项 FAIL → 退回 Dev 修复 → 升版本号 → Test 重测 → Accept 复审”；RT-09/AC-05 属核心 P0，故整体判定为**不通过**。RIS 导入、PDF 批量上传与元数据提取、异常文件容错、覆盖矩阵机制均通过；不通过集中在文献标注质量与缺摘要置信度。

**全部问题汇总**：

1. **ISSUE-01（高）**：缺摘要文献 `missing_abstract=true` 时仍为 `analysis_status=verified`，未按 PRD 3.2 降低置信度（ACC-DIM-04）。
2. **ISSUE-02（高）**：Stub 四维标注 5 条与原文语义不符——2 条 `undergraduate` 被标为“研究生”；“教师”被标为“研究生”；“案例研究”被标为“访谈研究”；“混合方法”被标为“问卷调查”（ACC-DIM-03）。
3. **ISSUE-03（中高）**：PDF 未实现正文段落、页码与全文证据；仅元数据+前 3 页文字，无法满足 PRD 3.1/AC-02/AC-08 的 PDF 证据粒度（SUP-01）。
4. **ISSUE-04（高，BLOCKED）**：真实 LLM 标注路径未验证；全部结果为 Stub，AC-05“真实可用”未证实（SUP-02）。
5. **ISSUE-05（中）**：`tests/report.md` 非独立 Test 产物，三权分立证据链缺失；本次 Accept 报告不能替代 Test 环节（SUP-03）。
6. **ISSUE-06（低中）**：PDF 标题/摘要启发式、扫描件无 OCR、中文 PDF 文本提取保真度等已知限制仍在；需真实样本复核。

> 本结论只是独立验收代理的建议；最终验收权归用户。建议按上表优先级修复后，升版本号并由独立 Test 重跑，再提交 Accept 复审。

---

**验收执行**：独立验收代理（未参与开发与测试）
**验收日期**：2026-12-06 03:08 CST
**证据文件**：`acceptance-evidence.json`（完整逐用例结果与 HTTP 日志）
