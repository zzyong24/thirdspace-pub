"""行动追踪系统（v3 — Obsidian 原生交互）."""
from __future__ import annotations

def register(mcp, get_config, get_manager):
    from ts.tools._helpers import _get_action_engine

    @mcp.tool()
    async def add_action(title: str, domain: str = "practice", detail: str = "", priority: str = "medium", due_date: str = "", source_type: str = "manual", source_file: str = "", source_label: str = "") -> str:
        """添加新的一次性待办到 Obsidian（todos.md）.

        行动以 Obsidian Tasks 格式写入 todos.md，用户在 Obsidian 中直接点击 checkbox 完成。
        习惯/每日打卡请直接编辑 daily-template.md 和 habits.md。

        Args:
            title: 行动标题（必填）
            domain: 领域 creation | thinking | practice | wellness（默认 practice）
            detail: 详细描述
            priority: 优先级 high | medium | low（默认 medium）
            due_date: 截止日期 YYYY-MM-DD（不填则自动设为 7 天后）
            source_type: 来源类型 reflection | manual | plan
            source_file: 来源文件路径
            source_label: 来源标签/标题
        """
        try:
            engine = _get_action_engine(get_config)
            if engine is None:
                return "❌ 无法加载 ActionEngine"
            result = engine.add_action(title=title, domain=domain, detail=detail, priority=priority, due_date=due_date or None, source_type=source_type, source_file=source_file, source_label=source_label)
            if result.get("error"):
                return f"⚠️ {result['error']}"
            action = result["action"]
            lines = [result["message"], "", f"- 领域: {action['domain']} | 优先级: {action['priority']}", f"- 截止: {action['due_date']}", "", "📍 在 Obsidian 中打开 `todos.md` 查看并勾选完成"]
            return "\n".join(lines)
        except Exception as e:
            return f"添加失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def add_habit(name: str, emoji: str = "🔄", frequency: str = "每天", domain: str = "wellness", tag: str = "") -> str:
        """添加新习惯到 Obsidian（habits.md + daily-template.md）.

        新习惯会自动添加到习惯清单和每日笔记模板中。
        用户在每日笔记中勾选 checkbox 打卡，Heatmap Calendar 自动可视化。

        Args:
            name: 习惯名称（如 "写作 15 分钟"）
            emoji: 习惯图标（如 "✍️"）
            frequency: 频率描述（如 "每天"）
            domain: 领域 creation | thinking | practice | wellness
            tag: 自定义标签（不填则自动生成 #habit/{domain}）
        """
        try:
            engine = _get_action_engine(get_config)
            if engine is None:
                return "❌ 无法加载 ActionEngine"
            result = engine.add_habit(name=name, emoji=emoji, frequency=frequency, domain=domain, tag=tag)
            if result.get("error"):
                return f"⚠️ {result['error']}"
            habit = result["habit"]
            lines = [result["message"], "", f"- 习惯: {habit['emoji']} {habit['name']}", f"- 领域: {habit['domain']} | 标签: {habit['tag']}", "", "📍 明天起，每日笔记中会自动出现此习惯的 checkbox", "📊 在 habits.md 查看打卡热力图和连续天数"]
            return "\n".join(lines)
        except Exception as e:
            return f"添加习惯失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def list_actions(domain: str = "", overdue_only: bool = False, include_done: bool = False) -> str:
        """查询行动项（从 todos.md 读取）.

        从 Obsidian 的 todos.md 解析任务状态。
        一次性待办的交互（勾选/编辑）请直接在 Obsidian 中操作。

        Args:
            domain: 按领域过滤 creation | thinking | practice | wellness
            overdue_only: 只显示过期的
            include_done: 是否包含已完成的
        """
        try:
            engine = _get_action_engine(get_config)
            if engine is None:
                return "❌ 无法加载 ActionEngine"
            result = engine.list_actions(domain=domain or None, overdue_only=overdue_only, include_done=include_done)
            if not result["actions"]:
                return "✨ 没有匹配的行动项！"
            lines = [f"# 行动列表（{result['total']} 项）", "", f"- ⚠️ 过期: {result['overdue_count']}", "", "## ⬜ 待办", "", "| 行动 | 领域 | 优先级 | 截止 |", "|------|------|--------|------|"]
            domain_icons = {"creation": "🎬创作", "thinking": "🧠思维", "practice": "⚡实践", "wellness": "🧘身心"}
            priority_icons = {"high": "🔴高", "medium": "🟡中", "low": "🟢低"}
            for a in result["actions"]:
                d = domain_icons.get(a.get("domain", ""), a.get("domain", ""))
                p = priority_icons.get(a.get("priority", "medium"), "")
                due = a.get("due_date", "-")
                overdue_tag = " 🔴过期" if a.get("is_overdue") else ""
                status = "✅" if a["completed"] else ""
                lines.append(f"| {status} {a['title']} | {d} | {p} | {due}{overdue_tag} |")
            lines.extend(["", "---", "", "📍 打卡/完成请在 Obsidian 中打开 `todos.md` 直接点击 checkbox"])
            return "\n".join(lines)
        except Exception as e:
            return f"查询失败: {type(e).__name__}: {e}"
