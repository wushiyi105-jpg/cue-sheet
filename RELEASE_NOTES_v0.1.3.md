# Cue Sheet v0.1.3

设置页证据与包级 mypy 补件，不改变提示单业务规则。

## 变更

- `mypy==1.18.2` 进 dev 依赖与 CI `Package mypy` step；`uv run mypy cue_sheet` 检查 23 个源文件，0 问题。
- 设置页保存提示补 `role="status"`；新增 `test_settings_save_banner_and_refresh`：`POST /app/settings` 返回 303 到 `?saved=1`，桌面和手机均显示「设置已保存。」，去掉查询串刷新后提示消失，显示名/单位保留。
- 设置文件支持 `CUE_SHEET_SETTINGS` 覆盖，测试与截图使用隔离设置。
- 新增 4 张同提交设置页截图：桌面 1280 初始/保存/刷新，手机 390/DPR 2 保存后；主流程 11 张截图同步重拍，共 15 张。
- 版本升到 `0.1.3`，页脚与 `/health` 同步；新增 `docs/V0.1.3-VERIFICATION.md` 和本文件。

## 验证

- 本地：37/37、coverage 80%、ruff、mypy 23 源文件 0 问题、迁移空库 `0002` 与旧 `records` 库保留、CLI 导出 9 文件。
- CI：master run `46695315029` 两个 job 全 success（3.10 `142813552448`、3.12 `142813552930`）；下载 artifact 解析 37/37、0 失败，coverage 80%（line 1391/1666 = 83.49%，branch 260/392 = 66.33%）。tag CI 在打 tag 后回写。
- 设置页 4 组检查全 true；桌面和手机保存后的设置文件与页面值一致；均无横向溢出。
- 手机为 Playwright 390×844、DPR 2 视口模拟，不是真机。

## 边界

真实模型 Key、真实用户试用、Safari/旧安卓、手机软键盘和弱网未验证。v0.1.2 的 Release 与 tag 不移动。
