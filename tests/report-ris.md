# RIS 导入专项测试报告

- 报告版本：v0.1（2026-12-06）
- 报告路径：`tests/report-ris.md`
- 测试角色：独立 Test（当前会话；未参与本轮开发，未修改实现代码与验收标准）
- 被测代码基线：git HEAD `2bc28649ad73c49db8d6ba05dd06c4b0001aa779`；工作区实现代码无改动
- 测试范围：RIS 批量导入、字段解析、编码兼容（UTF-8 / BOM / GBK / GB18030）、去重、异常文件处理、缺摘要标记、中文无乱码
- 不在本轮范围：真实浏览器 UI 交互、超大 RIS（>10 MB）、单次 21 文件上限、性能 / 成本、PDF 导入回归、AI 四维抽取、覆盖矩阵、候选缺口、报告导出、WOS、E2E-01
- 总体结论：**可执行 API 用例 31 项全部 PASS，0 项 FAIL；169 条断言全部通过**。真实浏览器 UI 交互 1 项 **BLOCKED**（环境无自动化浏览器驱动，未伪造 PASS）；超大 RIS、文件数上限与性能未覆盖。本轮只证明 RIS 导入模块的服务端 / API 能力，**不等同于 AC-03 正式验收结论，也不等同于整个 MVP 通过**。

> 判定依据：`05-测试与三权分立验证清单.md` RIS-01（单文件解析 / 字段 / 编码）、RIS-02（批量 / 去重 / GBK / 异常）；`PRD.md` v0.5 AC-03 与 3.2 节。BLOCKED 不计入 PASS。

---

## 1. 测试环境与隔离

| 项目 | 值 |
| --- | --- |
| 执行时间 | 2026-12-06 11:19:58（最终一轮） |
| 系统 | macOS（Darwin 27.2.0），zsh |
| Python | 3.9.6 |
| 被测服务 | `python3 06-MVP/app.py --port 8897 --data-dir /tmp/litgap-ris-test-20261206/data2` |
| 服务地址 | `http://127.0.0.1:8897`（只绑定回环地址） |
| 服务版本 | `litgap-mvp` v0.2，`GET /api/health` → `{"ok": true, "database": "ok"}` |
| 隔离数据目录 | `/tmp/litgap-ris-test-20261206/data2`（服务日志显示真实路径 `/private/tmp/litgap-ris-test-20261206/data2`） |
| 测试项目 ID | P1 `1ac7cfdeef1944db9b45d614798154a4`；P2 `12e7acc0684743eca947f4fa13c70f1e`；P3 `02115ae2a4ef45f989e6e728a26733e4`；P4 `7e5afb0ed634421d83f61066b8dad223` |
| 请求方式 | `multipart/form-data`，字段名 `files`，地址 `/api/projects/{id}/ris`，与前端 `uploadFiles()` 发出的请求结构一致 |
| 真实浏览器 | 当前环境仅有 Safari，无 Chromium / Firefox / Edge / Playwright；真实浏览器上传交互 BLOCKED |

### 1.1 被测代码 SHA-256（测试前后一致）

```text
d82cb25a8008d1a25ea83220abe19c3a1b82505411d7d8bef6e78424c4823357  06-MVP/app.py
624aefef507e0a2e2dbbeac31e9fdf34d6fd360152827761c1f6fe77ebf8c294  06-MVP/ris_parser.py
a342255555f87c6aaaae3da1d1681f97278061493a978bf18555ccc345316832  06-MVP/storage.py
f5c60864a5eeb58a7c12a6c4eb3045164bfbf955c6edfb3953f5e311d9970ea9  06-MVP/static/app.js
dccafd47c0d2f2fa5dbd8b4c91b9bc28943485a58c088cead81a868e9b0e1965  06-MVP/static/index.html
```

### 1.2 隔离证明

- 服务日志明确显示数据目录为 `/private/tmp/litgap-ris-test-20261206/data2`；隔离库文件为 `litgap.sqlite3`。
- `06-MVP/data/litgap.sqlite3` 测试前后 SHA-256 均为 `5d13a9b7d649e1fb2d6916ecde721aec5fb52c5a5e25551097bba977b3828efc`，未被修改。
- `06-MVP/data/llm_secrets.json` 测试前后 SHA-256 均为 `154c72afb3a06dcf50aaef86497542e7ea5baf71d47182a88a8d8cbba7d83ce8`，未被修改。
- 默认端口 8765 全程无监听；测试只使用 8897，测试结束后已停止服务，8897 无残留监听。
- 未执行 `git push`、未提交；未修改 `06-MVP/` 下任何实现代码；未修改验收标准。

### 1.3 测试过程说明

- 首轮执行时，测试脚本自身误把文献列表接口的 `total`（项目总数）当作筛选后数量，并按集合类型直接写证据 JSON，导致脚本报错；这是**测试脚本缺陷，不是产品缺陷**。修正断言与序列化后，在全新的 `/tmp/litgap-ris-test-20261206/data2` 上完整重跑，本报告只采用重跑后的证据，实现代码未改动。

---

## 2. 测试数据

全部为本次自编合成 RIS / 文本文件，不含第三方全文；共 27 个文件、7,034 B。完整清单与 SHA-256 见 `/tmp/litgap-ris-test-20261206/evidence/fixtures-manifest.json`。

### 2.1 字段解析样本（RIS-01）

| 文件 | 大小 | SHA-256（前 12 位） | 用途 |
| --- | ---: | --- | --- |
| `ris01_utf8.ris` | 2376 B | `92539bdfcc29` | UTF-8、CRLF、10 条记录；中英文、多行摘要、TI/T1、AU/A1、PY/Y1、JO/JF/T2、KW、DO、1 条缺摘要、1 条无 DOI |

### 2.2 编码样本（RIS-02）

| 文件 | 大小 | SHA-256（前 12 位） | 用途 |
| --- | ---: | --- | --- |
| `gbk.ris` | 172 B | `7e39f3f87c53` | GBK 编码中文记录；字节序列不是合法 UTF-8 |
| `gb18030_ext.ris` | 186 B | `89d2b1a99550` | GB18030 四字节区字符 `𠀀`；验证 GB18030 扩展 |
| `utf8_bom.ris` | 168 B | `ce924173f6b1` | UTF-8 带 BOM；验证 BOM 不进入标题 |
| `utf16_le.ris` | 272 B | `1b8eba53b58a` | UTF-16 LE（带 BOM）；预期明确拒绝 |
| `binary.ris` | 38 B | `32b61617ab80` | 含二进制空字节；预期明确拒绝 |
| `empty.ris` | 0 B | `e3b0c44298fc` | 空文件；预期明确拒绝 |
| `invalid_encoding.ris` | 4 B | `ad95131bc0b7` | UTF-8 与 GB18030 均非法的字节；预期明确拒绝 |

### 2.3 去重样本（RIS-02 / AC-03）

| 文件 | 大小 | SHA-256（前 12 位） | 用途 |
| --- | ---: | --- | --- |
| `seed.ris` | 379 B | `12319e3fcd1e` | 种子：1 条有 DOI，1 条无 DOI |
| `dup_doi_variant.ris` | 239 B | `f995adc076f0` | DOI 大小写 / URL 前缀 / 尾点变体 |
| `dup_title_year_variant.ris` | 177 B | `c8a076420b3e` | 标题大小写 / 标点 / 空白变体，同年份，无 DOI |
| `same_title_diff_year.ris` | 184 B | `287a656a31d9` | 同标题不同年份；不应误判重复 |
| `same_title_diff_doi.ris` | 228 B | `4ed32b2ecf1e` | 同标题同年份不同 DOI；不应误判重复 |
| `within_batch_dup.ris` | 397 B | `f960c65cd3bd` | 同一文件内两条记录 DOI 重复 |
| `cross_a.ris` | 176 B | `748c923078b9` | 同一请求第一份文件 |
| `cross_b.ris` | 196 B | `aebadbbe5d0c` | 同一请求第二份文件，DOI 与第一份相同 |
| `dup_title_year_of_doi_record.ris` | 188 B | `2ffc2e8be6be` | 无 DOI，但标题+年份匹配已有 DOI 记录 |
| `dup_title_year_of_nodoi_record_with_doi.ris` | 216 B | `3cc296105dad` | 有 DOI，但标题+年份匹配已有无 DOI 记录 |
| `dup_fullwidth_title.ris` | 207 B | `cdc952cf155b` | 全角标题 NFKC 归一化后与种子相同 |

### 2.4 异常与批量样本（RIS-02）

| 文件 | 大小 | SHA-256（前 12 位） | 用途 |
| --- | ---: | --- | --- |
| `no_valid_records.ris` | 42 B | `91979abd7d4c` | 纯文本，无 RIS 记录 |
| `ty_only.ris` | 18 B | `fe41899954fc` | 仅 TY/ER，无任何可存储字段 |
| `no_title.ris` | 82 B | `ca0c8ebc5c3e` | 有作者/年份/摘要但无标题 |
| `missing_er.ris` | 88 B | `bc6894984aea` | 文件末尾记录缺 ER |
| `mixed_records.ris` | 392 B | `27c4e529abe0` | 3 条记录中第 2 条无标题 |
| `batch_valid_a.ris` | 317 B | `4f76b341c2ca` | 批量中的有效文件（2 条） |
| `batch_valid_b.ris` | 154 B | `da3ee9062d03` | 批量中的有效文件（1 条） |
| `wrong_ext.txt` | 138 B | `205a2777f722` | 内容为有效 RIS，但扩展名不是 `.ris` / `.pdf` |

---

## 3. 测试方法

1. **HTTP 集成测试**：以 `multipart/form-data`、字段名 `files`，向 `/api/projects/{id}/ris` 上传单文件 / 多文件；该请求与前端 `uploadFiles()` 发出的请求结构一致，覆盖“文件选择 / 拖拽落区最终触发的上传链路”在服务端的完整行为。
2. **响应断言**：核对 HTTP 状态、逐文件 `format / encoding / records / imported / duplicates / invalid / warnings / errors / accepted`、批量 `totals`。
3. **入库断言**：通过 `GET /api/projects/{id}/papers` 与 `?filter=missing_abstract` / `?filter=with_doi` 核对标题、作者、年份、期刊、摘要、关键词、DOI、`missing_abstract`、`source_type`、`source_filename` 与计数。
4. **隔离与回归**：测试前后对实现代码与 `06-MVP/data` 两个文件做 SHA-256 比对；服务健康检查贯穿异常用例。
5. **前端接线静态核验**：读取 `06-MVP/static/index.html` 与 `06-MVP/static/app.js`，核对 RIS 选择器 / 拖拽落区 / 批量上传 / 逐文件错误展示；`node --check` 检查 `app.js` 语法。该静态核验不等同于真实浏览器交互通过。

---

## 4. 结果汇总

### 4.1 单文件字段解析（RIS-01）

| 用例 | 测试项 | 对应标准 | 结果 |
| --- | --- | --- | --- |
| RIS-T01 | 单文件 10 条 UTF-8 RIS 导入响应 | RIS-01 | PASS |
| RIS-T02 | 文献库入库计数、缺摘要与 DOI 统计 | RIS-01 / AC-03 | PASS |
| RIS-T03 | 标题字段映射与 TI/T1 优先级 | RIS-01 | PASS |
| RIS-T04 | 作者字段映射（AU/A1、去重） | RIS-01 | PASS |
| RIS-T05 | 年份与期刊映射（PY/Y1、JO/JF/T2） | RIS-01 | PASS |
| RIS-T06 | 摘要映射（多行续行、未知标签行） | RIS-01 | PASS |
| RIS-T07 | 关键词映射（`;` / `；` 分隔、去重） | RIS-01 | PASS |
| RIS-T08 | DOI 归一化（前缀、大小写、尾点） | RIS-01 | PASS |
| RIS-T09 | 缺摘要标记与筛选 | RIS-01 / AC-03 | PASS |
| RIS-T10 | 中文 UTF-8 字段无乱码 | RIS-01 | PASS |

### 4.2 编码兼容（RIS-02）

| 用例 | 测试项 | 对应标准 | 结果 |
| --- | --- | --- | --- |
| RIS-T11 | 编码矩阵批量：GBK / GB18030 / BOM / UTF-16 / 空 / 二进制 / 非法编码 | RIS-02 | PASS |
| RIS-T12 | GBK / GB18030 / BOM 入库字段无乱码 | RIS-02 / AC-03 | PASS |

### 4.3 去重（RIS-02 / AC-03）

| 用例 | 测试项 | 对应标准 | 结果 |
| --- | --- | --- | --- |
| RIS-T13 | 去重种子：2 条记录入库 | RIS-02 | PASS |
| RIS-T14 | DOI 去重：大小写 / URL 前缀 / 尾点变体 | RIS-02 / AC-03 | PASS |
| RIS-T15 | 标题+年份去重：大小写 / 标点 / 空白变体 | RIS-02 / AC-03 | PASS |
| RIS-T16 | 同标题不同年份不误判为重复 | RIS-02 | PASS |
| RIS-T17 | 同标题同年份不同 DOI 不误判为重复 | RIS-02 | PASS |
| RIS-T18 | 同文件内 DOI 重复：第二条计重复 | RIS-02 | PASS |
| RIS-T19 | 同请求跨文件 DOI 重复：第二文件计重复 | RIS-02 | PASS |
| RIS-T20 | 无 DOI 记录与已有 DOI 记录标题+年份匹配去重 | RIS-02 | PASS |
| RIS-T21 | 带 DOI 记录与已有无 DOI 记录标题+年份匹配去重 | RIS-02 | PASS |
| RIS-T22 | 全角标题 NFKC 归一化去重 | RIS-02 | PASS |
| RIS-T23 | 去重后库计数与条目集合一致 | RIS-02 / AC-03 | PASS |

### 4.4 批量与异常文件（RIS-02）

| 用例 | 测试项 | 对应标准 | 结果 |
| --- | --- | --- | --- |
| RIS-T24 | 批量混合：2 有效 + 3 异常，逐文件报告不整体失败 | RIS-02 | PASS |
| RIS-T25 | 无有效 RIS 记录文件拒绝 | RIS-02 | PASS |
| RIS-T26 | 仅 TY/ER 无字段文件拒绝 | RIS-02 | PASS |
| RIS-T27 | 无标题记录逐条跳过并定位 | RIS-02 | PASS |
| RIS-T28 | 缺 ER 结束标记容错并警告 | RIS-02 | PASS |
| RIS-T29 | 单文件部分无效：有效记录入库、无效记录定位 | RIS-02 | PASS |
| RIS-T30 | 异常用例后服务健康 | RIS-02 | PASS |
| RIS-T31 | 实现代码与默认数据目录未被测试修改 | 隔离要求 | PASS |

**统计：31 项中 PASS 31、FAIL 0；169 条断言全部 PASS。** 另有前端接线静态核验 1 项通过（不计入 31 项），真实浏览器 UI 交互 1 项 BLOCKED（不计入 PASS）。

---

## 5. 逐项证据

### 5.1 RIS-01 单文件 10 条 UTF-8 解析

**RIS-T01 导入响应 — PASS**

上传 `ris01_utf8.ris` → HTTP 200：

```json
{
  "ok": true,
  "files": [{
    "filename": "ris01_utf8.ris",
    "format": "RIS",
    "encoding": "UTF-8",
    "records": 10,
    "imported": 10,
    "duplicates": 0,
    "invalid": 0,
    "warnings": [],
    "errors": [],
    "accepted": true
  }],
  "totals": {
    "files": 1, "accepted_files": 1, "records": 10,
    "imported": 10, "duplicates": 0, "invalid": 0
  }
}
```

**RIS-T02 入库计数 — PASS**

`GET /api/projects/{P1}/papers`：`total=10`、`missing_abstract=1`、`with_doi=9`、`filtered_total=10`；10 条记录 `source_type` 均为 `RIS`，`source_filename` 均为 `ris01_utf8.ris`。

| # | 标题 | 作者 | 年份 | 期刊 | DOI | 缺摘要 |
| ---: | --- | --- | --- | --- | --- | --- |
| 1 | Mapping Research Gaps in Academic Writing Support | Alice Zhang, Bob Li, Chen Wu | 2023 | Journal of Academic Writing | `10.1000/ris.2023.001` | 否 |
| 2 | T1 Alias Record on Peer Review | Dana Lee, Evan Park | 2021 | Review Studies | `10.1000/ris.2023.002` | 否 |
| 3 | 中文文献的文献缺口识别研究 | 张三, 李四 | 2022 | 中国科技期刊研究 | `10.1000/ris.2023.003` | 否 |
| 4 | AI-Assisted Literature Synthesis | Farah Khan | 2023 | Digital Scholarship | `10.1000/ris.2023.004` | 否 |
| 5 | A Survey of Deduplication Methods | Grace Ho | 2020 | Information Processing Letters | （空） | 否 |
| 6 | Primary Title Wins | Henry Ito | 2020 | Test Journal | `10.1000/ris.2023.006` | 否 |
| 7 | Author Deduplication Case | Carol Wang, Dan Li | 2020 | Author Journal | `10.1000/ris.2023.007` | 否 |
| 8 | Journal Fallback Record | Ivy Ma | 2019 | Fallback Journal | `10.1000/ris.2023.008` | 否 |
| 9 | Keyword and DOI Normalization | Jack Ni | 2023 | Normalization Journal | `10.1000/ris.2023.009` | 否 |
| 10 | Record Without Abstract | Kim Oh | 2022 | Missing Abstract Journal | `10.1000/ris.2023.010` | **是** |

**RIS-T03 至 RIS-T10 字段级断言 — PASS**

- **标题（T03）**：`TI` 与 `T1` 同时存在时取 `TI`（实际标题 `Primary Title Wins`，`Secondary Title Ignored` 未入库）；仅 `T1` 的记录正常映射。
- **作者（T04）**：`AU` / `A1` 合并；`AU Carol Wang` 与 `A1 carol wang` 大小写去重，实际 `["Carol Wang", "Dan Li"]`。
- **年份 / 期刊（T05）**：`PY 2023 → 2023`；`Y1 2021/05/01 → 2021`；`Y1 2019 → 2019`；`JO`、`T2`、`JF` 三种期刊标签均正确。
- **摘要（T06）**：多行 `AB` 续行以空格拼接；伪标签行 `AI - assisted tools...` 未被误判为新字段，完整并入摘要；中文摘要正常；缺摘要记录摘要为空。
- **关键词（T07）**：半角 `;` 与全角 `；` 均能拆分；重复关键词去重；实际 `["research gap", "literature review", "academic writing"]`、`["文献缺口", "学术写作"]`、`["keyword one", "keyword two"]`。
- **DOI（T08）**：`https://doi.org/10.1000/RIS.2023.001.` → `10.1000/ris.2023.001`；`doi: 10.1000/RIS.2023.002` → `10.1000/ris.2023.002`；`DOI:10.1000/RIS.2023.009` → `10.1000/ris.2023.009`；无 DOI 记录保持空字符串。
- **缺摘要（T09）**：记录 10 `missing_abstract=true`，其余为 `false`；`?filter=missing_abstract` 的 `filtered_total=1` 且仅返回该记录；`?filter=with_doi` 的 `filtered_total=9`。
- **中文无乱码（T10）**：中文标题、作者、期刊、摘要、关键词与原文一致；全库 JSON 中未出现替换字符 `�`。

### 5.2 RIS-02 编码矩阵

**RIS-T11 编码识别与异常 — PASS**

单次请求批量上传 7 个文件，逐文件报告互不影响：

| 文件 | 识别编码 | records | imported | 结果 / 错误 |
| --- | --- | ---: | ---: | --- |
| `gbk.ris` | `GB18030/GBK` | 1 | 1 | PASS，中文正常 |
| `gb18030_ext.ris` | `GB18030/GBK` | 1 | 1 | PASS，四字节区字符 `𠀀` 正常 |
| `utf8_bom.ris` | `UTF-8` | 1 | 1 | PASS，BOM 未进入标题 |
| `utf16_le.ris` | — | 0 | 0 | 拒绝：`暂不支持 UTF-16 编码；请导出为 UTF-8 或 GBK/GB18030。` |
| `binary.ris` | — | 0 | 0 | 拒绝：`文件包含二进制空字节，不是可识别的文本 RIS 文件。` |
| `empty.ris` | — | 0 | 0 | 拒绝：`文件为空，未找到可解析的 RIS 内容。` |
| `invalid_encoding.ris` | — | 0 | 0 | 拒绝：`无法识别文件编码。请将 RIS 转为 UTF-8 或 GBK/GB18030 后重试。` |

`totals`：`files=7`、`accepted_files=3`、`records=3`、`imported=3`、`duplicates=0`、`invalid=0`。

**RIS-T12 编码入库字段 — PASS**

P2 库共 3 条记录，字段与原文一致：

| 标题 | 作者 | 期刊 | 关键词 | DOI |
| --- | --- | --- | --- | --- |
| GBK编码的中文文献 | 王五 | 中文期刊 | 编码, 中文 | `10.1000/gbk.2018.001` |
| GB18030扩展字符𠀀测试 | 赵六 | 扩展字符期刊 | 扩展字符, GB18030 | `10.1000/gb18030.2017.001` |
| 带BOM的UTF-8文献 | 孙七 | BOM期刊 | BOM, 编码 | `10.1000/bom.2016.001` |

全库 JSON 中未出现替换字符 `�`；BOM 文件标题首字符不是 `﻿`。

### 5.3 RIS-02 去重

**RIS-T13 至 RIS-T23 — PASS**

种子库 2 条（1 条有 DOI，1 条无 DOI）。逐场景结果：

| 用例 | 输入 | records | imported | duplicates | 操作后库计数 |
| --- | --- | ---: | ---: | ---: | ---: |
| T13 | `seed.ris` | 2 | 2 | 0 | 2 |
| T14 | DOI 大小写 / URL 前缀 / 尾点变体 | 1 | 0 | 1 | 2 |
| T15 | 标题+年份大小写 / 标点 / 空白变体 | 1 | 0 | 1 | 2 |
| T16 | 同标题不同年份 | 1 | 1 | 0 | 3 |
| T17 | 同标题同年份不同 DOI | 1 | 1 | 0 | 4 |
| T18 | 同一文件内两条同 DOI | 2 | 1 | 1 | 5 |
| T19 | 同一请求两个文件同 DOI | 2 | 1 | 1 | 6 |
| T20 | 无 DOI，但标题+年份匹配已有 DOI 记录 | 1 | 0 | 1 | 6 |
| T21 | 有 DOI，但标题+年份匹配已有无 DOI 记录 | 1 | 0 | 1 | 6 |
| T22 | 全角标题 NFKC 归一化后匹配 | 1 | 0 | 1 | 6 |

T19 的逐文件报告：`cross_a.ris` `imported=1, duplicates=0`；`cross_b.ris` `imported=0, duplicates=1`，证明同一请求内后一份文件的重复可被识别。

**RIS-T23 最终库 — PASS**

最终 6 条，集合精确匹配：

```text
Deduplication Seed Paper        | 10.1000/dedup.seed.001  | 2024
Deduplication Seed Paper        | 10.1000/dedup.seed.999  | 2024
Title Year Seed Study           | （空）                   | 2022
Title Year Seed Study           | （空）                   | 2023
Within Batch First              | 10.1000/dedup.batch.001 | 2024
Cross File First                | 10.1000/dedup.cross.001 | 2024
```

以下重复项均未入库：`A Completely Different Title`、`Within Batch Second`、`Cross File Second`、全角标题 `Ｄｅｄｕｐｌｉｃａｔｉｏｎ　Ｓｅｅｄ　Ｐａｐｅｒ`。

### 5.4 RIS-02 批量与异常文件

**RIS-T24 批量混合 — PASS**

一次上传 5 个文件：`batch_valid_a.ris`（2 条）、`batch_valid_b.ris`（1 条）、`empty.ris`、`binary.ris`、`wrong_ext.txt`。

- HTTP 200，未整体失败；5 个文件均有逐文件报告。
- `totals`：`files=5`、`accepted_files=2`、`records=3`、`imported=3`、`duplicates=0`、`invalid=0`。
- 两个有效文件正常入库（库计数 3）；`empty.ris` 报「文件为空」；`binary.ris` 报「二进制空字节」；`wrong_ext.txt` 报 `仅支持 .ris 与 .pdf 文件；该文件未处理。`
- 异常文件未阻塞其余文件。

**RIS-T25 至 RIS-T29 异常文件 — PASS**

| 用例 | 文件 | 响应关键字段 | 错误 / 警告 |
| --- | --- | --- | --- |
| T25 | `no_valid_records.ris` | `accepted` 缺失、records 0、imported 0 | `未找到有效 RIS 记录；请检查文件是否包含 TY/ER 标签。` |
| T26 | `ty_only.ris` | `accepted` 缺失、records 0、imported 0 | 同上 |
| T27 | `no_title.ris` | `accepted=true`、records 1、invalid 1、imported 0 | `第 1 条记录缺少标题，已跳过（未导入无标题文献）。` |
| T28 | `missing_er.ris` | `accepted=true`、records 1、imported 1 | 警告：`有 1 条记录缺少 ER 结束标记，已按文件/下一条记录边界结束。` |
| T29 | `mixed_records.ris` | `accepted=true`、records 3、invalid 1、imported 2 | `第 2 条记录缺少标题，已跳过（未导入无标题文献）。` |

T27 / T29 未导入无标题记录，库计数保持预期；T28 正常导入缺 ER 记录；T29 的 `Mixed Valid One`、`Mixed Valid Two` 均入库。

**RIS-T30 异常后服务健康 — PASS**

全部异常用例结束后 `GET /api/health` → HTTP 200：`{"ok": true, "service": "litgap-mvp", "version": "0.2", "database": "ok"}`；服务无崩溃、无 Python Traceback。

**RIS-T31 隔离与代码未改 — PASS**

测试前后实现代码 5 个文件 SHA-256 完全一致（见 1.1）；`06-MVP/data/litgap.sqlite3` 与 `llm_secrets.json` 哈希完全一致（见 1.2）；隔离库仅位于 `/tmp/litgap-ris-test-20261206/data2`。

### 5.5 前端接线静态核验（不计入 31 项 API 用例）

- `06-MVP/static/index.html:193`：文件选择器 `accept=".ris,.pdf"` 且带 `multiple`，支持多选 RIS。
- `06-MVP/static/index.html:185`：存在 `id="risDropzone"` 拖拽落区。
- `06-MVP/static/app.js:798`：`uploadFiles(fileList)` 接收文件列表；`:827-828` 使用 `FormData`、字段名 `files`；`:833` POST 到 `/api/projects/{id}/ris`。
- `06-MVP/static/app.js:736-790`：`renderImportSummary()` 逐文件展示 `warnings` / `errors` 与汇总。
- `06-MVP/static/app.js:1006-1039`：文件选择、`drop`、`dragenter/dragover/dragleave/dragend` 事件接线完整；`drop` 调用 `uploadFiles(event.dataTransfer.files)`。
- `node --check 06-MVP/static/app.js` 通过。

> 该核验只证明前端接线的代码路径存在且语法正确，**不等于真实浏览器上传 / 拖拽通过**。

---

## 6. 缺陷、阻塞与观察

### 6.1 阻塞

| 编号 | 用例 | 描述 | 影响 |
| --- | --- | --- | --- |
| BLOCK-01 | 真实浏览器 RIS 上传 / 拖拽（UI E2E） | 当前环境仅有 Safari，无 Chromium / Firefox / Edge / Playwright 等可自动化桌面浏览器驱动；无法在会话内可靠执行真实上传 / 拖拽并观察 UI | UI 层真实交互未验证；本报告不宣称 RIS 导入 E2E 全链路通过 |

### 6.2 功能缺陷

本轮 31 个可执行 API 用例全部 PASS，未发现导致记录数错误、字段错乱、乱码、去重错误、数据丢失、服务崩溃或整体导入失败的功能缺陷。

### 6.3 实现观察（不作为本轮 FAIL）

1. **`accepted` 与 `invalid` 的语义**：`no_title.ris` 解析成功但所有记录均无标题，逐文件报告为 `accepted=true`、`records=1`、`invalid=1`、`imported=0`，同时给出「第 1 条记录缺少标题」的错误。`totals.invalid` 只统计无标题记录，不统计解析失败文件；解析失败文件通过 `accepted_files` 与逐文件 `errors` 体现。指标可读性可后续优化，但不影响本轮标准判定。
2. **筛选接口计数口径**：`GET /papers?filter=...` 的 `total` 是项目文献总数，`filtered_total` 才是筛选后的数量；`missing_abstract` / `with_doi` 为全库统计。本轮据此核对缺摘要标记，行为与实现一致。
3. **GB18030 回退范围较宽**：仅当 UTF-8 与 GB18030 都解码失败时才报「无法识别文件编码」；已用 4 个 `0xFF` 字节验证该分支可达。符合「无法识别时明确报错，不静默乱码」的要求。
4. **未覆盖项**：超大 RIS（>10 MB）、单次 21 文件上限、真实浏览器 UI、性能 / 成本未在本轮执行；缺 ER 用例只覆盖文件末尾缺 ER，文件中段缺 ER 未单独设用例。

---

## 7. 验收映射与结论

| 验收标准 | 本轮证据 | 判定 |
| --- | --- | --- |
| RIS-01 单文件解析 / 字段 / 编码 | RIS-T01–T10、T12：10 条记录、全字段映射、缺摘要标记、中文 / GBK / GB18030 / BOM 无乱码 | **PASS（API 层）** |
| RIS-02 批量 / 去重 / GBK / 异常 | RIS-T11、T13–T29：编码矩阵、11 个去重场景、批量混合、8 类异常文件、服务健康 | **PASS（API 层）** |
| AC-03 RIS 导入 / 字段 / 编码 / 去重 / 缺摘要 | 上述 RIS-01 / RIS-02 证据 | 服务端 / API 能力有证据支持；**Test 不作最终验收判定**，需 Accept 对照 PRD 逐条判定并由用户终裁 |
| AC-02 PDF 导入 | 本轮未测 | N/A（见 `tests/report.md` v0.2；本轮不重复判定） |
| AC-04 文献库 CRUD / 搜索 / 去重 | 本轮只覆盖去重与列表 / 筛选，未覆盖编辑 / 删除 / 搜索全集 | 部分覆盖，不宣称全量 PASS |

**本轮结论：RIS 导入模块的可执行 API 用例 31/31 PASS，0 FAIL；前端接线静态核验通过；真实浏览器 UI 交互 BLOCKED，未伪造 PASS。由于 UI E2E 未执行且超大 RIS / 文件数上限未覆盖，本轮不宣称 AC-03 全量通过，也不宣称整个 MVP 通过；正式验收仍由 Accept 与用户终裁。**

---

## 8. 证据留存

| 证据 | 路径 |
| --- | --- |
| 本报告 | `tests/report-ris.md` |
| 结构化测试结果（31 用例 / 169 断言 / 原始响应） | `/tmp/litgap-ris-test-20261206/evidence/test-results.json` |
| 测试数据清单与 SHA-256 | `/tmp/litgap-ris-test-20261206/evidence/fixtures-manifest.json` |
| 前端接线静态核验输出 | `/tmp/litgap-ris-test-20261206/evidence/static-frontend-check.txt` |
| 服务日志 | `/tmp/litgap-ris-test-20261206/server2.log` |
| 测试数据 | `/tmp/litgap-ris-test-20261206/fixtures/` |
| 生成脚本 / 执行脚本 | `/tmp/litgap-ris-test-20261206/generate_fixtures.py`、`/tmp/litgap-ris-test-20261206/run_tests.py` |
| 执行输出 | `/tmp/litgap-ris-test-20261206/runner-output.txt` |
| 首轮未采用日志 | `/tmp/litgap-ris-test-20261206/server.log` |

复跑命令（项目根目录）：

```bash
python3 06-MVP/app.py --port 8897 --data-dir /tmp/litgap-ris-test-20261206/data2
python3 /tmp/litgap-ris-test-20261206/generate_fixtures.py
python3 /tmp/litgap-ris-test-20261206/run_tests.py
```

> `/tmp` 内容可能被系统清理；本报告已内嵌关键证据。测试脚本与临时数据不属于项目实现代码，未写入项目目录。

---

## 9. 后续建议

1. 在具备 Chromium / Playwright 或可手动受控桌面的环境补测真实浏览器 RIS 多选 / 拖拽上传，并保留截图或录屏；未补测前，UI 层保持未验证。
2. 如需把 RIS-02 判定为完整 PASS，补测 >10 MB 单文件与 21 文件上限的请求级限制（预期 413 / 400 与前端提示）。
3. 如需验证文献库全量能力（AC-04），另起测试轮次覆盖编辑、删除、搜索与筛选组合。
4. 本报告为 RIS 导入专项独立 Test 结果，不等同于 Accept 验收结论；正式验收仍需 Accept 对照 PRD 逐条判定并由用户终裁。
