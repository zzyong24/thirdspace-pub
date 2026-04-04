"""Ship-Learn-Next 计划."""
from __future__ import annotations
from datetime import datetime
from pathlib import Path

def register(mcp, get_config, get_manager):
    from ts.items.manager import Item
    from ts.tools._helpers import SKILL_DIR

    @mcp.tool()
    async def create_ship_plan(topic: str, focus: str | None = None, duration_weeks: int = 4) -> str:
        """基于知识库内容创建 Ship-Learn-Next 实践计划.

        第一步：从知识库读取相关内容，返回给 AI。
        AI 生成计划后调用 save_ship_plan 保存。

        Args:
            topic: 知识来源主题 key
            focus: 关注方向
            duration_weeks: 计划周期
        """
        try:
            mgr = get_manager()
            if topic not in mgr.topics:
                available = ", ".join(mgr.topics.keys())
                return f"主题 '{topic}' 不存在。可用: {available}"
            items = mgr.list_items(topic=topic, limit=10)
            knowledge_pieces = []
            for meta in items:
                try:
                    content = Path(meta["file_path"]).read_text(encoding="utf-8")
                    if focus:
                        lines = content.split("\n")
                        relevant = [l for l in lines if focus.lower() in l.lower()]
                        if relevant:
                            knowledge_pieces.append(f"--- {meta['file_name']} ---\n" + "\n".join(relevant[:15]))
                    else:
                        knowledge_pieces.append(f"--- {meta['file_name']} ---\n" + content[:2000])
                except Exception:
                    continue
            if not knowledge_pieces:
                return f"主题 '{topic}' 暂无内容。"
            all_knowledge = "\n\n".join(knowledge_pieces)[:8000]
            plan_name = focus or f"{topic}学习实践"
            return f"""✅ 知识素材已准备

📍 主题: {topic}
🎯 方向: {focus or '全主题'}
📅 周期: {duration_weeks} 周
📄 素材: {len(knowledge_pieces)} 篇

---
⚡ 请基于以下素材生成 Ship-Learn-Next 计划，然后调用 save_ship_plan 保存。

需要生成：
1. plan_name, learning_goal, expected_outcomes
2. weeks: 每周包含 theme, ship_task, ship_criteria, learn_prompts

---
【素材开始】

{all_knowledge}

【素材结束】

---
元数据:
- plan_name: {plan_name}
- source_topic: {topic}
- duration_weeks: {duration_weeks}
"""
        except Exception as e:
            return f"读取失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def save_ship_plan(plan_name: str, source_topic: str, learning_goal: str, expected_outcomes: list[str], weeks: list[dict], duration_weeks: int = 4) -> str:
        """保存 AI 生成的 Ship-Learn-Next 计划.

        Args:
            plan_name: 计划名称
            source_topic: 来源主题
            learning_goal: 学习目标
            expected_outcomes: 预期成果
            weeks: 每周计划
            duration_weeks: 周数
        """
        try:
            from datetime import timedelta
            mgr = get_manager()
            now = datetime.now()
            lines = [f"# Ship-Learn-Next Plan - {plan_name}", "", "## 学习目标", "", learning_goal, "", "## 预期成果", ""]
            for outcome in expected_outcomes:
                lines.append(f"- {outcome}")
            lines.extend(["", "## 迭代计划", ""])
            for i, week in enumerate(weeks):
                week_num = i + 1
                start = now + timedelta(days=i * 7)
                end = start + timedelta(days=6)
                lines.extend([
                    f"### Week {week_num}: {week.get('theme', f'第{week_num}轮')}",
                    f"**周期**: {start.strftime('%m/%d')} - {end.strftime('%m/%d')}", "",
                    f"**🚀 SHIP**: {week.get('ship_task', '')}", "",
                    f"**✅ 验收**: {week.get('ship_criteria', '')}", "",
                    "**📝 LEARN**:",
                ])
                for prompt in week.get("learn_prompts", []):
                    lines.append(f"- [ ] {prompt}")
                lines.extend(["", "**⏭️ NEXT**: 基于反思调整下周方案", "", "---", ""])
            item = Item(
                title=plan_name, content="\n".join(lines), item_type="plan",
                topic=source_topic, origin="crafted", source="mcp",
                extra={"plan_type": "ship-learn-next", "duration_weeks": str(duration_weeks)},
            )
            filepath = mgr.save_item(item)
            return f"""✅ 计划已保存

📄 计划: {plan_name}
📍 主题: {source_topic}
📅 周期: {duration_weeks} 周
💾 位置: {filepath}
"""
        except Exception as e:
            return f"❌ 保存失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def track_iteration(plan_id: str, week: int, ship_result: str, learn_reflection: str, next_adjustment: str = "") -> str:
        """记录 Ship-Learn-Next 迭代执行结果.

        Args:
            plan_id: 计划 ID 或名称
            week: 周次
            ship_result: 交付物描述
            learn_reflection: 反思内容
            next_adjustment: 调整建议
        """
        try:
            try:
                from tracker import IterationTracker
            except ImportError:
                import importlib.util
                tracker_path = SKILL_DIR / "tracker.py"
                if not tracker_path.exists():
                    return "错误: 无法加载 tracker 模块"
                spec = importlib.util.spec_from_file_location("tracker", tracker_path)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                IterationTracker = module.IterationTracker
            config = get_config()
            plans_dir = Path(config.sync.context_dir) / "crafted"
            tracker = IterationTracker(plans_dir=plans_dir)
            result = tracker.track_iteration(
                plan_id=plan_id, week=week, ship_result=ship_result,
                learn_reflection=learn_reflection, next_adjustment=next_adjustment,
            )
            if "error" in result:
                return f"记录失败: {result['error']}"
            return f"✅ Week {week} 已记录\n**SHIP**: {ship_result[:80]}...\n**LEARN**: {learn_reflection[:80]}..."
        except Exception as e:
            return f"记录失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def list_ship_plans() -> str:
        """列出所有 Ship-Learn-Next 计划."""
        try:
            mgr = get_manager()
            all_plans = []
            for origin in ("crafted", "found"):
                base = mgr.space_dir / origin
                if not base.exists():
                    continue
                for topic_dir in base.iterdir():
                    if not topic_dir.is_dir():
                        continue
                    plans_dir = topic_dir / "plans"
                    if plans_dir.exists():
                        for md_file in plans_dir.rglob("*.md"):
                            meta = mgr._parse_frontmatter(md_file)
                            meta["file_path"] = str(md_file)
                            meta["file_name"] = md_file.name
                            try:
                                text = md_file.read_text(encoding="utf-8")
                                for line in text.split("\n"):
                                    if line.startswith("# "):
                                        meta["title"] = line[2:].strip()
                                        break
                            except Exception:
                                pass
                            all_plans.append(meta)
            items = all_plans
            if not items:
                return "暂无计划。使用 `create_ship_plan` 创建。"
            lines = ["## Ship-Learn-Next 计划", ""]
            for item in items:
                title = item.get("title", item.get("file_name", ""))
                lines.append(f"- **{title}** (主题: {item.get('topic', '-')}, {item.get('created', '')[:10]})")
            return "\n".join(lines)
        except Exception as e:
            return f"获取失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def export_plan_to_ppt(plan_id: str, style: str = "snoopy") -> str:
        """将计划导出为 PPT.

        Args:
            plan_id: 计划 ID
            style: 视觉风格
        """
        try:
            try:
                from exporter import PlanExporter
            except ImportError:
                import importlib.util
                path = SKILL_DIR / "exporter.py"
                if not path.exists():
                    return "错误: 无法加载 exporter 模块"
                spec = importlib.util.spec_from_file_location("exporter", path)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                PlanExporter = module.PlanExporter
            config = get_config()
            plans_dir = Path(config.sync.context_dir) / "crafted"
            exporter = PlanExporter(plans_dir=plans_dir)
            result = exporter.export_to_ppt(plan_id=plan_id, style=style)
            if "error" in result:
                return f"导出失败: {result['error']}"
            if result.get("success"):
                return f"✅ PPT 已导出: {result['output_file']}\n页数: {result['slide_count']}"
            return "导出失败"
        except Exception as e:
            return f"导出失败: {type(e).__name__}: {e}"
