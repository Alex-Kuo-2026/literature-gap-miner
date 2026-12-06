# AI Agent 课程作业交付包

> MEM 课程 AI Agent 作业 · 研究生论文文献缺口挖掘网页工具
> 整理日期：2026-12-03；PDF 元数据导入增量：2026-12-04

## 1. 项目简介

本项目面向研究生开题与文献综述阶段，目标是做一个**本地可运行的文献缺口挖掘助手**：导入 PDF / RIS 文献，用 AI 抽取研究方法、研究对象、应用场景、数据来源四个维度，以覆盖矩阵和题录证据辅助人工复核，帮助定位研究空白。核心原则是「AI 可分析，但不单独判定；每个结论有证据、可复核、不代写」。

当前交付包含需求文档、伦理自查、文献调研、答辩提纲、测试清单、静态原型，以及一个 **MVP v0.2 中间版本**：

- 已实现：项目与主题、RIS 导入/解析/去重、PDF 元数据导入（pypdf，本地确定性解析）、文献库、SQLite 持久化、LLM 配置与隐私同意、API Key 本地保存、Stub/OpenAI-compatible 调用、四维标注与证据核验、覆盖矩阵、人工校正与修订历史、审计日志；
- 尚未实现：PDF 全文存储与页码/段落证据、OCR、LLM 元数据抽取、候选研究缺口生成、报告导出、WOS 在线检索、账号与多用户。

MVP 是开发中间版本，不等同于 PRD 描述的完整一期功能，也不构成 Test/Accept 验收结论。

## 2. 快速打开

**双击根目录的 `index.html`** 即可打开导航首页，所有链接均为相对路径，可以整体拷贝到 U 盘或另一台 Mac 后直接使用。

- `.md` 文件在浏览器中通常以纯文本显示；若浏览器提示下载，可用 VS Code 或 Typora 打开。需要渲染效果时，可用 VS Code 预览、Typora，或上传 GitHub 后在线查看。
- `05-原型/prototype.html` 是单文件静态原型，双击即可交互。
- `06-MVP/` 是本地 Web 服务，**不能双击 `static/index.html` 运行**，必须按下一节启动 Python 服务。

也可以在终端中用相对路径打开：

```bash
open index.html
```

## 3. MVP 启动

环境要求：macOS / Linux，Python 3.9+；PDF 元数据解析需要 pypdf 6.21.4，RIS 导入不依赖第三方包。

在项目根目录执行：

```bash
python3 -m pip install --user -r 06-MVP/requirements.txt
python3 06-MVP/app.py
```

启动后访问：

```text
http://127.0.0.1:8765
```

健康检查：

```bash
curl http://127.0.0.1:8765/api/health
```

预期返回包含 `"ok": true`、`"version": "0.2"`、`"database": "ok"`。

可选参数：

```bash
python3 06-MVP/app.py --port 8766
python3 06-MVP/app.py --data-dir ./local-data
```

默认数据目录为 `06-MVP/data/`（首次启动自动创建），内含 SQLite 数据库和可选的 `llm_secrets.json`。该目录与 Key 文件已被 `.gitignore` 排除，不要提交到仓库。详细使用说明见 [`06-MVP/README.md`](06-MVP/README.md)。

## 4. 目录说明

| 路径 | 说明 |
| --- | --- |
| `index.html` | 交付包导航首页，双击打开 |
| `README.md` | 本文件：项目简介、目录、打开与启动方式、测试说明 |
| `01-需求确认清单.md` | 需求基线、功能范围与验收标准（v0.3） |
| `02-伦理合规自查清单.md` | AI 伦理、隐私与合规自查（v0.3） |
| `03-文献调研记录.md` | 文献检索与工具调研台账（v0.2） |
| `04-答辩汇报提纲.md` | 答辩 PPT 大纲与逐页讲稿（v0.2） |
| `05-测试与三权分立验证清单.md` | 测试计划、Dev/Test/Accept 权责与验收清单（v0.3） |
| `PRD.md` | 产品需求文档（v0.4） |
| `05-原型/prototype.html` | 单文件静态交互原型（v0.1，仅作交互参考）；2026-12-04 由根目录移入 `05-原型/` |
| `06-MVP/` | MVP 源码、内部 README、`requirements.txt`（PDF/RIS 导入；原 `mvp/`，2026-12-03 重命名） |
| `tests/` | 测试报告目录，正式报告为 `tests/report.md` |
| `versions/` | 历史版本快照，用于回溯与回滚 |
| `CHANGELOG.md` | 当前版本对照表与历次变更记录 |
| `dialog.md` | 项目决策台账（只追加） |
| `CLAUDE.md` | 项目工作纪律（决策留痕、版本管理、三权分立、范围纪律） |
| `.claude/` | 项目内 Agent 角色定义 |
| `.gitignore` | Python 标准忽略规则，含运行时数据与密钥 |

## 5. 测试说明

### 5.1 开发自测（可直接运行）

在项目根目录执行：

```bash
python3 06-MVP/selftest.py
python3 06-MVP/selftest_m3m4.py
```

- `selftest.py`：M1 自测，覆盖健康检查、RIS 导入、去重、编码、文献库与重启恢复；
- `selftest_m3m4.py`：M3/M4 自测，覆盖 LLM 配置、隐私同意、Stub 四维抽取、证据核验、覆盖矩阵、重跑、审计与重启恢复。

2026-12-04 的实测结果：M1 18/18 通过，M3/M4 30/30 通过；Python 文件通过 `py_compile`，前端脚本通过 `node --check`。另做 PDF 真机冒烟：正常 PDF 入库、缺摘要标记、扫描件降级提示、损坏/加密逐文件报错、重复识别、PDF+RIS 混批、无标题跳过，均符合预期。以上都是 **开发自检**，不替代独立 Test 与 Accept 验收，也不会调用真实外部 LLM。

### 5.2 正式测试状态

`tests/report.md` 在 2026-12-04 00:07 被外部内容替换，声称「缺口识别主线流程正常、满足验收要求」。该文件**不是本轮独立 Test 产出**，且当前 MVP 尚未实现候选缺口生成，这些结论没有可复核证据，不能作为验收依据；`05-测试与三权分立验证清单.md` 中的 RT/RIS/E2E 测试项与 AC-15 端到端验收仍未完成。本轮独立 Dev Agent 被运行环境在完成前停止，主会话只对已落盘改动做审查、修复与冒烟，不能替代 Test/Accept。交付材料中的「测试」章节应以此为准，不要把开发自测或该外部报告当作验收结论。

## 6. 版本与回滚

- 当前版本对照表、每次变更与回滚方法见 [`CHANGELOG.md`](CHANGELOG.md)。
- 历史快照存放在 `versions/`，命名格式为 `<原文件名>_v<版本号>_<MMDD>`。
- 回滚方式：从 `versions/` 复制目标快照回项目根，去掉文件名中的版本与日期后缀，并在 `dialog.md` 登记。

## 7. 仓库说明

本目录已按可上传 GitHub 的结构整理：全部文档使用相对路径，已提供 Python `.gitignore`，并排除了 `06-MVP/data/`、`llm_secrets.json`、虚拟环境与日志。仓库默认不包含任何 API Key、SQLite 运行时数据或用户上传文献。当前未执行 `git init` / 提交，是否建仓由使用者决定。
