"""MVP 项目文档."""
from __future__ import annotations
from pathlib import Path

def register(mcp, get_config, get_manager):
    from ts.items.manager import Item
    from ts.tools._helpers import MVP_SKILL_DIR

    @mcp.tool()
    async def generate_project_doc(project_path: str) -> str:
        """扫描项目目录，返回原始数据给 AI 生成文档.

        Args:
            project_path: 项目根目录绝对路径
        """
        try:
            project = Path(project_path).resolve()
            if not project.is_dir():
                return f"错误: 目录不存在 - {project_path}"
            try:
                from scanner import ProjectScanner
            except ImportError:
                import importlib.util
                path = MVP_SKILL_DIR / "scanner.py"
                if not path.exists():
                    return "错误: 无法加载 scanner 模块"
                spec = importlib.util.spec_from_file_location("scanner", path)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                ProjectScanner = module.ProjectScanner
            scanner = ProjectScanner()
            data = scanner.scan(project_path)
            readme_content = ""
            for name in ["README.md", "readme.md"]:
                rp = project / name
                if rp.exists():
                    readme_content = rp.read_text(encoding="utf-8")[:6000]
                    break
            return f"""✅ 项目扫描完成

📦 名称: {data['project_name']}
🛠️ 技术栈: {data['tech_stack_display']}

---
⚡ 请生成项目文档后调用 save_project_doc 保存。

【扫描数据】
项目: {data['project_name']}
描述: {data['one_liner']}
技术栈: {data['tech_stack_display']}
目录结构:
```
{data['directory_tree']}
```
{('【README】' + chr(10) + readme_content) if readme_content else ''}
---
元数据:
- project_name: {data['project_name']}
- project_path: {data['local_path']}
"""
        except Exception as e:
            return f"扫描失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def save_project_doc(project_name: str, project_path: str, content: str) -> str:
        """保存 AI 生成的项目文档.

        Args:
            project_name: 项目名称
            project_path: 项目路径
            content: 文档内容
        """
        try:
            mgr = get_manager()
            item = Item(
                title=project_name, content=content, topic="project",
                origin="crafted", source="mcp", extra={"project_path": project_path},
            )
            filepath = mgr.save_item(item)
            return f"✅ 项目文档已保存\n📦 项目: {project_name}\n💾 位置: {filepath}"
        except Exception as e:
            return f"❌ 保存失败: {type(e).__name__}: {e}"
