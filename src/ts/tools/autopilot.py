"""自驱动层 — Autopilot."""
from __future__ import annotations
import re
from pathlib import Path

def register(mcp, get_config, get_manager):

    _cache = {"engine": None}

    def _get_autopilot_engine():
        if _cache["engine"] is None:
            try:
                from autopilot_engine import AutopilotEngine
                config = get_config()
                _cache["engine"] = AutopilotEngine(Path(config.sync.context_dir))
            except Exception:
                return None
        return _cache["engine"]


    @mcp.tool()
    async def session_briefing() -> str:
        """获取今日 session 状态简报：聚合 profile + todos + roadmap + worklog + review.

        适用场景：session 开始时了解当前状态，或主动问"今天做什么"。
        返回结构化数据，AI 基于数据生成优先行动推荐。
        """
        try:
            engine = _get_autopilot_engine()
            if engine is None:
                return "❌ 无法加载 Autopilot 引擎"

            data = engine.session_briefing()

            lines = [
                f"# 📋 Session Briefing — {data['date']} {data['weekday']}",
                "",
            ]

            # Profile 摘要
            if data.get("profile_summary"):
                lines.append("## 👤 Profile 摘要")
                lines.append("")
                # 只取前几行关键信息
                profile_lines = data["profile_summary"].split("\n")[:20]
                lines.extend(profile_lines)
                lines.append("")

            # Todos
            todos = data.get("todos", {})
            if "error" not in todos:
                lines.append("## ✅ 行动待办")
                lines.append("")
                lines.append(f"- 焦点: {todos.get('focus_total', 0)} 条（完成 {todos.get('focus_done', 0)} / 待完成 {todos.get('focus_pending', 0)}）")
                lines.append(f"- 超期: {todos.get('overdue_count', 0)} 条")
                lines.append("")

                # 焦点详情
                focus = todos.get("focus", [])
                if focus:
                    lines.append("### 🔥 焦点 Actions")
                    for item in focus:
                        status = "✅" if item["done"] else "⬜"
                        overdue_tag = " ⚠️超期" if not item["done"] and item.get("due_date") else ""
                        lines.append(f"- {status} {item['text']}{overdue_tag}")
                    lines.append("")

                # 超期项
                overdue = todos.get("overdue", [])
                if overdue:
                    lines.append("### ⏰ 超期项")
                    for item in overdue:
                        lines.append(f"- ⚠️ {item['text']}（截止 {item.get('due_date', '?')}）")
                    lines.append("")

            # Roadmap
            roadmap = data.get("roadmap", {})
            if "error" not in roadmap:
                lines.append("## 🗺️ Roadmap")
                lines.append("")
                for fname, content in roadmap.items():
                    lines.append(f"### {fname}")
                    # 截取前 50 行
                    rm_lines = content.split("\n")[:50]
                    lines.extend(rm_lines)
                    lines.append("")

            # 最近 worklog
            worklogs = data.get("recent_worklog", [])
            if worklogs:
                lines.append("## 📝 最近工作日志")
                lines.append("")
                for wl in worklogs:
                    lines.append(f"### {wl['date']} {wl['weekday']}")
                    # 截取重点记录
                    wl_content = wl.get("content", "")
                    # 只提取重点记录部分
                    m = re.search(r'## 重点记录[^\n]*\n(.*?)(?=\n## |\Z)', wl_content, re.DOTALL)
                    if m:
                        lines.append(m.group(1).strip()[:1500])
                    else:
                        lines.append(wl_content[:800])
                    lines.append("")

            # 最近 review
            if data.get("latest_review"):
                lines.append("## 📊 最近复盘")
                lines.append("")
                lines.append(data["latest_review"][:1500])
                lines.append("")

            lines.append("---")
            lines.append("")
            lines.append("💡 **AI 提示**：请基于以上数据，生成 3 条今日优先行动推荐（考虑 roadmap 阶段 + 焦点 actions + 超期项）。")

            return "\n".join(lines)
        except Exception as e:
            return f"❌ session_briefing 失败: {type(e).__name__}: {e}"


    @mcp.tool()
    async def vault_place(
        content_type: str,
        product: str | None = None,
        title: str | None = None,
    ) -> str:
        """根据内容类型返回精确的 vault 路径 + 完整 frontmatter YAML.

        在写入 vault 前调用此工具，获取正确的存放位置和规范化的 frontmatter。

        Args:
            content_type: 内容类型，可选值：article / marketing / reflection / event /
                         product-spec / business / content-queue / tracker / prompt /
                         dev-note / tool-note / roadmap / review-weekly / review-monthly /
                         voiceover / strategic-radar
            product: 产品名（marketing/product-spec/dev-note 等类型需要）
            title: 文件标题（用于生成文件名）
        """
        try:
            engine = _get_autopilot_engine()
            if engine is None:
                return "❌ 无法加载 Autopilot 引擎"

            data = engine.vault_place(content_type, product, title)

            if "error" in data:
                lines = [f"❌ {data['error']}", "", "可用类型："]
                for t in data.get("valid_types", []):
                    lines.append(f"  - {t}")
                return "\n".join(lines)

            lines = [
                f"📁 文件放置方案",
                "",
                f"**路径**: `{data['path']}`",
                f"**绝对路径**: `{data['absolute_path']}`",
                f"**目录**: `{data['directory']}`",
                f"**文件名**: `{data['filename']}`",
                f"**类型**: type={data['spec']['type']}, topic={data['spec']['topic']}",
                "",
                "**Frontmatter**:",
                "```yaml",
                data["frontmatter"],
                "```",
            ]

            return "\n".join(lines)
        except Exception as e:
            return f"❌ vault_place 失败: {type(e).__name__}: {e}"


    @mcp.tool()
    async def verify_actions(days_back: int = 7) -> str:
        """验证行动进度：todos 完成/待完成/超期 + roadmap 状态 + worklog 覆盖率.

        完成一批 action 后调用此工具做进度审计。

        Args:
            days_back: 回溯天数，检查 worklog 覆盖率（默认 7 天）
        """
        try:
            engine = _get_autopilot_engine()
            if engine is None:
                return "❌ 无法加载 Autopilot 引擎"

            data = engine.verify_actions(days_back)
            todos = data.get("todos_summary", {})
            roadmap = data.get("roadmap_summary", {})
            worklog = data.get("worklog_coverage", {})

            lines = [
                f"# 📊 行动验证报告 — {data['date']}",
                "",
                "## ✅ Todos 统计",
                "",
                f"- 焦点总数: {todos.get('focus_total', 0)}",
                f"- 已完成: {todos.get('focus_done', 0)}",
                f"- 待完成: {todos.get('focus_pending', 0)}",
                f"- **超期: {todos.get('overdue_count', 0)}**",
                f"- 待排期: {todos.get('backlog_count', 0)}",
            ]

            overdue_items = todos.get("overdue_items", [])
            if overdue_items:
                lines.append("")
                lines.append("### ⚠️ 超期项")
                for item in overdue_items:
                    lines.append(f"- {item}")

            lines.extend([
                "",
                "## 🗺️ Roadmap 状态",
                "",
                f"- 文件数: {len(roadmap.get('files', []))}",
                f"- 最新: {roadmap.get('latest', 'N/A')}",
            ])

            lines.extend([
                "",
                f"## 📝 Worklog 覆盖率（最近 {days_back} 天）",
                "",
                f"- 检查天数: {worklog.get('days_checked', 0)}",
                f"- 有文件: {worklog.get('days_with_file', 0)}",
                f"- 有内容: {worklog.get('days_with_content', 0)}",
                f"- 覆盖率: {worklog.get('coverage_rate', 'N/A')}",
            ])

            lines.extend([
                "",
                "---",
                "",
                data.get("ai_hint", ""),
            ])

            return "\n".join(lines)
        except Exception as e:
            return f"❌ verify_actions 失败: {type(e).__name__}: {e}"