# Cue Sheet v0.1.4

新增 AI 提示单复核台：在既有提示单工作台之上，对一条版本做判断、解释和可编辑处置备忘录；不改变领域层校验规则。

## 变更

- 复核目标为一条提示单版本；上下文只发版本 ID、演出/版本号、版本备注、岗位分布、提示条目字段、领域层校验问题和工具返回，不发剧本原文、附件、Key 或设置。
- 四个受限工具：`version_context`、`issues`、`cue_context`、`lock_basis`；规划最多 5 步，重复动作、工具失败、非法动作均收口并记录停止原因。
- 判断：有校验问题风险下限 high；引用按 `summary`/`metric:*`/`cue:<cue_no>.*`/`issue:<cue_no>:<code>`/`tool:<步号>` 解析，解析不到丢弃并标“来源未定位”。
- 复核草稿复用旧 `records` 表；备忘录保存走乐观锁，409 保留本次编辑并回填当前 revision。
- 新增四提示词、复核服务、Web 路由、复核页模板、`tests/test_review.py`、本地测试桩和证据脚本。
- 版本升到 `0.1.4`，页脚与 `/health` 同步。

## 验证

- 本地：41/41 通过，coverage 80%；`ruff check .` 通过；`mypy cue_sheet` 0 问题。
- UI 证据：`scripts/capture_review_v014.py` 起 app + 本地桩，Playwright 抓 6 张截图、复核 UI JSON、复核 Markdown 与桩轨迹；关键检查全 true，桌面/手机均无横向溢出。
- CI 与 tag/Release 编号在推送并回读 run 后补写；本版本不移动已发布的旧 tag。

## 边界

真实模型 Key、真实用户试用、Safari/旧安卓、手机软键盘和弱网未验证；手机截图为 Playwright 390×844 视口模拟，不是真机。
