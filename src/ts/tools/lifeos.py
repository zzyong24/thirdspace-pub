"""LifeOS：人际建模与事件决策."""
from __future__ import annotations
import json
from pathlib import Path

def register(mcp, get_config, get_manager):
    from ts.tools._helpers import LIFEOS_SKILL_DIR

    def _get_lifeos_engine():
        try:
            from lifeos_engine import LifeOSEngine
        except ImportError:
            import importlib.util
            path = LIFEOS_SKILL_DIR / "lifeos_engine.py"
            if not path.exists():
                raise ImportError("无法加载 lifeos_engine")
            spec = importlib.util.spec_from_file_location("lifeos_engine", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            LifeOSEngine = module.LifeOSEngine
        config = get_config()
        return LifeOSEngine(raw_dir=Path(config.sync.raw_dir), context_dir=Path(config.sync.context_dir))

    @mcp.tool()
    async def manage_people(action: str, person_id: str | None = None, data: str | None = None) -> str:
        """管理人物画像.

        Args:
            action: list | get | add | update | delete | search
            person_id: 人物 ID
            data: JSON 数据
        """
        try:
            engine = _get_lifeos_engine()
            if action == "list": return engine.list_people()
            elif action == "get":
                if not person_id: return "❌ 需要 person_id"
                return engine.get_person(person_id)
            elif action == "add":
                if not data: return "❌ 需要 data"
                return engine.add_person(json.loads(data) if isinstance(data, str) else data)
            elif action == "update":
                if not person_id or not data: return "❌ 需要 person_id 和 data"
                return engine.update_person(person_id, json.loads(data) if isinstance(data, str) else data)
            elif action == "delete":
                if not person_id: return "❌ 需要 person_id"
                return engine.delete_person(person_id)
            elif action == "search": return engine.search_people(data or person_id or "")
            else: return f"❌ 未知操作: {action}"
        except Exception as e: return f"操作失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def create_event(title: str, description: str, domain: str = "work", event_type: str = "routine", urgency: str = "medium", people: list[str] | None = None, emotion: str = "平静") -> str:
        """创建事件.

        Args:
            title: 事件标题
            description: 详细描述
            domain: work | life
            event_type: 事件类型
            urgency: high | medium | low
            people: 关联人物 ID 列表
            emotion: 情绪状态
        """
        try: return _get_lifeos_engine().create_event(title=title, description=description, domain=domain, event_type=event_type, urgency=urgency, people=people, emotion=emotion)
        except Exception as e: return f"创建失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def analyze_event(event_path: str) -> str:
        """读取事件上下文，准备 AI 分析.

        Args:
            event_path: 事件文件路径
        """
        try: return _get_lifeos_engine().analyze_event(event_path)
        except Exception as e: return f"读取失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def save_event_analysis(event_path: str, section: str, content: str) -> str:
        """保存事件分析到指定章节.

        Args:
            event_path: 事件文件路径
            section: 章节名
            content: 分析内容
        """
        try: return _get_lifeos_engine().save_event_analysis(event_path, section, content)
        except Exception as e: return f"保存失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def review_event(event_path: str) -> str:
        """读取事件完整上下文，准备复盘.

        Args:
            event_path: 事件文件路径
        """
        try: return _get_lifeos_engine().review_event(event_path)
        except Exception as e: return f"读取失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def search_events(query: str | None = None, event_type: str | None = None, domain: str | None = None, people: list[str] | None = None, status: str | None = None, days: int | None = None) -> str:
        """搜索历史事件.

        Args:
            query: 关键词
            event_type: 事件类型
            domain: work | life
            people: 关联人物
            status: 状态
            days: 最近 N 天
        """
        try: return _get_lifeos_engine().search_events(query=query, event_type=event_type, domain=domain, people=people, status=status, days=days)
        except Exception as e: return f"搜索失败: {type(e).__name__}: {e}"
