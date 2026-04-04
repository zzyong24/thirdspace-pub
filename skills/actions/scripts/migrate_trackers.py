#!/usr/bin/env python3
"""一次性迁移脚本：将旧 tracker_*.md 数据迁移到 actions.json.

使用方式:
    cd thirdspace
    python -m skills.actions.scripts.migrate_trackers

或直接运行:
    python skills/actions/scripts/migrate_trackers.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

# 确保能 import action_engine
SCRIPT_DIR = Path(__file__).parent
sys.path.insert(0, str(SCRIPT_DIR))

from action_engine import ActionEngine


def parse_tracker_file(tracker_path: Path) -> list[dict]:
    """解析旧的 tracker_*.md 文件，提取行动项."""
    content = tracker_path.read_text(encoding="utf-8")

    # 从 HTML 注释中提取 JSON 数据
    json_match = re.search(
        r"<!-- action_tracker_data\n(.*?)\n-->",
        content,
        re.DOTALL,
    )
    if not json_match:
        print(f"  ⚠️ 无法解析: {tracker_path.name}（没有 action_tracker_data）")
        return []

    try:
        tracker_data = json.loads(json_match.group(1))
    except json.JSONDecodeError as e:
        print(f"  ⚠️ JSON 解析失败: {tracker_path.name} - {e}")
        return []

    # 解析 frontmatter 获取额外信息
    meta = {}
    fm_match = re.match(r"^---\n(.*?)\n---", content, re.DOTALL)
    if fm_match:
        for line in fm_match.group(1).split("\n"):
            if ":" in line:
                key, _, value = line.partition(":")
                meta[key.strip()] = value.strip().strip('"')

    reflection_file = tracker_data.get("reflection_file", "")
    reflection_title = tracker_data.get("title", "")
    created = tracker_data.get("created", meta.get("created", ""))
    deadline = tracker_data.get("deadline", meta.get("deadline", ""))

    actions = []
    for raw_action in tracker_data.get("actions", []):
        # 推断领域（根据标题关键词）
        title = raw_action.get("title", "")
        domain = _guess_domain(title, raw_action.get("detail", ""))

        action = {
            "title": title,
            "detail": raw_action.get("detail", ""),
            "type": "todo",  # 旧 tracker 都是一次性任务
            "domain": domain,
            "tags": ["migrated"],
            "priority": "medium",
            "source": {
                "type": "reflection",
                "file": reflection_file,
                "label": reflection_title,
            },
            "created_at": _format_datetime(created),
            "due_date": deadline[:10] if deadline else None,
            "status": "done" if raw_action.get("status") == "done" else "pending",
            "completed_at": _format_datetime(raw_action.get("checked_at")) if raw_action.get("status") == "done" else None,
            "done_note": raw_action.get("note", ""),
        }
        actions.append(action)

    return actions


def _guess_domain(title: str, detail: str) -> str:
    """根据标题和描述猜测领域."""
    text = (title + " " + detail).lower()

    creation_keywords = ["视频", "内容", "封面", "标题", "种草", "创作", "故事", "开头", "口播", "写作"]
    thinking_keywords = ["使命", "身份", "反思", "认知", "思考", "模型", "框架"]
    wellness_keywords = ["散步", "觉察", "正念", "运动", "睡眠", "冥想"]

    if any(kw in text for kw in creation_keywords):
        return "creation"
    if any(kw in text for kw in thinking_keywords):
        return "thinking"
    if any(kw in text for kw in wellness_keywords):
        return "wellness"
    return "practice"


def _format_datetime(dt_str: str | None) -> str | None:
    """统一时间格式为 ISO 8601."""
    if not dt_str:
        return None
    # 旧格式: "2026-03-22 01:06:50" → "2026-03-22T01:06:50+08:00"
    dt_str = dt_str.strip()
    if " " in dt_str and "T" not in dt_str:
        dt_str = dt_str.replace(" ", "T") + "+08:00"
    elif "T" in dt_str and "+" not in dt_str:
        dt_str += "+08:00"
    return dt_str


def main():
    # 定位 vault/space 目录
    # 脚本路径: thirdspace/skills/actions/scripts/migrate_trackers.py
    # 目标: moon/vault/space
    thirdspace_root = Path(__file__).parent.parent.parent.parent
    project_root = thirdspace_root.parent  # moon/
    context_dir = project_root / "vault" / "space"
    trackers_dir = context_dir / "crafted" / "reflections" / "trackers"

    if not trackers_dir.exists():
        print("❌ 旧的 trackers 目录不存在，无需迁移。")
        return

    tracker_files = sorted(trackers_dir.glob("tracker_*.md"))
    if not tracker_files:
        print("❌ 没有找到 tracker_*.md 文件，无需迁移。")
        return

    print(f"📂 找到 {len(tracker_files)} 个旧 tracker 文件")
    print()

    # 解析所有旧 tracker
    all_actions = []
    for tf in tracker_files:
        print(f"  📄 解析: {tf.name}")
        actions = parse_tracker_file(tf)
        print(f"     → {len(actions)} 个行动项")
        all_actions.extend(actions)

    print(f"\n📊 共提取 {len(all_actions)} 个行动项")

    if not all_actions:
        print("⚠️ 没有提取到行动项，跳过迁移。")
        return

    # 导入到新系统
    engine = ActionEngine(context_dir)
    result = engine.import_actions(all_actions)
    print(f"\n{result['message']}")
    print(f"📋 actions.json 总行动数: {result['total']}")

    # 删除旧文件
    print("\n🗑️  清理旧 tracker 文件...")
    for tf in tracker_files:
        tf.unlink()
        print(f"  ❌ 已删除: {tf.name}")

    # 如果 trackers 目录空了，也删掉
    remaining = list(trackers_dir.iterdir())
    if not remaining:
        trackers_dir.rmdir()
        print(f"  ❌ 已删除空目录: trackers/")

    print("\n✅ 迁移完成！")
    print(f"📄 新数据文件: {engine.actions_file}")
    print(f"📋 看板文件: {engine.board_file}")


if __name__ == "__main__":
    main()
