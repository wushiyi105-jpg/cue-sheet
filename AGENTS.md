# AGENTS

本仓遵守 `docs/PRODUCT_STANDARD.md`（《新项目立项与商用交付标准 v1.3》）。

- 业务规则只在 `domain/` 的纯函数；Web 与 CLI 共用 `app/service` 的 `version_view` / `run_view` 和 `domain/exports`。
- 助手只给候选，用户确认后走剧本导入页；模型输出不直接写正式版本。
- `CueSheetVersion` 锁定后不可直接编辑；任何换序先克隆草稿；已结束走台不随草稿变化。
- 第三方参考只记思路，不复制代码、历史或整套界面。
- 提交前：`uv run ruff check .`、`uv run pytest`、`uv run python scripts/check_migrations.py`。
- 已发布 tag 不移动；改内容发新版本号并在 CHANGELOG 说明。
