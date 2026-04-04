"""周/月复盘."""
from __future__ import annotations
from pathlib import Path

def register(mcp, get_config, get_manager):
    from ts.tools._helpers import REVIEW_SKILL_DIR

    def _get_review_engine():
        try:
            from review_engine import ReviewEngine
        except ImportError:
            import importlib.util
            path = REVIEW_SKILL_DIR / "review_engine.py"
            if not path.exists():
                raise ImportError("无法加载 review_engine")
            spec = importlib.util.spec_from_file_location("review_engine", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            ReviewEngine = module.ReviewEngine
        config = get_config()
        return ReviewEngine(context_dir=Path(config.sync.context_dir), flux_dir=Path(config.sync.raw_dir))

    # ── display maps shared by weekly & monthly ──
    type_display = {
        "reflection": "💭 深度反思", "card": "📚 知识卡片", "note": "📝 笔记",
        "worklog": "📋 工作日志", "article": "✍️ 文章", "plan": "🚀 学习计划",
        "event": "📌 LifeOS 事件", "tracker": "📊 创作追踪", "project": "🏗️ 项目文档", "prompt": "🤖 Prompt",
    }
    topic_display = {
        "creation": "🎬 创作", "reading": "📖 阅读", "thinking": "🧠 思维",
        "practice": "⚡ 实践", "wellness": "🧘 身心", "work": "💼 工作",
        "dev": "💻 开发", "product": "📱 产品", "business": "💰 商业",
        "market": "📣 营销", "AI": "🤖 AI",
    }

    @mcp.tool()
    async def weekly_review(week_offset: int = 0, prompt_name: str = "") -> str:
        """聚合本周数据，返回给 AI 生成周报.

        全量扫描 vault/space 下所有 .md 文件（按 Frontmatter created/modified 时间筛选），
        自动覆盖所有 topic 和 type，无需硬编码目录列表。

        Args:
            week_offset: 周偏移量，0 表示本周，-1 表示上周
            prompt_name: 可选的 Prompt 风格模板名称（如 "tools/周报风格"）
        """
        try:
            engine = _get_review_engine()
            data = engine.weekly_review(week_offset=week_offset, prompt_name=prompt_name)
            stats = data["stats"]
            lines = [
                f"# 周复盘素材：{data['week_label']}", f"> 周期：{data['week_start']} ~ {data['week_end']}", "",
                "## 📊 本周概览", "", f"- 总计 **{stats['total']}** 个文件有变更",
                f"- 原创产出: **{stats['crafted_count']}** 篇 | 外部收集: **{stats['found_count']}** 篇", "",
                "### 按类型分布", "", "| 类型 | 数量 |", "|------|------|",
            ]
            for t, count in stats["by_type"].items():
                lines.append(f"| {type_display.get(t, t)} | {count} |")
            lines.extend(["", "### 按主题分布", "", "| 主题 | 数量 |", "|------|------|"])
            for t, count in stats["by_topic"].items():
                lines.append(f"| {topic_display.get(t, t)} | {count} |")
            lines.extend(["", "---", ""])
            for file_type, items in data["items_by_type"].items():
                label = type_display.get(file_type, file_type)
                lines.extend([f"## {label}（{len(items)} 篇）", ""])
                for item in items[:15]:
                    topic_label = topic_display.get(item["topic"], item["topic"])
                    lines.append(f"### {item['title']}")
                    lines.append(f"> {item['date']} · {topic_label} · `{item['file_name']}`")
                    lines.append("")
                    if item.get("summary"):
                        lines.append(item["summary"][:500])
                        lines.append("")
            lines.extend([
                "---", "", "## 🤖 AI 指引", "",
                "请基于以上**全部素材**生成周报，然后调用 `save_weekly_review` 保存。", "",
                "需要生成：",
                "1. `week_label`: 周标签（已提供）",
                "2. `highlights`: 本周亮点列表（3-5 条，覆盖各维度）",
                "3. `knowledge_summary`: 知识摄入总结（包含阅读输入 + 所有学习笔记）",
                "4. `practice_progress`: 实践进度描述（覆盖创作、产品、技术、商业等所有实践维度）",
                "5. `insights`: 思考沉淀（从反思、笔记、文章中提炼深度洞察）",
                "6. `next_focus`: 下周聚焦（2-3 条）", "",
                "**关键**：素材覆盖了 vault 中所有本周变更的文件，请全面整合，不要遗漏任何维度。", "",
            ])
            if data.get("prompt_style"):
                lines.extend(["---", "", "## 📝 风格模板", "", "请按以下风格调整输出：", "", data["prompt_style"]])
            lines.extend(["", f"**元数据**: week_label = \"{data['week_label']}\""])
            return "\n".join(lines)
        except Exception as e:
            return f"聚合失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def save_weekly_review(week_label: str, highlights: list[str], knowledge_summary: str, practice_progress: str, insights: str, next_focus: list[str], content: str = "") -> str:
        """保存周报.

        Args:
            week_label: 周标签（如 2026-W11）
            highlights: 本周亮点列表
            knowledge_summary: 知识摄入总结
            practice_progress: 实践进度
            insights: 思考沉淀
            next_focus: 下周聚焦
            content: 完整内容（可选，用于自定义格式）
        """
        try:
            engine = _get_review_engine()
            filepath = engine.save_weekly_review(week_label=week_label, highlights=highlights, knowledge_summary=knowledge_summary, practice_progress=practice_progress, insights=insights, next_focus=next_focus, content=content)
            return f"✅ 周报已保存\n\n📅 周次: {week_label}\n💾 位置: {filepath}\n🎯 亮点: {len(highlights)} 条\n📋 下周: {len(next_focus)} 项聚焦\n"
        except Exception as e:
            return f"保存失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def monthly_review(month_offset: int = 0, prompt_name: str = "") -> str:
        """聚合本月数据，返回给 AI 生成月报.

        全量扫描 vault/space 下所有 .md 文件（按 Frontmatter created/modified 时间筛选），
        自动覆盖所有 topic 和 type。

        Args:
            month_offset: 月偏移量，0 表示本月，-1 表示上月
            prompt_name: 可选的 Prompt 风格模板名称
        """
        try:
            engine = _get_review_engine()
            data = engine.monthly_review(month_offset=month_offset, prompt_name=prompt_name)
            stats = data["stats"]
            lines = [
                f"# 月复盘素材：{data['month_label']}", f"> 周期：{data['month_start']} ~ {data['month_end']}", "",
                "## 📊 本月概览", "", f"- 总计 **{stats['total']}** 个文件有变更",
                f"- 原创产出: **{stats['crafted_count']}** 篇 | 外部收集: **{stats['found_count']}** 篇", "",
                "### 按类型分布", "", "| 类型 | 数量 |", "|------|------|",
            ]
            for t, count in stats["by_type"].items():
                lines.append(f"| {type_display.get(t, t)} | {count} |")
            lines.extend(["", "### 按主题分布", "", "| 主题 | 数量 |", "|------|------|"])
            for t, count in stats["by_topic"].items():
                lines.append(f"| {topic_display.get(t, t)} | {count} |")
            lines.extend(["", "---", ""])
            if data["weekly_summaries"]:
                lines.extend(["## 📅 周报回顾", ""])
                for w in data["weekly_summaries"]:
                    lines.append(f"### {w['title']}")
                    if w.get("highlights"):
                        lines.append(w["highlights"][:300])
                    lines.append("")
            for file_type, items in data["items_by_type"].items():
                label = type_display.get(file_type, file_type)
                lines.extend([f"## {label}（{len(items)} 篇）", ""])
                for item in items[:20]:
                    topic_label = topic_display.get(item["topic"], item["topic"])
                    lines.append(f"- **{item['title']}** ({item['date']} · {topic_label})")
                    if item.get("summary"):
                        lines.append(f"  > {item['summary'][:150]}...")
                lines.append("")
            lines.extend([
                "---", "", "## 🤖 AI 指引", "",
                "请基于以上**全部素材**生成月报，然后调用 `save_monthly_review` 保存。", "",
                "需要生成：",
                "1. `month_label`: 月标签（已提供）", "2. `theme`: 本月主题（一句话概括）",
                "3. `achievements`: 主要成就列表（覆盖各维度）", "4. `knowledge_graph`: 知识图谱变化描述",
                "5. `growth_track`: 成长轨迹", "6. `next_okr`: 下月 OKR 列表", "",
                "**关键**：素材覆盖了 vault 中所有本月变更的文件，请全面整合。", "",
            ])
            if data.get("prompt_style"):
                lines.extend(["---", "", "## 📝 风格模板", "", data["prompt_style"]])
            lines.extend(["", f"**元数据**: month_label = \"{data['month_label']}\""])
            return "\n".join(lines)
        except Exception as e:
            return f"聚合失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def save_monthly_review(month_label: str, theme: str, achievements: list[str], knowledge_graph: str, growth_track: str, next_okr: list[str], content: str = "") -> str:
        """保存月报.

        Args:
            month_label: 月标签（如 2026-03）
            theme: 本月主题
            achievements: 主要成就
            knowledge_graph: 知识图谱变化
            growth_track: 成长轨迹
            next_okr: 下月 OKR
            content: 完整内容（可选）
        """
        try:
            engine = _get_review_engine()
            filepath = engine.save_monthly_review(month_label=month_label, theme=theme, achievements=achievements, knowledge_graph=knowledge_graph, growth_track=growth_track, next_okr=next_okr, content=content)
            return f"✅ 月报已保存\n\n📅 月份: {month_label}\n💾 位置: {filepath}\n🎯 成就: {len(achievements)} 项\n📋 下月: {len(next_okr)} 项 OKR\n"
        except Exception as e:
            return f"保存失败: {type(e).__name__}: {e}"
