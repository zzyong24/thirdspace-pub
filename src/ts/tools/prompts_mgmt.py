"""Prompt 管理."""
from __future__ import annotations
from pathlib import Path

def register(mcp, get_config, get_manager):

    @mcp.tool()
    async def manage_prompt(
        action: str, category: str | None = None, name: str | None = None,
        content: str | None = None, new_category: str | None = None, new_name: str | None = None,
    ) -> str:
        """管理 Prompt 库.

        Args:
            action: list | get | add | update | delete | move | list_categories | add_category
            category: 分类目录名
            name: prompt 文件名（不含 .md）
            content: prompt 内容
            new_category: 目标分类
            new_name: 新名称
        """
        try:
            config = get_config()
            prompts_dir = Path(config.sync.context_dir) / "crafted" / "prompts"
            prompts_dir.mkdir(parents=True, exist_ok=True)

            if action == "list":
                categories = sorted([d for d in prompts_dir.iterdir() if d.is_dir() and not d.name.startswith(".")], key=lambda d: d.name)
                if not categories:
                    return "📂 Prompt 库为空。"
                lines = ["## Prompt 库", ""]
                total = 0
                for cat_dir in categories:
                    files = sorted(cat_dir.glob("*.md"))
                    total += len(files)
                    lines.append(f"### 📁 {cat_dir.name} ({len(files)})")
                    for f in files:
                        lines.append(f"- {f.stem}")
                    lines.append("")
                lines.insert(1, f"共 {len(categories)} 个分类，{total} 个 prompt\n")
                return "\n".join(lines)

            elif action == "list_categories":
                categories = sorted([d for d in prompts_dir.iterdir() if d.is_dir() and not d.name.startswith(".")])
                if not categories:
                    return "📂 暂无分类。"
                lines = ["## Prompt 分类", "", "| 分类 | 数量 |", "|------|------|"]
                for d in categories:
                    lines.append(f"| {d.name} | {len(list(d.glob('*.md')))} |")
                return "\n".join(lines)

            elif action == "add_category":
                if not new_category:
                    return "❌ 需要 new_category"
                if not all(c.isascii() for c in new_category):
                    return "❌ 分类名必须英文 kebab-case"
                cat_dir = prompts_dir / new_category
                if cat_dir.exists():
                    return f"❌ 分类 '{new_category}' 已存在"
                cat_dir.mkdir(parents=True, exist_ok=True)
                return f"✅ 分类 '{new_category}' 已创建"

            elif action == "get":
                if not category or not name:
                    return "❌ 需要 category 和 name"
                filepath = prompts_dir / category / f"{name}.md"
                if not filepath.exists():
                    cat_dir = prompts_dir / category
                    if not cat_dir.exists():
                        return f"❌ 分类 '{category}' 不存在"
                    matches = [f for f in cat_dir.glob("*.md") if name.lower() in f.stem.lower()]
                    if matches:
                        filepath = matches[0]
                    else:
                        return f"❌ 未找到 '{name}'"
                return f"## {filepath.stem}\n**分类**: {category}\n\n---\n\n{filepath.read_text(encoding='utf-8')}"

            elif action == "add":
                if not category or not name or not content:
                    return "❌ 需要 category, name, content"
                if not all(c.isascii() for c in category):
                    return "❌ 分类名必须英文 kebab-case"
                cat_dir = prompts_dir / category
                cat_dir.mkdir(parents=True, exist_ok=True)
                filepath = cat_dir / f"{name}.md"
                if filepath.exists():
                    return f"❌ '{name}' 已存在，用 update"
                filepath.write_text(content, encoding="utf-8")
                mgr = get_manager()
                mgr.ensure_topic("prompts", "Prompts 工具库", "高质量 Prompt 集合")
                mgr._increment_count("prompts")
                return f"✅ Prompt 已添加: {category}/{name}"

            elif action == "update":
                if not category or not name or not content:
                    return "❌ 需要 category, name, content"
                filepath = prompts_dir / category / f"{name}.md"
                if not filepath.exists():
                    return f"❌ '{name}' 不存在"
                filepath.write_text(content, encoding="utf-8")
                return f"✅ Prompt 已更新: {category}/{name}"

            elif action == "delete":
                if not category or not name:
                    return "❌ 需要 category 和 name"
                filepath = prompts_dir / category / f"{name}.md"
                if not filepath.exists():
                    return f"❌ '{name}' 不存在"
                filepath.unlink()
                return f"✅ Prompt 已删除: {category}/{name}"

            elif action == "move":
                if not category or not name or not new_category:
                    return "❌ 需要 category, name, new_category"
                if not all(c.isascii() for c in new_category):
                    return "❌ 目标分类必须英文"
                src = prompts_dir / category / f"{name}.md"
                if not src.exists():
                    return f"❌ '{name}' 不存在"
                dest_dir = prompts_dir / new_category
                dest_dir.mkdir(parents=True, exist_ok=True)
                dest_name = new_name or name
                dest = dest_dir / f"{dest_name}.md"
                if dest.exists():
                    return f"❌ 目标已存在: {new_category}/{dest_name}"
                src.rename(dest)
                return f"✅ 已移动: {category}/{name} → {new_category}/{dest_name}"

            else:
                return f"❌ 未知操作: {action}"
        except Exception as e:
            return f"操作失败: {type(e).__name__}: {e}"
