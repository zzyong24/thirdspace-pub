"""文章生成."""
from __future__ import annotations
from pathlib import Path

def register(mcp, get_config, get_manager):
    from ts.tools._helpers import ARTICLE_SKILL_DIR

    def _get_article_engine():
        try:
            from article_engine import ArticleEngine
        except ImportError:
            import importlib.util
            path = ARTICLE_SKILL_DIR / "article_engine.py"
            if not path.exists(): raise ImportError("无法加载 article_engine")
            spec = importlib.util.spec_from_file_location("article_engine", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            ArticleEngine = module.ArticleEngine
        config = get_config()
        return ArticleEngine(context_dir=Path(config.sync.context_dir), flux_dir=Path(config.sync.raw_dir))

    @mcp.tool()
    async def draft_article(topic: str = "", focus: str = "", style: str = "insight", days: int = 30, prompt_name: str = "") -> str:
        """聚合素材，为 AI 生成文章提供原材料.

        Args:
            topic: 主题过滤（如 reading, ai）
            focus: 关注方向/关键词
            style: 文章风格 (insight | tutorial | story | listicle)
            days: 回溯天数
            prompt_name: 可选的 Prompt 风格模板名称（如 "tools/文章风格"）
        """
        try:
            engine = _get_article_engine()
            data = engine.draft_article(topic=topic, focus=focus, style=style, days=days, prompt_name=prompt_name)
            lines = ["# 文章素材汇总", "", f"**主题**: {topic or '全部'}", f"**关键词**: {focus or '无'}", f"**风格**: {style}", f"**回溯**: {days} 天", "", "---", "", "## 📝 风格指引", "", data["style_description"], "", "---", ""]
            if data["knowledge_cards"]:
                lines.extend([f"## 📚 知识卡片 ({len(data['knowledge_cards'])} 篇)", ""])
                for card in data["knowledge_cards"]:
                    lines.append(f"### {card['title']}")
                    lines.append(f"> 主题: {card['topic']} | 日期: {card['date']}")
                    if card.get("summary"): lines.extend(["", "**摘要**:", card["summary"], ""])
                    if card.get("key_points"):
                        lines.append("**要点**:")
                        for i, p in enumerate(card["key_points"], 1): lines.append(f"{i}. {p}")
                        lines.append("")
                    if card.get("thinking_questions"):
                        lines.append("**思考**:")
                        for q in card["thinking_questions"][:3]: lines.append(f"- {q}")
                        lines.append("")
                    lines.extend(["---", ""])
            if data["reflections"]:
                lines.extend([f"## 💭 反思素材 ({len(data['reflections'])} 篇)", ""])
                for r in data["reflections"]:
                    lines.append(f"### {r['title']} ({r['date']})")
                    if r.get("mirror"): lines.extend(["**认知**:", r["mirror"][:400], ""])
                    if r.get("bridge"): lines.extend(["**行动**:", r["bridge"][:400], ""])
                    lines.extend(["---", ""])
            if data["notes"]:
                lines.extend([f"## 📓 相关笔记 ({len(data['notes'])} 篇)", ""])
                for n in data["notes"]:
                    lines.append(f"- **{n['title']}** ({n['topic']}, {n['date']})")
                    if n.get("excerpt"): lines.append(f"  > {n['excerpt'][:150]}...")
                lines.append("")
            if data["related_articles"]:
                lines.extend(["## ⚠️ 已有相关文章", ""])
                for a in data["related_articles"]: lines.append(f"- **{a['title']}** ({a['date']})")
                lines.extend(["", "> 请确保新文章与这些文章有差异化。", ""])
            try:
                from ts.prompts import load_prompt
                guidance = load_prompt("draft-guidance", skill="article")
                lines.extend(["---", "", guidance, ""])
            except (FileNotFoundError, ImportError):
                lines.extend(["---", "", "## 🤖 AI 指引", "", "请基于以上素材撰写文章，然后调用 `save_article` 保存。", "", "需要提供：", "1. `title`: 文章标题", "2. `content`: 文章正文（Markdown 格式）", "3. `topic`: 文章主题（可选）", "4. `tags`: 标签列表（可选）", "5. `sources`: 引用源列表（可选，知识卡片路径）", ""])
            if data.get("prompt_style"):
                lines.extend(["---", "", "## 📝 风格模板", "", "请按以下风格调整输出：", "", data["prompt_style"]])
            return "\n".join(lines)
        except Exception as e:
            return f"聚合失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def save_article(title: str, content: str, topic: str = "", tags: list[str] | None = None, sources: list[str] | None = None, publish_to: str = "") -> str:
        """保存文章.

        Args:
            title: 文章标题
            content: 文章内容（Markdown 格式）
            topic: 文章主题
            tags: 标签列表
            sources: 引用源列表（文件路径）
            publish_to: 发布目标（可选：iwiki, wechat_draft）
        """
        try:
            engine = _get_article_engine()
            filepath = engine.save_article(title=title, content=content, topic=topic, tags=tags, sources=sources, publish_to=publish_to)
            return f"✅ 文章已保存\n\n📄 标题: {title}\n📍 主题: {topic or '无'}\n💾 位置: {filepath}\n🏷️ 标签: {', '.join(tags or ['article'])}\n📎 引用: {len(sources or [])} 个源\n"
        except Exception as e:
            return f"保存失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def list_articles(topic: str = "", days: int = 90) -> str:
        """列出已有文章.

        Args:
            topic: 主题过滤
            days: 回溯天数
        """
        try:
            engine = _get_article_engine()
            articles = engine.list_articles(topic=topic, days=days)
            if not articles: return f"最近 {days} 天内没有文章。"
            lines = [f"## 文章列表（最近 {days} 天）", "", "| 日期 | 标题 | 主题 | 标签 |", "|------|------|------|------|"]
            for a in articles:
                tags_str = ", ".join(a.get("tags", [])[:3])
                lines.append(f"| {a['date']} | {a['title'][:30]} | {a.get('topic', '-')} | {tags_str} |")
            lines.extend(["", f"**共 {len(articles)} 篇文章**"])
            return "\n".join(lines)
        except Exception as e:
            return f"获取失败: {type(e).__name__}: {e}"
