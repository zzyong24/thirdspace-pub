## Action Tracking 使用指引

行动追踪系统基于 Obsidian Tasks 格式，所有待办写入 `todos.md`，习惯写入 `habits.md` + `daily-template.md`。

### 工具使用场景

- `add_action`: 添加一次性待办。领域可选 creation | thinking | practice | wellness，优先级 high | medium | low。
- `add_habit`: 添加每日习惯打卡项。自动同步到 habits.md 和每日笔记模板。
- `list_actions`: 查询当前待办状态。支持按领域过滤、只看过期项。
- `verify_actions`: 审计行动进度，跨 todos/roadmap/worklog 校验。

### 注意

- 勾选/编辑待办请在 Obsidian 中直接操作，MCP 只负责添加和查询
- 习惯打卡在每日笔记中勾选 checkbox，Heatmap Calendar 自动可视化
- 截止日期不填则自动设为 7 天后
