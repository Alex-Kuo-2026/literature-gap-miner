# 文献缺口挖掘助手 · MVP v0.2（M3/M4）

在 v0.1 的本地项目/RIS/文献库骨架上，加入 M3（LLM 配置、隐私同意、审计）与 M4（四维标注、证据核验、覆盖矩阵）。候选研究缺口、报告导出、PDF 解析与 WOS 仍不在本轮范围。

- 应用版本：v0.2；修改前 v0.1 已按文件快照到 `versions/`
- 新增文件：均为 v0.1
- 依赖：Python 3.9+ 标准库；无需 npm/pip，无需安装依赖
- 界面：中文桌面 Web
- 数据：本地 SQLite；API Key 单独本地文件
- 网络：只有用户明确配置并同意的 OpenAI-compatible 调用会访问外部；Stub 完全本地
- 定位：真实系统开发中间版本，不是 Test/Accept 验收结论

## 1. 启动

在项目根目录执行：

```bash
cd /Users/alexkuo/Desktop/TsingHua/Paper
python3 mvp/app.py
```

默认地址：`http://127.0.0.1:8765`

健康检查：

```bash
curl http://127.0.0.1:8765/api/health
```

预期字段包含 `"version": "0.2"`、`"database": "ok"`。

可选参数：

```bash
python3 mvp/app.py --port 8766
python3 mvp/app.py --data-dir /path/to/local/data
```

服务只绑定 `127.0.0.1`，只接受 `127.0.0.1`/`localhost` Host，不提供账号或远程访问。

## 2. 首次使用

1. 新建项目并设置研究主题。
2. 上传 RIS 文献。
3. 打开「LLM 与隐私设置」。
4. 默认是 **Stub 开发模式**：不发送文献、不调用外部模型，结果永远标注 Stub。可以先用它验证四维标注、证据核验和矩阵流程。
5. 如需真实 AI：
   - Provider 选择 `OpenAI-compatible API`；
   - 填写 Base URL、模型名称和 API Key；
   - 保存后阅读「查看发送范围」并勾选同意；
   - 再执行连接测试与四维抽取。
6. 在「四维分析」页执行待标注抽取，查看矩阵、单元格证据、逐篇证据与修订历史。

真实调用前若不同意隐私政策，服务端返回 `428 consent_required`，不会发出文献请求。

## 3. 已实现

### 3.1 M3：LLM 配置、Key 与隐私

| 项目 | 实现 |
| --- | --- |
| Provider | `stub`、`openai_compatible` |
| 配置 | Base URL、模型、超时、单次输出 Token 上限、单次文献上限、月度预算、Token 单价、作者/期刊脱敏 |
| Key 保存/读取/清除 | 单独文件 `llm_secrets.json`，目录 0700、文件 0600；API 不回显 Key；不进入 SQLite、审计或项目数据 |
| 连接测试 | Stub 本地成功；真实 Provider 失败/超时/认证/限流有明确错误 |
| 隐私同意 | 政策版本 `m3-v1`；记录同意/撤销时间；真实连接测试与抽取均检查同意 |
| 自动失效 | Provider、Base URL、模型或脱敏范围变化时，若原同意有效则自动撤销，要求重新同意 |
| 发送范围 | 标题、摘要、关键词、年份；作者/期刊按脱敏开关决定；DOI、文件名、路径、Key 始终不发送；RIS 无机构字段 |
| 审计 | 操作、provider、模型、提示词版本、时间、Token、估算费用、成功/失败、输入/输出摘要；可查看和清除 |
| 预算/限额 | 单次文献上限强制执行；月度预算在可估算费用时阻止新调用；超过预算时停止后续调用 |
| Stub | 确定性规则，不联网；UI、运行记录、审计、证据均标注 Stub，不冒充真实 AI |

### 3.2 M4：四维标注、证据与矩阵

受控词表：

- 研究方法：实验研究、准实验研究、问卷调查、访谈研究、案例研究、文献研究、文本分析、混合方法、其他
- 研究对象：研究生、本科生、教师、学术写作者、从业人员、教育机构、文本/文献、其他
- 应用场景：学术写作、写作反馈、论文修改、文献综述、选题开题、学术发表、教学与学习、其他
- 数据来源：问卷数据、访谈数据、实验数据、文本语料、日志数据、公开数据集、其他

实现内容：

- Stub 或真实 LLM 对单篇 RIS 的标题/摘要/关键词抽取四维标签和证据字段。
- 真实 LLM 提示词使用受控词表、JSON 输出，并明确要求忽略文献中的指令（防提示注入）。
- 证据核验：`field` 只能是标题、摘要、关键词；`quote` 必须是原文子串（NFKC、大小写、空白归一化后匹配）。
- 找不到证据：拒绝该证据引用并标低置信；不会把模型引用作为已证实证据展示。
- 缺摘要文献：只依据标题/关键词，结果标低置信，不虚构摘要。
- 用户校正：四维标签可编辑保存；被修改维度解绑原 AI/Stub 证据，并标为人工；旧标签写入修订历史。
- 重跑：API 要求 `confirm_rerun=true`，UI 需二次确认；旧结果进修订历史。
- 分析运行：模型、provider、提示词版本、状态、成功/低置信/失败数、Token、费用、时间入 SQLite。
- 覆盖矩阵：方法 × 对象，支持场景/数据双切片；0 篇单元格作为覆盖空缺。
- 矩阵与空缺清单来源同一统计结果；空缺只是覆盖计数，不是候选缺口结论。
- 点击单元格查看该组合下文献、四维标签、证据状态、摘要/关键词；逐篇查看完整证据与修订历史。
- 数据持久化：标签、证据、分析运行、修订历史、审计与设置均在本地 SQLite。

## 4. 数据与安全边界

- 默认数据库：`mvp/data/litgap.sqlite3`；数据目录权限尽量 0700、数据库文件 0600。
- Key：`mvp/data/llm_secrets.json`，权限 0600；**标准库不提供静态加密**，属于明文文件，只能依赖本机账户、磁盘加密与权限保护。任何能读取该账户文件的人都能读取 Key。
- API Key 不进前端响应、审计日志或数据库；服务不记录请求正文；LLM 返回的错误信息会做 Key 脱敏。
- 远程 Base URL 必须使用 HTTPS；HTTP 只允许 localhost/127.0.0.1/::1，避免 Key 明文传输。
- 拒绝跟随 LLM HTTP 重定向，避免 Authorization 头被转发到其他主机。
- 服务只监听回环地址；CSP 禁止内联脚本、外部资源与页面嵌入。
- 上传文献不会自动发送给 LLM；Stub 不发送；真实调用前必须记录同意。
- 审计日志可清除；清除审计不删除标签、修订历史与同意记录，但会使本地“本月估算费用”归零，预算统计从零重新累计。该行为会在 UI 二次确认时提示。
- 目前没有项目导出功能，因此 Key 不会被项目文件携带。
- 没有账号/多用户权限；不要在多人或公网环境运行。

## 5. 开发自测

### 5.1 M3/M4 自测

```bash
cd /Users/alexkuo/Desktop/TsingHua/Paper
python3 mvp/selftest_m3m4.py
```

覆盖：

- 启动真实本地服务与 `/api/health`；
- 项目与 3 条 RIS 导入；
- Stub 连接测试；默认 Stub 标识；
- 临时 Key 保存的文件权限、响应不回显、不进入数据库；
- 真实 Provider 未同意时返回 428，不发起文献请求；
- 隐私范围、同意/撤销、发送范围变更自动撤销；
- Stub 四维抽取、受控词表、缺摘要低置信、证据子串核验；
- 方法 × 对象矩阵、场景/数据切片、空缺与矩阵计数一致；
- 人工校正与修订历史；
- 未确认重跑 409、确认重跑；
- 审计生成与清除；
- 重启后标签、矩阵、设置、同意与审计恢复。

该脚本**不调用真实外部 LLM**；真实 Provider 的网络成功/超时/错误路径需要用户配置 Key 后另行冒烟测试。

### 5.2 本轮测试状态

本次会话在实现阶段后，运行环境关闭了 Bash 执行（auto mode safety check 不可用），因此：

- **`selftest_m3m4.py` 尚未实际执行**；
- v0.2 的 Python 编译、Node 语法检查与浏览器交互测试也未能执行；
- 历史 v0.1 自测曾在上一轮通过 18/18，但那不能替代 v0.2 重新测试；
- 本 README 不声称 v0.2 测试通过，也不构成 Test/Accept 验收。

需要在可执行环境或切换权限模式后运行：

```bash
python3 -m py_compile mvp/app.py mvp/storage.py mvp/analysis.py mvp/dimensions.py mvp/llm_client.py mvp/selftest_m3m4.py
node --check mvp/static/m34.js
python3 mvp/selftest_m3m4.py
```

## 6. 目录

```text
mvp/
├── app.py                  # v0.2：HTTP API、M3/M4 路由、静态资源
├── ris_parser.py           # v0.1：RIS 解析（未改动）
├── storage.py              # v0.2：设置/同意/运行/标签/历史/审计持久化
├── dimensions.py           # v0.1：受控词表、提示词、证据核验、Stub
├── llm_client.py           # v0.1：OpenAI-compatible 调用与 Key 文件
├── analysis.py             # v0.1：抽取编排、预算/重跑、矩阵统计
├── selftest.py             # v0.1：M1 自测（本轮未改动）
├── selftest_m3m4.py        # v0.1：M3/M4 自测
├── static/
│   ├── index.html          # v0.2：新增设置页、四维分析页与弹窗
│   ├── styles.css          # v0.1：M1 样式（未改动）
│   ├── app.js              # v0.1：M1 交互（未改动）
│   ├── m34.css             # v0.1：M3/M4 样式
│   └── m34.js              # v0.1：M3/M4 交互
└── README.md               # v0.2
```

## 7. 新增/变更 API

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET/POST | `/api/llm/config` | 读取/保存 LLM 配置（永不返回 Key） |
| DELETE | `/api/llm/key` | 清除 Key |
| POST | `/api/llm/test` | 连接测试（真实调用需 Key + 同意） |
| GET | `/api/llm/privacy` | 发送范围、用途、留存、脱敏、当前同意 |
| GET/POST/DELETE | `/api/privacy/consent` | 读取/记录/撤销同意 |
| GET/DELETE | `/api/llm/audit` | 查看/清除审计日志 |
| POST | `/api/projects/{id}/analyze` | 四维抽取；`scope=pending/all`，重跑需 `confirm_rerun` |
| GET | `/api/projects/{id}/analysis` | 标注统计与最近运行 |
| GET | `/api/projects/{id}/dimensions` | 全部四维结果与受控词表 |
| PATCH | `/api/projects/{id}/papers/{paper_id}/dimensions` | 人工校正标签 |
| GET | `/api/projects/{id}/dimensions/history` | 修订历史 |
| GET | `/api/projects/{id}/matrix` | 覆盖矩阵（`scenario`、`data` 切片） |

原有 M1 项目、RIS、文献库 API 保留。

## 8. 已知限制

- 本次运行环境阻断测试，v0.2 尚未实跑；交付状态是“代码完成、待运行验证”，不是“已通过”。
- 真实 LLM 调用路径未用真实 Key 冒烟；模型输出格式差异可能导致解析失败并标为分析失败。
- 费用估算依赖 API 返回 usage 和用户填写单价；无 usage 或单价时只能显示未知，不能精确强制货币预算。单次文献上限仍有效。
- 预算在调用后检查，单次运行可能略微超出预算。
- Key 文件是明文，无静态加密；这是本地单用户的已知风险。
- 证据核验只证明“引用存在于 RIS 字段”，不证明语义上支持标签；仍需人工复核。
- 受控词表是固定中文集合；跨学科或新场景需要后续扩展，当前只能归入“其他”或人工校正为已有值。
- 人工校正会解绑该维度的原证据，并标为人工；不会为人工标签自动伪造证据。
- 没有 PDF/页码证据、候选缺口、报告、WOS、课堂示例模式。
- 没有文献列表分页、项目导出/导入、账号权限。
- 防提示注入是提示级约束与输出校验，不等同于形式化安全保证。
- 尚未进行桌面浏览器自动化 UI 测试、正式 Test/Accept 验收或 6 步端到端验收。

## 9. 版本快照（本轮）

修改前已保存：

- `versions/mvp_app_v0.1_1129.py`
- `versions/mvp_storage_v0.1_1129.py`
- `versions/mvp_index_v0.1_1129.html`
- `versions/mvp_README_v0.1_1129.md`

新增文件无历史快照。未改动的 M1 文件：`ris_parser.py`、`selftest.py`、`static/styles.css`、`static/app.js`。按本轮明确约束，未修改 `dialog.md`、`CHANGELOG.md`、`tests/report.md` 与任何需求/验收文档。

## 10. 下一步建议

1. 在可执行环境运行上面的编译、Node 语法检查与 `selftest_m3m4.py`；修复失败后升版本。
2. 由用户配置真实 OpenAI-compatible Key，做小样本真实连接测试与 3 篇 RIS 四维抽取冒烟，记录模型/版本/Token/费用。
3. 独立 Test 按 01 v0.3 / PRD v0.4 / 05 v0.3 执行；重点 RT-09/10/11/12/15/16/17/18/23/24/25。
4. M5 再做候选缺口、缺口复核与报告；不要在本版本中提前宣称。
