#!/usr/bin/env python3
"""内容质量趋势追踪 — 提取近期文章 hook 段落供人工/AI 评审.

每周运行：
1. 找到最近 7 天内修改的文章
2. 提取前 3 段（hook 部分）
3. 保存到 quality-trend.md 供后续诊断

用法：
    python scripts/quality_check.py              # 正常运行
    python scripts/quality_check.py --dry-run     # 只打印，不写文件
    python scripts/quality_check.py --days 14     # 扫描最近 14 天
"""

from __future__ import annotations

import argparse
import re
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

WRITING_DIR = VAULT_SPACE / "crafted" / "writing"
TRACKER_DIR = VAULT_SPACE / "crafted" / "tracker"
OUTPUT_FILE = TRACKER_DIR / "quality-trend.md"


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _parse_modified(file: Path) -> datetime | None:
    """从 frontmatter 提取 modified 日期，回退到文件 mtime."""
    try:
        text = file.read_text(encoding="utf-8")
    except Exception:
        return None
    m = re.search(r'^modified:\s*["\']?(\d{4}-\d{2}-\d{2})', text, re.MULTILINE)
    if m:
        try:
            return datetime.strptime(m.group(1), "%Y-%m-%d")
        except ValueError:
            pass
    # 回退到文件 mtime
    try:
        return datetime.fromtimestamp(file.stat().st_mtime)
    except Exception:
        return None


def _extract_title(file: Path) -> str:
    """从 frontmatter 或文件名提取标题."""
    try:
        text = file.read_text(encoding="utf-8")
        m = re.search(r'^title:\s*["\']?(.+?)["\']?\s*$', text, re.MULTILINE)
        if m:
            return m.group(1).strip()
    except Exception:
        pass
    return file.stem


def _extract_hook(file: Path, max_paragraphs: int = 3) -> str:
    """提取文章正文的前 N 段（跳过 frontmatter）."""
    try:
        text = file.read_text(encoding="utf-8")
    except Exception:
        return ""

    # 跳过 frontmatter
    if text.startswith("---"):
        end = text.find("---", 3)
        if end != -1:
            text = text[end + 3:].strip()

    # 按空行分段，取前 N 个非空段
    paragraphs: list[str] = []
    current: list[str] = []
    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped:
            if current:
                paragraphs.append("\n".join(current))
                current = []
                if len(paragraphs) >= max_paragraphs:
                    break
        else:
            # 跳过纯标题行（# 开头）
            if stripped.startswith("#"):
                continue
            current.append(line)

    if current and len(paragraphs) < max_paragraphs:
        paragraphs.append("\n".join(current))

    return "\n\n".join(paragraphs)


def _find_recent_articles(days: int) -> list[tuple[Path, datetime]]:
    """找到最近 N 天内修改的文章."""
    if not WRITING_DIR.exists():
        return []

    cutoff = datetime.now() - timedelta(days=days)
    result: list[tuple[Path, datetime]] = []

    for f in WRITING_DIR.rglob("*.md"):
        modified = _parse_modified(f)
        if modified and modified >= cutoff:
            result.append((f, modified))

    result.sort(key=lambda x: x[1], reverse=True)
    return result


# --------------------------------------------------------------------------- #
# Report generation
# --------------------------------------------------------------------------- #
def generate_report(articles: list[tuple[Path, datetime]], days: int) -> str:
    """生成质量趋势报告 Markdown."""
    now = datetime.now()
    start = now - timedelta(days=days)
    date_range = f"{start.strftime('%m/%d')} - {now.strftime('%m/%d')}"

    lines = [
        "---",
        'type: "tracker"',
        'topic: "creation"',
        f'created: "{now.strftime("%Y-%m-%d %H:%M:%S")}"',
        f'modified: "{now.strftime("%Y-%m-%d %H:%M:%S")}"',
        'tags: ["quality", "tracker", "crafted"]',
        'origin: "crafted"',
        'source: "script"',
        'status: "active"',
        "---",
        "",
        "# 内容质量趋势",
        "",
        f"## 本周 ({date_range})",
        "",
        "| 文章 | 停留力 | 共鸣感 | 承诺感 | 综合 |",
        "|------|--------|--------|--------|------|",
    ]

    for article, modified in articles:
        title = _extract_title(article)
        # 占位符待人工/AI 填写
        lines.append(f"| {title} | - | - | - | - |")

    lines.append("")
    lines.append("> 评分由 `diagnose_hook` MCP 工具辅助，最终由人工确认。")
    lines.append("")

    # 每篇文章的 hook 摘录
    lines.append("## Hook 摘录（供诊断）")
    lines.append("")

    for article, modified in articles:
        title = _extract_title(article)
        hook = _extract_hook(article)
        lines.append(f"### {title}")
        lines.append(f"_修改于 {modified.strftime('%Y-%m-%d')}_")
        lines.append("")
        if hook:
            lines.append(hook)
        else:
            lines.append("_（无正文内容）_")
        lines.append("")

    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="内容质量趋势追踪")
    parser.add_argument("--dry-run", action="store_true", help="只打印，不写文件")
    parser.add_argument("--days", type=int, default=7, help="扫描最近 N 天（默认 7）")
    args = parser.parse_args()

    articles = _find_recent_articles(args.days)

    if not articles:
        print(f"📝 最近 {args.days} 天没有修改的文章")
        return

    print(f"📝 找到 {len(articles)} 篇近期文章")

    report = generate_report(articles, args.days)

    if args.dry_run:
        print(report)
    else:
        TRACKER_DIR.mkdir(parents=True, exist_ok=True)
        OUTPUT_FILE.write_text(report, encoding="utf-8")
        print(f"✅ 质量趋势已保存: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
