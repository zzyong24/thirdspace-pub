"""基础设施：Topic + 统一检索."""

from __future__ import annotations
from typing import Any


def register(mcp, get_config, get_manager):

    @mcp.tool()
    async def list_topics() -> str:
        """列出所有主题及其内容统计."""
        try:
            mgr = get_manager()
            topics = mgr.list_topics()
            if not topics:
                return "未配置任何主题。"

            lines = ["## 可用主题", ""]
            lines.append("| Key | 名称 | 描述 | 内容数 |")
            lines.append("|-----|------|------|--------|")
            for key, topic in topics.items():
                lines.append(f"| `{key}` | {topic.name} | {topic.description[:30]} | {topic.content_count} |")
            lines.append("")
            lines.append(f"**总计**: {len(topics)} 个主题")
            return "\n".join(lines)
        except Exception as e:
            return f"获取主题列表失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def manage_topic(
        action: str,
        topic_key: str | None = None,
        name: str | None = None,
        description: str | None = None,
        keywords: list[str] | None = None,
        parent: str | None = None,
    ) -> str:
        """管理主题 - 创建、更新、删除或查询主题.

        Args:
            action: 操作类型 (create | update | delete | list | suggest_merge | recount)
            topic_key: 主题 key
            name: 主题显示名称
            description: 主题描述
            keywords: 关键词列表
            parent: 父主题 key
        """
        try:
            mgr = get_manager()

            if action == "list":
                return await list_topics()

            elif action == "create":
                if not topic_key or not name:
                    return "❌ 创建主题需要 topic_key 和 name"
                if topic_key in mgr.topics:
                    return f"❌ 主题 '{topic_key}' 已存在"
                topic = mgr.create_topic(
                    key=topic_key, name=name,
                    description=description or f"{name}相关内容",
                    keywords=keywords or [name], parent=parent,
                )
                return f"✅ 主题已创建: {topic_key} ({topic.name})"

            elif action == "update":
                if not topic_key:
                    return "❌ 更新需要 topic_key"
                kwargs: dict[str, Any] = {}
                if name:
                    kwargs["name"] = name
                if description:
                    kwargs["description"] = description
                if keywords:
                    kwargs["keywords"] = keywords
                if parent:
                    kwargs["parent"] = parent
                result = mgr.update_topic(topic_key, **kwargs)
                return f"✅ 主题 '{topic_key}' 已更新" if result else f"❌ 主题 '{topic_key}' 不存在"

            elif action == "delete":
                if not topic_key:
                    return "❌ 删除需要 topic_key"
                ok = mgr.delete_topic(topic_key)
                return f"✅ 主题 '{topic_key}' 已删除" if ok else f"❌ 主题 '{topic_key}' 不存在"

            elif action == "suggest_merge":
                suggestions = mgr.suggest_merge()
                if not suggestions:
                    return "未找到相似主题对。"
                lines = ["## 建议合并的主题", ""]
                for t1, t2, sim in suggestions[:10]:
                    lines.append(f"- `{t1}` ↔ `{t2}` (相似度: {sim:.0%})")
                return "\n".join(lines)

            elif action == "recount":
                counts = mgr.recount_all()
                lines = ["## 内容数量重新统计", ""]
                for k, c in counts.items():
                    lines.append(f"- `{k}`: {c}")
                return "\n".join(lines)

            else:
                return f"❌ 未知操作: {action}"
        except Exception as e:
            return f"操作失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def get_context(topic: str | None = None) -> str:
        """获取指定主题下的所有内容概览（递归搜索所有子目录）.

        Args:
            topic: 主题 key，不传则返回全局概览
        """
        try:
            mgr = get_manager()

            if topic:
                items = mgr.get_topic_items(topic)
                if not items:
                    return f"主题 '{topic}' 暂无内容。"

                lines = [f"## {topic} 主题内容 ({len(items)} 项)", ""]
                lines.append("| 类型 | 标题 | 创建时间 | 来源 |")
                lines.append("|------|------|----------|------|")
                for item in items:
                    title = item.get("title", item.get("file_name", ""))[:40]
                    lines.append(
                        f"| {item.get('type', '-')} | {title} "
                        f"| {item.get('created', '-')[:10]} | {item.get('origin', '-')} |"
                    )
                return "\n".join(lines)

            # 全局概览
            stats = mgr.stats()
            lines = ["## 知识库概览", ""]
            lines.append(f"**总内容数**: {stats['total']}")
            lines.append(f"**主题数**: {stats['topic_count']}")
            lines.append("")

            if stats["by_topic"]:
                lines.append("### 按主题")
                for k, c in stats["by_topic"].items():
                    lines.append(f"- `{k}`: {c}")
                lines.append("")

            if stats["by_type"]:
                lines.append("### 按类型")
                for k, c in stats["by_type"].items():
                    lines.append(f"- `{k}`: {c}")

            return "\n".join(lines)
        except Exception as e:
            return f"获取 Context 失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def query_context(query: str, topics: list[str] | None = None) -> str:
        """跨主题搜索相关内容.

        Args:
            query: 搜索关键词
            topics: 限定搜索的主题列表
        """
        try:
            mgr = get_manager()

            if topics:
                all_results = []
                for t in topics:
                    all_results.extend(mgr.search_items(query, topic=t))
            else:
                all_results = mgr.search_items(query)

            if not all_results:
                return f'未找到与 "{query}" 相关的内容。'

            lines = [f"## 搜索: '{query}'", f"**找到 {len(all_results)} 条匹配**", ""]
            for item in all_results[:10]:
                title = item.get("title", item.get("file_name", "未知"))
                lines.append(f"### {title}")
                lines.append(f"> 主题: {item.get('topic', '-')} | 类型: {item.get('type', '-')} | 来源: {item.get('origin', '-')}")
                if item.get("snippet"):
                    lines.append(f"\n{item['snippet'][:300]}...")
                lines.append("\n---\n")
            return "\n".join(lines)
        except Exception as e:
            return f"搜索失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def search_recent(days: int = 7, topic: str | None = None) -> str:
        """搜索最近 N 天的内容.

        Args:
            days: 搜索最近多少天
            topic: 限定主题
        """
        try:
            mgr = get_manager()
            results = mgr.get_recent(days=days, topic=topic)

            if not results:
                return f"最近 {days} 天内没有新内容。"

            lines = [f"## 最近 {days} 天的内容", f"**找到 {len(results)} 条记录**", ""]
            for item in results:
                title = item.get("title", item.get("file_name", ""))
                lines.append(f"- **{title}** ({item.get('topic', '-')}, {item.get('mtime', '')[:10]})")

            return "\n".join(lines)
        except Exception as e:
            return f"搜索失败: {type(e).__name__}: {e}"
