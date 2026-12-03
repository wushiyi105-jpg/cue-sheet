# UI 证据

本仓 15 张真实浏览器截图（11 张主流程 + 4 张 v0.1.3 设置页），主流程由 `scripts/capture_ui.py`、设置页由 `scripts/capture_settings_v013.py` 用 Playwright 驱动本机 Edge（channel=msedge）截取；没有下载额外 Chromium，也没有使用设计稿。

| 文件 | 视口 | 页面 | 说明 |
| --- | --- | --- | --- |
| `assets/shots/cue-sheet-landing-1280.png` | 1280×900 | 落地页 | 真实样例与入口 |
| `assets/shots/cue-sheet-workbench-1280.png` | 1280×900 | 今日走台 | 当前 Q05、进度 3/1/8 |
| `assets/shots/cue-sheet-run-live-1280.png` | 1280×900 | 走台台面 | 当前 / 上一条 / 下一条 |
| `assets/shots/cue-sheet-version-draft-1280.png` | 1280×1728（全页） | 版本草稿 | Q06 换序到 Q05 前，11 列与保存/校验可见 |
| `assets/shots/cue-sheet-roles-1280.png` | 1280×1296（全页） | 岗位列表 | 五岗位提示数 |
| `assets/shots/cue-sheet-run-done-1280.png` | 1280×1324（全页） | 已结束联排 | 10 执行 / 2 跳过 |
| `assets/shots/cue-sheet-workbench-390.png` | 390×1400 | 今日走台手机 | 单列，操作可用 |
| `assets/shots/cue-sheet-run-live-390.png` | 390×1400 | 走台手机 | 执行 / 跳过两列，补记独占 |
| `assets/shots/cue-sheet-version-draft-360.png` | 360×2540（全页） | 版本编辑 360 | 页面无横向溢出；提示表在容器内横向滚动 |
| `assets/shots/cue-sheet-404-390.png` | 390×1400 | 404 | 缺对象提示 |
| `assets/shots/cue-sheet-conflict-409-1280.png` | 1280×900 | 409 冲突 | 真实旧 revision POST 响应 |
| `assets/shots/cue-sheet-v0.1.3-settings-1280-initial.png` | 1280×900 | 设置页初始 | 页脚 v0.1.3，无保存提示，初始值 `本机用户/条` |
| `assets/shots/cue-sheet-v0.1.3-settings-1280-saved.png` | 1280×900 | 设置页保存后 | 303 到 `?saved=1`，`role="status"` 显示「设置已保存。」，值 `罗师傅/条` |
| `assets/shots/cue-sheet-v0.1.3-settings-1280-refreshed.png` | 1280×900 | 设置页刷新后 | 去掉查询串刷新，提示消失，值仍为 `罗师傅/条` |
| `assets/shots/cue-sheet-v0.1.3-settings-390-saved.png` | 780×1688（390×844，DPR 2） | 手机设置页保存后 | 显示保存提示，值 `罗师傅手机/条`，无横向溢出 |

## 已核对的交互

- `/app/runs/run-today-1130` 显示上一条 Q04、当前 Q05、下一条 Q06；进度 3 执行 / 1 跳过 / 8 未执行。
- 版本草稿 v2 的 Q06 顺序 50 在 Q05 顺序 60 之前；v1 锁定版仍是 Q05 50、Q06 60。
- 已结束「带妆联排 · 11/29」表格显示 Q05、Q06 为已跳过，且绑定 v1 revision 3。
- 390 宽下执行 / 跳过并排，补记输入与按钮同一行，撤销全宽，正文不横向溢出。
- 409 由真实 `POST /app/runs/run-today-1130/mark`（revision=5）触发，响应保存为 `assets/evidence/conflict-409.html`，再截图。
- 设置页 `POST /app/settings` 返回 303 到 `/app/settings?saved=1`；桌面 1280 与手机 390/DPR 2 保存后均显示 `role="status"` 的「设置已保存。」，去掉查询串刷新后提示消失、显示名和单位保留；4 组检查的 `no_horizontal_overflow` 全 true，机器可读记录见 `assets/evidence/cue-sheet-v0.1.3-settings-ui.json`。

## 未覆盖

- 真实用户试用、真实模型连接、弱网、手机键盘展开、真实剧场打印尺寸仍需实测。
- 截图为 Chromium/Edge 渲染；Safari 与旧版安卓 WebView 未验证。

## 真实路由截图（D5）

- 截图不是离线模板渲染：同提交启动 uvicorn，SQLite 中创建真实暂停任务，Playwright 访问 `/app/review-tasks/{task_id}`。
- 宽度：1280 / 768 / 390 / 360；证据 JSON 同时记录取消 POST、恢复 POST 与完成态页面检查。
