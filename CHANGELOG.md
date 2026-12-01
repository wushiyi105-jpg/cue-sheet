# 变更记录

## 0.1.3 · 2026-12-02

- 包级 mypy 修到 0 问题并加入 dev 依赖与 CI：`uv run mypy cue_sheet` 检查 23 个源文件。
- 设置页保存提示补 `role="status"`，新增 `test_settings_save_banner_and_refresh`：`POST /app/settings` 303 到 `?saved=1`，桌面/手机均显示「设置已保存。」，去掉查询串刷新后提示消失且显示名/单位保留。
- 设置文件支持 `CUE_SHEET_SETTINGS` 覆盖，测试与截图使用隔离设置，不再写真实 `data/settings.json`。
- 新增 `scripts/capture_settings_v013.py`：真实启动 uvicorn，Playwright 1.65.2 + Edge 158 headless 生成 4 张设置页截图和 `assets/evidence/cue-sheet-v0.1.3-settings-ui.json`，4 组检查全 true。
- 主流程 11 张截图按 v0.1.3 重拍，页脚版本一致；共 15 张截图。
- 版本升到 `0.1.3`，`/health` 与页脚同步。

## 0.1.2 · 2026-11-30

- 重做提示单工作台：演出 → 剧本版本 → 提示单版本 → 锁定 → 走台 → 岗位提示单，旧版「粘贴 CSV + 一次校验」仅保留只读记录。
- 新增 `ScriptRevision`、`CueSheetVersion`、`Cue`、`RunSession`、`RunMark`、`RunEvent` 模型与 `0002` 迁移；v0.1.1 的 `records` 旧记录可升级后继续读取。
- 新增顺序规则：重复编号、缺幕、缺操作、缺触发句、缺岗位、未知岗位；相同 `sort_order` 表示同刻。
- 新增版本机制：草稿可改，锁定后必须克隆；`revision` 冲突返回 409；已结束走台绑定当时版本。
- 新增走台台面：上一条 / 当前 / 下一条、执行、跳过、补记、撤销；结束可保留未执行项。
- 新增整版 / 岗位 / 走台的 CSV 与 Markdown 导出；页面和下载共用同一份数据。
- 新增两幕 12 条主样例（Q08/Q09 同刻）、换序草稿 v2、已结束联排、进行中走台，以及第二场 6 条读剧会。
- 新增 `scripts/check_migrations.py`、`scripts/capture_ui.py`、Dockerfile、CI 与 Release 工作流；截图改用 Playwright + 本机 Edge。
- 作者署名统一为罗之之；LICENSE 同步更新。

## 0.1.1 · 2026-11-29

- 新增独立模型设置页 `/app/settings/ai`：OpenAI 兼容 Base URL、模型名、Key；Key 以 Fernet 密文本机保存，页面只显示末四位。
- 保存配置不请求模型；测试连接才发一次最小请求，失败码进页面。
- AI 助手改为真实模型适配器：只提出字段候选，每条标“待确认”；无模型/超时/JSON 错误保留原文，不再用本地规则假装 AI。
- 工作台顶部显示最近处理摘要，并加入“让 AI 帮我填”入口。
- CI 使用 `set -o pipefail`，pytest 失败码不被 `tee` 吞掉；同提交 JUnit 写入 job summary 和公开日志。
- 边界：真实模型连接与真实用户试用仍需你用自己的 Key/真实任务验证；不以开发者 Key 代验。

## 0.1.0 · 2026-11-28

- 首个可运行版本：演出提示单主流程、Web 工作台、CLI、SQLite 持久化与导出。
- 样例：10 条提示。
