#!/usr/bin/env python3
"""知识飞轮健康检查 — 卡片 → 反思 → 文章 转化率监控.

每日检查：
1. 最近 7 天的卡片 / 反思 / 文章数量
2. 超过 14 天未反思的卡片
3. 飞书推送摘要

用法：
    python scripts/flywheel_check.py              # 正常运行（推送飞书）
    python scripts/flywheel_check.py --dry-run     # 只打印，不推送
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

FOUND_DIR = VAULT_SPACE / "found"
REFLECTIONS_DIR = VAULT_SPACE / "crafted" / "reflections"
WRITING_DIR = VAULT_SPACE / "crafted" / "writing"


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _parse_created(file: Path) -> datetime | None:
    """从 frontmatter 提取 created 日期."""
    try:
        text = file.read_text(encoding="utf-8")
    except Exception:
        return None
    m = re.search(r'^created:\s*["\']?(\d{4}-\d{2}-\d{2})', text, re.MULTILINE)
    if m:
        try:
            return datetime.strptime(m.group(1), "%Y-%m-%d")
        except ValueError:
            pass
    return None


def _extract_title(file: Path) -> str:
    """从 frontmatter 的 title 字段或文件名提取标题."""
    try:
        text = file.read_text(encoding="utf-8")
        m = re.search(r'^title:\s*["\']?(.+?)["\']?\s*$', text, re.MULTILINE)
        if m:
            return m.group(1).strip()
    except Exception:
        pass
    return file.stem


def _find_md_files(directory: Path) -> list[Path]:
    """递归查找所有 .md 文件."""
    if not directory.exists():
        return []
    return list(directory.rglob("*.md"))


def _count_recent(files: list[Path], days: int) -> list[Path]:
    """筛选 created 在最近 N 天内的文件."""
    cutoff = datetime.now() - timedelta(days=days)
    result = []
    for f in files:
        created = _parse_created(f)
        if created and created >= cutoff:
            result.append(f)
    return result


def _find_unreflected_cards(card_files: list[Path], reflection_files: list[Path], min_age_days: int) -> list[tuple[Path, int]]:
    """找出超过 min_age_days 天且未被任何反思引用的卡片."""
    cutoff = datetime.now() - timedelta(days=min_age_days)

    # 预读所有反思文件内容
    reflection_contents: list[str] = []
    for rf in reflection_files:
        try:
            reflection_contents.append(rf.read_text(encoding="utf-8"))
        except Exception:
            continue

    unreflected: list[tuple[Path, int]] = []
    for card in card_files:
        created = _parse_created(card)
        if not created or created > cutoff:
            continue
        age_days = (datetime.now() - created).days

        # 检查卡片路径是否出现在任何反思文件中
        card_name = card.stem
        card_path_str = str(card)
        found_in_reflection = False
        for content in reflection_contents:
            if card_name in content or card_path_str in content:
                found_in_reflection = True
                break
        if not found_in_reflection:
            unreflected.append((card, age_days))

    # 按天数降序排列
    unreflected.sort(key=lambda x: x[1], reverse=True)
    return unreflected


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def generate_report() -> str:
    """生成知识飞轮周报."""
    card_files = _find_md_files(FOUND_DIR)
    reflection_files = _find_md_files(REFLECTIONS_DIR)
    writing_files = _find_md_files(WRITING_DIR)

    recent_cards = _count_recent(card_files, 7)
    recent_reflections = _count_recent(reflection_files, 7)
    recent_articles = _count_recent(writing_files, 7)

    unreflected = _find_unreflected_cards(card_files, reflection_files, 14)

    lines = [
        "📊 **知识飞轮周报**\n",
        f"本周：📥 {len(recent_cards)} 张卡片 → 🧠 {len(recent_reflections)} 篇反思 → ✍️ {len(recent_articles)} 篇文章\n",
    ]

    if unreflected:
        lines.append(f"⚠️ **{len(unreflected)} 张卡片超 14 天未反思：**")
        for card, days in unreflected[:10]:
            title = _extract_title(card)
            lines.append(f"- {title} ({days} 天)")
        if len(unreflected) > 10:
            lines.append(f"  _...还有 {len(unreflected) - 10} 张_")
        lines.append("")
        lines.append("💡 **建议**：先反思积压最久的 3 张卡片")
    else:
        lines.append("✅ 所有卡片都已及时反思，知识飞轮运转良好！")

    return "\n".join(lines)


def send_lark(content: str) -> None:
    """通过 lark-cli 发送飞书消息."""
    import json as _json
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
    parser = argparse.ArgumentParser(description="知识飞轮健康检查")
    parser.add_argument("--dry-run", action="store_true", help="只打印，不推送飞书")
    args = parser.parse_args()

    report = generate_report()

    if args.dry_run:
        print(report)
    else:
        send_lark(report)


if __name__ == "__main__":
    main()
