#!/usr/bin/env python3
"""每日定时推送脚本 — 飞书消息卡片模式（可更新，不堆积）.

用法：
    python scripts/daily_push.py morning   # 推送每日简报（建议 9:00）
    python scripts/daily_push.py evening   # 推送晚间日记提醒（建议 22:00）

推送方式：
    - 首次推送：发送新的消息卡片，记录 message_id
    - 后续推送：更新同一张卡片（同类型每天只占一条消息）
"""

from __future__ import annotations

import json
import subprocess
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

# 将 thirdspace 工程根加入 path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))
sys.path.insert(0, str(PROJECT_ROOT / "skills" / "roles" / "scripts"))

from ts.config import load_config  # noqa: E402
from role_engine import RoleEngine  # noqa: E402

CONFIG = load_config(PROJECT_ROOT / "config.yaml")
LARK_CLI = CONFIG.tools.lark_cli_path
LARK_USER_ID = CONFIG.tools.lark_user_id

# 记录 message_id 的文件（每天的卡片 ID）
CARD_STATE_DIR = Path.home() / ".local" / "share" / "thirdspace-push"
CARD_STATE_DIR.mkdir(parents=True, exist_ok=True)


def _get_tenant_token() -> str:
    """获取飞书 tenant_access_token."""
    payload = json.dumps({
        "app_id": CONFIG.feishu.app_id,
        "app_secret": CONFIG.feishu.app_secret,
    }).encode()
    req = urllib.request.Request(
        "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read())
        return data["tenant_access_token"]


def _build_card(title: str, content: str, template: str = "blue") -> str:
    """构建飞书消息卡片 JSON."""
    card = {
        "config": {"wide_screen_mode": True},
        "header": {
            "title": {"tag": "plain_text", "content": title},
            "template": template,
        },
        "elements": [
            {"tag": "markdown", "content": content},
            {"tag": "hr"},
            {"tag": "markdown", "content": f"_更新于 {datetime.now().strftime('%H:%M')}_"},
        ],
    }
    return json.dumps(card, ensure_ascii=False)


def _get_card_id(mode: str) -> str | None:
    """获取已发送的卡片 message_id."""
    state_file = CARD_STATE_DIR / f"{mode}.json"
    if state_file.exists():
        data = json.loads(state_file.read_text(encoding="utf-8"))
        return data.get("message_id")
    return None


def _save_card_id(mode: str, message_id: str) -> None:
    """保存卡片 message_id."""
    state_file = CARD_STATE_DIR / f"{mode}.json"
    state_file.write_text(
        json.dumps({"message_id": message_id, "updated": datetime.now().isoformat()}, ensure_ascii=False),
        encoding="utf-8",
    )


def _update_card(message_id: str, card_json: str) -> bool:
    """通过飞书 API 更新已有卡片."""
    try:
        token = _get_tenant_token()
        payload = json.dumps({
            "msg_type": "interactive",
            "content": card_json,
        }).encode()
        req = urllib.request.Request(
            f"https://open.feishu.cn/open-apis/im/v1/messages/{message_id}",
            data=payload,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            method="PATCH",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            result = json.loads(resp.read())
            return result.get("code") == 0
    except Exception as e:
        print(f"⚠️ 卡片更新失败: {e}", file=sys.stderr)
        return False


def _send_new_card(card_json: str) -> str | None:
    """发送新卡片，返回 message_id."""
    try:
        cmd = [
            LARK_CLI, "im", "+messages-send",
            "--as", "bot",
            "--user-id", LARK_USER_ID,
            "--msg-type", "interactive",
            "--content", card_json,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if result.returncode == 0:
            data = json.loads(result.stdout)
            return data.get("data", {}).get("message_id")
    except Exception as e:
        print(f"❌ 发送新卡片失败: {e}", file=sys.stderr)
    return None


def push_card(mode: str, title: str, content: str, template: str = "blue") -> dict:
    """推送消息卡片（新发或更新已有）."""
    card_json = _build_card(title, content, template)

    # 尝试更新已有卡片
    existing_id = _get_card_id(mode)
    if existing_id:
        if _update_card(existing_id, card_json):
            print(f"✅ 卡片已更新: {existing_id}")
            return {"message": f"卡片已更新: {existing_id}"}
        else:
            print("⚠️ 更新失败，发送新卡片")

    # 发送新卡片
    new_id = _send_new_card(card_json)
    if new_id:
        _save_card_id(mode, new_id)
        print(f"✅ 新卡片已发送: {new_id}")
        return {"message": f"新卡片已发送: {new_id}"}

    return {"error": "推送失败"}


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] not in ("morning", "evening"):
        print("用法: python scripts/daily_push.py morning|evening")
        sys.exit(1)

    mode = sys.argv[1]

    # 加载配置，用 engine 生成内容
    config = load_config(PROJECT_ROOT / "config.yaml")
    engine = RoleEngine(
        context_dir=Path(config.sync.context_dir),
        tools_config=config.tools,
    )

    if mode == "morning":
        title = f"☀️ 每日简报 · {datetime.now().strftime('%m/%d %A')}"
        content = _generate_morning_content(engine)
        push_result = push_card("morning", title, content, "blue")
    else:
        title = f"🌙 晚间提醒 · {datetime.now().strftime('%m/%d')}"
        content = _generate_evening_content()
        push_result = push_card("evening", title, content, "purple")

    if "error" in push_result:
        print(f"❌ 卡片推送失败: {push_result['error']}", file=sys.stderr)
        sys.exit(1)
    else:
        print(f"✅ {push_result.get('message', '推送成功')}")


def _generate_morning_content(engine: RoleEngine) -> str:
    """生成早间简报卡片内容."""
    import re
    now = datetime.now()
    today_str = now.strftime("%Y-%m-%d")
    lines = [f"**{now.strftime('%Y-%m-%d %A')}**\n"]

    # 读取待办
    todos_file = Path(CONFIG.sync.context_dir) / "crafted" / "actions" / "todos.md"
    if todos_file.exists():
        content = todos_file.read_text(encoding="utf-8")
        overdue = []
        pending = []
        # Obsidian Tasks format: - [ ] Task 📅 2026-03-25
        due_pattern = re.compile(r"📅\s*(\d{4}-\d{2}-\d{2})")
        for line in content.split("\n"):
            m = re.match(r"- \[ \] (.+)", line)
            if m:
                task_text = m.group(1)
                due_match = due_pattern.search(task_text)
                if due_match:
                    due_date = due_match.group(1)
                    if due_date < today_str:
                        days_overdue = (now - datetime.strptime(due_date, "%Y-%m-%d")).days
                        # Strip the due date marker for cleaner display
                        clean_text = due_pattern.sub("", task_text).strip()
                        overdue.append((days_overdue, f"⚠️ [过期 {days_overdue} 天] {clean_text}"))
                    else:
                        pending.append(f"☐ {task_text}")
                else:
                    pending.append(f"☐ {task_text}")

        # Sort overdue by days (most overdue first)
        overdue.sort(key=lambda x: x[0], reverse=True)

        if overdue:
            lines.append(f"**🚨 过期待办（{len(overdue)} 项）**")
            lines.extend(item[1] for item in overdue[:5])
            lines.append("")
        if pending:
            lines.append("**📋 待办事项**")
            lines.extend(pending[:5])
            lines.append("")

    # 读取最近 worklog
    worklog_dir = Path(CONFIG.sync.context_dir) / "crafted" / "work" / "worklog"
    if worklog_dir.exists():
        recent = sorted(worklog_dir.rglob("*.md"), reverse=True)[:1]
        if recent:
            wl = recent[0].read_text(encoding="utf-8")
            lines.append("**📝 昨日记录**")
            # 提取重点记录（跳过 frontmatter 和表格）
            in_frontmatter = False
            in_table = False
            count = 0
            for wl_line in wl.split("\n"):
                if wl_line.strip() == "---":
                    in_frontmatter = not in_frontmatter
                    continue
                if in_frontmatter:
                    continue
                # 跳过表格（容易截断）
                if wl_line.strip().startswith("|"):
                    in_table = True
                    continue
                if in_table and not wl_line.strip().startswith("|"):
                    in_table = False
                if in_table:
                    continue
                # 只取有意义的行
                stripped = wl_line.strip()
                if stripped and stripped != "---" and not stripped.startswith("#"):
                    lines.append(stripped)
                    count += 1
                    if count >= 5:
                        break
            lines.append("")

    lines.append("_开启高效的一天！_")
    return "\n".join(lines)


def _generate_evening_content() -> str:
    """生成晚间提醒卡片内容."""
    return (
        "**今天辛苦了 💪**\n\n"
        "睡前花 3 分钟想想：\n"
        "1. 今天做了什么有价值的事？\n"
        "2. 有什么想法值得记下来？\n"
        "3. 明天最重要的一件事是什么？\n\n"
        "_记录到知识库，让复利滚起来。_"
    )


if __name__ == "__main__":
    main()
