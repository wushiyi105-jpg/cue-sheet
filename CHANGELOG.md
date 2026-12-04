# 变更记录

## 0.1.10 · 2026-12-04

- D2：`claim_attempt` 增加显式执行者 owner，执行者身份只来自本次执行令牌，不再从数据库快照的 `lease_owner` 继承；活跃租约下第二执行者直接冲突，过期才可接管。
- 执行者令牌不写入持久化 payload；paused/cancelled 清租约；`save_task` 用同一令牌做运行态回写门禁；`drive` 不再用进程内锁串行化租约判定。
- 新增 `tests/test_lease_owner.py`：A 持租约时 B 重载后零推进、到期接管与旧 owner 回写拒绝、失败/取消释放、attempts 预算。远端 CI 结果见本 tag JUnit。


## 0.1.9 · 2026-12-04

- D3：新增真实持久化来源的 reconfirm 测试，从 seed 库读取 `show-mist-harbor` 的持久化版本并以 `updated_at` 生成页面 token，不再手工拼上下文字典。
- 覆盖页面打开后配置由 B 改 C 时，提交 B 指纹返回 409、零模型请求、任务保持 `config_changed`；合法确认 B 后任务转 running，继续执行的模型目标确为 B。
- `tests/test_reconfirm_real.py`：2 passed；全量 pytest、ruff、mypy 通过。

## 0.1.8 · 2026-12-03

- D1 任务页暂停/失败表单改为提交 `/resume`，advance 在暂停态先做恢复状态转换，按钮不再静默无效。
- D2 模型调用前抢占改为带 owner 的租约 CAS：未到期租约拒绝第二个执行者，过期租约才可接管；只有持有者能续租或写运行态结果。
- D3 `/reconfirm` 绑定页面配置指纹并展示旧/新目的地与模型；页面打开后配置再变返回 409，不再自动采用最新配置。
- D4 复核结果 ID 改为由 task_id 决定的稳定值，column-map 完成态补写引用且保存幂等。
- D5 任务页截图改为同提交 uvicorn 真实路由 + SQLite 持久化任务 + Playwright 实际访问，记录 URL、任务 ID 与动作状态。
- 版本 0.1.8。## 0.1.7 · 2026-12-03

- C1 重放检查点新增工具名、规范化参数和源版本绑定；复用前逐项比对，参数不一致直接拒绝，避免跨任务或改参后误用旧结果。
- C10 完成态与固定结果 ID 按同一顺序落库；config-map 增加“结果已写、引用未写”恢复路径，任务页可补引用且不重跑模型；取消任务不再被复核入口自动改回运行。
- 回归覆盖重放元数据、暂停后真实 `/resume` 端点和完成态补引用；版本 0.1.7。

## 0.1.6 · 2026-12-03

- 按 Codex C1–C10 复验整改：工具执行改为显式注入，避免并发任务串线；模型调用前在数据库抢占执行权并预留 attempt，失败调用也计入 8 次预算；恢复、取消、配置指纹和确认页过期校验补齐。
- 复核完成时先落结果再写完成态，任务 ID 派生固定结果 ID，重复恢复不会重复生成复核单；任务页恢复真实产品用语和返回路由，补 1280/768/390/360 截图。
- 版本 0.1.6。

## 0.1.5 · 2026-12-03

- 按 R2 增加可恢复的 AI 复核任务：每次模型/工具调用成功即写 `records`（kind=`cue-task`）检查点；进程退出或请求中断后从第一个未完成调用继续，已完成的工具步骤不重复执行。
- 任务支持暂停恢复、取消、幂等键、并发 `version` 条件写、8 次模型调用/15 分钟预算；源版本变化停在 `stale`，目的地/模型/Key 指纹变化停在 `config_changed`。
- 按 R8 在确认页和任务页显示本次请求目的地主机与模型名。
- 新增 6 条任务生命周期测试；本地测试、ruff、mypy 全部通过。
- 版本 `0.1.4 → 0.1.5`。

## 0.1.4 · 2026-12-02

- 新增 AI 提示单复核台：以一条提示单版本为复核对象，模型只读版本摘要、提示条目、岗位分布和领域层校验问题，输出判断、解释和可编辑处置备忘录。
- 规划工具：`version_context`（版本状态/岗位分布/指标）、`issues`（问题清单）、`cue_context`（单条提示与关联问题）、`lock_basis`（阻断问题与锁定前置条件）；最多 5 步，重复动作/工具失败/非法动作都会收口。
- 判断口径：领域层校验出任何问题时风险下限为 high；引用只接受 `summary`、`metric:*`、`cue:<cue_no>.*`、`issue:<cue_no>:<code>`、`tool:<步号>`，解析不到的来源丢弃并标“来源未定位”。
- 复核草稿复用旧 `records` 表存储；备忘录保存走 `expected_revision` 乐观锁，旧页面提交返回 409，本次输入保留并回填当前 revision。
- 新增四提示词 `prompts/cue-sheet_{plan,judge,explain,generate}.md`；`ports/model_client.py` 增 `plan_trace/judge_trace/explain_trace/generate_memo`，`adapters/model_api.py` 复用既有 `_request` 走 OpenAI 兼容 JSON 通道。
- 新增 `tests/test_review.py`：上下文计数与排除、问题运行工具链、干净版本 finish、Web 发起/保存/409 回填/再保存/Markdown 导出。
- 新增本地测试桩 `scripts/local_openai_stub.py` 与证据脚本 `scripts/capture_review_v014.py`：Playwright 抓 6 张截图、复核 UI JSON、复核 Markdown 和桩轨迹。
- 版本升到 `0.1.4`，`/health` 与页脚同步。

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
