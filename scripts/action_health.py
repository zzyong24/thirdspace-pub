#!/usr/bin/env python3
"""行动健康检查 — 解析 todos.md 并生成过期/缺期建议.

每日检查：
1. 解析所有 open actions（- [ ]）
2. 提取截止日期（📅 YYYY-MM-DD）
3. 分类：严重过期 / 轻微过期 / 无截止日
4. 飞书推送建议

用法：
    python scripts/action_health.py              # 正常运行（推送飞书）
    python scripts/action_health.py --dry-run     # 只打印，不推送
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

# --------------------------------------------------------------------------- #
# Paths & Config
# --------------------------------------------------------------------------- #
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from ts.config import load_config  # noqa: E402

CONFIG = load_config(PROJECT_ROOT / "config.yaml")
VAULT_SPACE = Path(CONFIG.sync.context_dir)
LARK_CLI = CONFIG.tools.lark_cli_path

TODOS_FILE = VAULT_SPACE / "crafted" / "actions" / "todos.md"
PRODUCT_STATUS_FILE = VAULT_SPACE / "crafted" / "roadmap" / "product-status.md"


# --------------------------------------------------------------------------- #
# Data structures
# --------------------------------------------------------------------------- #
class Action:
    """一条待办事项."""

    def __init__(self, text: str, due_date: datetime | None, raw_line: str):
        self.text = text
        self.due_date = due_date
        self.raw_line = raw_line

    @property
    def overdue_days(self) -> int | None:
        if self.due_date is None:
            return None
        delta = (datetime.now() - self.due_date).days
        return delta if delta > 0 else None


# --------------------------------------------------------------------------- #
# Parsing
# --------------------------------------------------------------------------- #
def parse_todos() -> list[Action]:
    """解析 todos.md 中的 open actions."""
    if not TODOS_FILE.exists():
        print(f"⚠️ todos.md 不存在: {TODOS_FILE}", file=sys.stderr)
        return []

    content = TODOS_FILE.read_text(encoding="utf-8")
    actions: list[Action] = []

    for line in content.split("\n"):
        # 匹配 open action: - [ ] ...
        m = re.match(r"^- \[ \] (.+)$", line.strip())
        if not m:
            continue

        action_text = m.group(1)

        # 提取截止日期: 📅 YYYY-MM-DD
        due_match = re.search(r"📅\s*(\d{4}-\d{2}-\d{2})", action_text)
        due_date = None
        if due_match:
            try:
                due_date = datetime.strptime(due_match.group(1), "%Y-%m-%d")
            except ValueError:
                pass

        # 清理 action 文本（去掉 tags 和日期，保留核心描述）
        clean_text = re.sub(r"\s*#\S+", "", action_text)
        clean_text = re.sub(r"\s*📅\s*\d{4}-\d{2}-\d{2}", "", clean_text)
        clean_text = clean_text.strip()

        actions.append(Action(text=clean_text, due_date=due_date, raw_line=line))

    return actions


# --------------------------------------------------------------------------- #
# Report generation
# --------------------------------------------------------------------------- #
def generate_report(actions: list[Action]) -> str | None:
    """生成行动健康报告. 全部健康时返回 None."""
    today = datetime.now()
    severe: list[tuple[Action, int]] = []    # > 14 天过期
    moderate: list[tuple[Action, int]] = []  # 3-14 天过期
    no_due: list[Action] = []                # 无截止日

    for action in actions:
        if action.due_date is None:
            no_due.append(action)
        elif action.overdue_days is not None:
            if action.overdue_days > 14:
                severe.append((action, action.overdue_days))
            elif action.overdue_days >= 3:
                moderate.append((action, action.overdue_days))

    if not severe and not moderate and not no_due:
        return None

    lines = ["⚠️ **行动健康检查**\n"]

    if severe:
        lines.append("**过期 > 14 天 (建议放弃/重评):**")
        for action, days in sorted(severe, key=lambda x: x[1], reverse=True):
            lines.append(f"- {action.text} (过期 {days} 天)")
        lines.append("")

    if moderate:
        lines.append("**过期 3-14 天 (建议改期):**")
        for action, days in sorted(moderate, key=lambda x: x[1], reverse=True):
            new_date = (today + timedelta(days=7)).strftime("%Y-%m-%d")
            lines.append(f"- {action.text} (过期 {days} 天 → 建议改至 {new_date})")
        lines.append("")

    if no_due:
        lines.append("**无截止日 (需要设置截止日):**")
        for action in no_due:
            lines.append(f"- {action.text}")
        lines.append("")

    # 统计摘要
    total = len(actions)
    healthy = total - len(severe) - len(moderate) - len(no_due)
    lines.append(f"📊 共 {total} 条待办 | ✅ 健康 {healthy} | ⚠️ 需关注 {len(severe) + len(moderate) + len(no_due)}")

    return "\n".join(lines)


def send_lark(content: str) -> None:
    """通过 lark-cli 发送飞书消息."""
    import json as _json
    # lark-cli text msg requires --content with JSON format: {"text": "..."}
    text_json = _json.dumps({"text": content})
    cmd = [
        LARK_CLI, "im", "+messages-send",
        "--as", "bot",
        "--user-id", CONFIG.tools.lark_user_id,
        "--msg-type", "text",
        "--content", text_json,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if result.returncode != 0:
        print(f"❌ 飞书推送失败: {result.stderr}", file=sys.stderr)
        sys.exit(1)
    print("✅ 飞书推送成功")


def main() -> None:
    parser = argparse.ArgumentParser(description="行动健康检查")
    parser.add_argument("--dry-run", action="store_true", help="只打印，不推送飞书")
    args = parser.parse_args()

    actions = parse_todos()
    if not actions:
        print("📋 没有找到待办事项")
        return

    report = generate_report(actions)

    if report is None:
        msg = "✅ 所有行动项健康，无需关注"
        if args.dry_run:
            print(msg)
        else:
            send_lark(msg)
        return

    if args.dry_run:
        print(report)
    else:
        send_lark(report)


if __name__ == "__main__":
    main()
