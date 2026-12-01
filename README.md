# Cue Sheet

**学校演出与小剧场的提示单工作台：从剧本标注到锁定版本，再到走台记录和岗位提示单。**

一场演出真正难的不是写一张表，而是回答「下一声灯、下一句台词，谁按」。Cue Sheet 把这句话拆成可追溯的链：演出 → 剧本版本 → 提示单版本 → 锁定 → 走台 → 岗位提示单。换序只留在草稿，已结束的排练仍绑定当时的锁定版本。

## 真实样例

内置演出《雾港》校园版：两幕 12 条提示，Q08 雨声与 Q09 顶光压暗同一时刻；草稿 v2 把 Q06 换景提到 Q05 追光之前，v1 锁定版保持原顺序。另有《夜航》读剧会 6 条提示，用于多演出切换。

- 已结束的「带妆联排 · 11/29」绑定 v1，10 条执行、2 条跳过；导出仍能回看当时版本。
- 进行中的「今日走台 · 11/30」从 Q05 继续；每条操作带 revision，旧页面提交会得到 409，不会静默覆盖。
- 页面、CSV、Markdown 使用同一份 `version_view` / `run_view` 数据。

![工作台 1280](assets/shots/cue-sheet-workbench-1280.png)

![走台桌面 1280](assets/shots/cue-sheet-run-live-1280.png)

## 跑起来

```powershell
uv sync --locked --group dev
uv run python -m cue_sheet demo
uv run python -m cue_sheet web --port 8000
```

打开 `http://127.0.0.1:8000`。数据库默认 `data/cue-sheet.db`，可用 `CUE_SHEET_DB` 覆盖；设置文件默认 `data/settings.json`，可用 `CUE_SHEET_SETTINGS` 覆盖；模型 Key 的 Fernet 密钥可用 `CUE_SHEET_SECRET` 固定。

```powershell
uv run python -m cue_sheet export --out examples   # 生成可复核 CSV / Markdown
uv run python -m cue_sheet doctor                  # 数据库、演出、走台数量
uv run ruff check .
uv run pytest
uv run python scripts/check_migrations.py
```

## 主流程

1. 新建演出，自动生成灯光 / 音响 / 舞台 / 主持 / 场务五个岗位。
2. 粘贴带标注的剧本，按 `编号 | 幕 | 场 | 动作 | 岗位 | 触发句 | 位置 | 时长` 解析；第 9 列可写同刻组名。
3. 在版本页逐条改顺序、岗位、触发句；同刻用相同顺序号表示。保存时校验重复编号、缺幕、缺动作、缺触发句、缺岗位。
4. 锁定提示单；锁定后不能直接改，只能复制成新草稿。
5. 从锁定版开始走台：上一页 / 当前 / 下一页大字台面，执行、跳过、补记、撤销都带 revision。
6. 结束走台可保留未执行项；已结束场次仍绑定开始时的版本。
7. 导出整版、岗位单、走台 CSV / Markdown。

## 页面

| 页面 | 路径 | 用途 |
| --- | --- | --- |
| 落地页 | `/` | 真实样例、产品说明、截图 |
| 今日走台 | `/app` | 当前演出、进行中场次、进度 |
| 演出列表 | `/app/shows` | 多演出切换 |
| 演出详情 | `/app/shows/{id}` | 版本、剧本、排练记录 |
| 剧本导入 | `/app/shows/{id}/script` | 解析标注、预览候选、生成草稿 |
| 版本编辑 | `/app/shows/{id}/versions/{vid}` | 改顺序 / 岗位 / 触发句，锁定、克隆 |
| 岗位提示单 | `/app/shows/{id}/versions/{vid}/roles` | 按岗位拆分 |
| 单岗位提示单 | `/app/shows/{id}/versions/{vid}/roles/{code}` | 灯光 / 音响 / 舞台 / 主持 / 场务 |
| 排练列表 | `/app/runs` | 进行中与已结束 |
| 走台台面 | `/app/runs/{id}` | 当前提示、执行 / 跳过 / 补记 / 撤销 |
| AI 助手 | `/app/assistant` | 从剧本标注抽候选，人工确认 |
| 设置 | `/app/settings`、`/app/settings/ai` | 本机偏好与模型 Key |
| 帮助 | `/help` | 数据位置、失败恢复、口径 |

下载路由：版本 `.csv` / `.md`、岗位 `.csv` / `.md`、走台 `.csv` / `.md`。

## 数据与规则

- `Show` → `Role`、`ScriptRevision`、`CueSheetVersion` → `Cue`；`RunSession` → `RunMark` / `RunEvent`。
- `CueSheetVersion.status` 只有 `draft` / `locked`；`revision` 每次保存、锁定、克隆递增。
- `RunSession.version_id` 绑定开始时的版本；已结束场次不因后续草稿换序而改变。
- `save_version`、`lock_version`、`mark_run`、`finish_run` 用 SQLite `BEGIN IMMEDIATE` 做原子读改写；旧页面提交得到 409。
- 同刻：相同 `sort_order` 的多条提示，页面标「同刻 Q08 / Q09」，走台按编号稳定排序。
- 两个默认演出、12 + 6 条提示、一个已结束场次、一个进行中场次。

## AI 边界

助手和剧本导入都只产生候选。模型输出 `cues` 数组（编号、幕、场、动作、岗位、触发句、位置、时长、同刻组），最多 100 条；`same_group` 只影响候选顺序，仍要在版本页确认。未配置、鉴权失败、限流、超时或 JSON 不合法时保留原文，不写数据库。Key 以 Fernet 密文本机保存，页面只显示末四位；CI 不调用第三方模型。

## 工程

FastAPI + Jinja + SQLite + SQLAlchemy + Alembic + Pydantic + Typer，Python ≥3.10。分层 `domain/`、`app/`、`ports/`、`adapters/`、`iface/`；Web 与 CLI 共用同一套导出函数。

- 迁移：`0001` 旧 `records` 表，`0002` 提示单工作台；`scripts/check_migrations.py` 同时验证空库与 v0.1.1 旧库升级，旧记录保留。
- 测试：37 个离线用例，覆盖解析、顺序、同刻、锁定、克隆、走台执行 / 跳过 / 补记 / 撤销、409、结束保留未执行、CSV / Markdown、AI 候选、模型 HTTP 适配、CLI 导出、设置加密和设置页保存/刷新。
- CI：`.github/workflows/test.yml` 在 Python 3.10 / 3.12 上跑 ruff、包级 mypy、pytest、迁移检查和 CLI 导出。
- 容器：`Dockerfile` 使用非 root 用户，数据库挂 `/data`；标签发布时构建 GHCR 镜像。
- 截图：`scripts/capture_ui.py` 用 Playwright + 本机 Edge，不下载额外浏览器。

## 已知边界

- 本地单机版，无多用户登录与权限；协作依赖本机文件。
- 真实模型连接仍需用户自己的 Key 与真实剧本验证；CI 不调用第三方模型。
- 手机键盘展开、弱网、真实剧场打印尺寸仍需现场实测。
- 旧 `/app/records` 仅只读兼容 v0.1.1 记录，不再扩展。

## 界面证据

以下均为本机真实渲染，Playwright 驱动 Edge 无头模式截取；409 截图来自真实 POST 响应，不是手写 HTML。

![落地页 1280](assets/shots/cue-sheet-landing-1280.png)

![版本草稿 1280](assets/shots/cue-sheet-version-draft-1280.png)

![走台手机 390](assets/shots/cue-sheet-run-live-390.png)

![409 冲突](assets/shots/cue-sheet-conflict-409-1280.png)

![设置页保存](assets/shots/cue-sheet-v0.1.3-settings-1280-saved.png)

全部截图与说明见 `docs/UI-EVIDENCE.md`。

## 许可

MIT。作者：罗之之 · GitHub [@wushiyi105-jpg](https://github.com/wushiyi105-jpg) · 15071889700。
