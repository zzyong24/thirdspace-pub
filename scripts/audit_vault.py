#!/usr/bin/env python3
"""Vault 审计脚本 — 检查 frontmatter 完整性 + 生成归档建议 + 修正 topics.json 计数.

用法：
    python scripts/audit_vault.py              # 完整审计（frontmatter + archive + recount）
    python scripts/audit_vault.py --recount    # 仅修正 topics.json 计数
    python scripts/audit_vault.py --dry-run    # 审计但不写文件

报告输出：
    vault/ai-context/audit-frontmatter.md
    vault/ai-context/audit-archive.md
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

# --------------------------------------------------------------------------- #
# Paths
# --------------------------------------------------------------------------- #
PROJECT_ROOT = Path(__file__).parent.parent
VAULT_ROOT = PROJECT_ROOT.parent / "vault"
SPACE_DIR = VAULT_ROOT / "space"
FLUX_DIR = VAULT_ROOT / "flux"
AI_CONTEXT_DIR = VAULT_ROOT / "ai-context"
TOPICS_JSON = FLUX_DIR / "topics.json"

REQUIRED_FIELDS = ["type", "topic", "created", "modified", "tags", "origin", "source", "status"]


# --------------------------------------------------------------------------- #
# YAML frontmatter parser (lightweight, no external deps)
# --------------------------------------------------------------------------- #

def parse_frontmatter(text: str) -> dict[str, Any] | None:
    """Parse YAML frontmatter from markdown text. Returns None if no frontmatter."""
    if not text.startswith("---"):
        return None
    end = text.find("---", 3)
    if end < 0:
        return None
    fm_text = text[3:end].strip()
    if not fm_text:
        return {}

    result: dict[str, Any] = {}
    current_key: str | None = None
    list_mode = False

    for line in fm_text.split("\n"):
        # List item under a key
        if list_mode and line.strip().startswith("- "):
            val = line.strip()[2:].strip().strip('"').strip("'")
            if current_key and isinstance(result.get(current_key), list):
                result[current_key].append(val)
            continue

        # Key: value line
        m = re.match(r'^(\w[\w-]*):\s*(.*)', line)
        if m:
            key = m.group(1)
            val_str = m.group(2).strip()
            current_key = key
            list_mode = False

            if not val_str:
                # Could be a list or empty
                result[key] = []
                list_mode = True
            elif val_str in ("null", "~"):
                result[key] = None
            elif val_str.startswith("[") and val_str.endswith("]"):
                # Inline list: [a, b, c]
                inner = val_str[1:-1]
                result[key] = [v.strip().strip('"').strip("'") for v in inner.split(",") if v.strip()]
            else:
                result[key] = val_str.strip('"').strip("'")
        else:
            list_mode = False

    return result


def get_modified_time(fm: dict[str, Any], file_path: Path) -> datetime | None:
    """Get modified time from frontmatter or file mtime."""
    modified = fm.get("modified") or fm.get("updated")
    if modified:
        try:
            # Handle various date formats
            for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
                try:
                    return datetime.strptime(str(modified)[:19], fmt)
                except ValueError:
                    continue
        except Exception:
            pass
    # Fall back to file mtime
    try:
        return datetime.fromtimestamp(file_path.stat().st_mtime)
    except Exception:
        return None


# --------------------------------------------------------------------------- #
# Audit: frontmatter completeness
# --------------------------------------------------------------------------- #

def audit_frontmatter(space_dir: Path) -> tuple[list[dict], int, int]:
    """Scan all .md files and check frontmatter completeness.

    Returns: (issues_list, total_files, complete_files)
    """
    issues: list[dict] = []
    total = 0
    complete = 0

    for md in sorted(space_dir.rglob("*.md")):
        total += 1
        try:
            text = md.read_text(encoding="utf-8")
        except Exception:
            issues.append({
                "file": str(md.relative_to(VAULT_ROOT)),
                "missing": ["无法读取文件"],
            })
            continue

        fm = parse_frontmatter(text)
        if fm is None:
            issues.append({
                "file": str(md.relative_to(VAULT_ROOT)),
                "missing": ["无 frontmatter"],
            })
            continue

        missing = []
        for field in REQUIRED_FIELDS:
            val = fm.get(field)
            if val is None or val == "" or val == []:
                missing.append(field)

        if missing:
            issues.append({
                "file": str(md.relative_to(VAULT_ROOT)),
                "missing": missing,
            })
        else:
            complete += 1

    return issues, total, complete


def generate_frontmatter_report(issues: list[dict], total: int, complete: int) -> str:
    """Generate frontmatter audit report as Markdown."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    incomplete = total - complete
    pct = (complete / total * 100) if total > 0 else 0

    lines = [
        "# Frontmatter 审计报告",
        f"生成时间: {now}",
        "",
        "## 统计",
        f"- 总文件: {total}",
        f"- 完整: {complete} ({pct:.0f}%)",
        f"- 缺字段: {incomplete}",
        "",
    ]

    if issues:
        lines.append("## 缺字段详情")
        lines.append("| 文件 | 缺少的字段 |")
        lines.append("|------|-----------|")
        for item in issues:
            fields_str = ", ".join(item["missing"])
            lines.append(f"| {item['file']} | {fields_str} |")
    else:
        lines.append("## ✅ 所有文件 frontmatter 完整！")

    lines.append("")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Audit: archive suggestions
# --------------------------------------------------------------------------- #

def audit_archive(space_dir: Path, days_threshold: int = 90) -> list[dict]:
    """Find files that haven't been modified in N days."""
    cutoff = datetime.now() - timedelta(days=days_threshold)
    suggestions: list[dict] = []

    for md in sorted(space_dir.rglob("*.md")):
        try:
            text = md.read_text(encoding="utf-8")
        except Exception:
            continue

        fm = parse_frontmatter(text)
        if fm is None:
            fm = {}

        modified_dt = get_modified_time(fm, md)
        if modified_dt is None:
            continue

        if modified_dt < cutoff:
            delta_days = (datetime.now() - modified_dt).days
            suggestions.append({
                "file": str(md.relative_to(VAULT_ROOT)),
                "modified": modified_dt.strftime("%Y-%m-%d"),
                "days": delta_days,
                "reason": f"超过 {days_threshold} 天未修改",
            })

    # Sort by days descending
    suggestions.sort(key=lambda x: x["days"], reverse=True)
    return suggestions


def generate_archive_report(suggestions: list[dict]) -> str:
    """Generate archive suggestion report as Markdown."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    lines = [
        "# 归档建议报告",
        f"生成时间: {now}",
        "",
    ]

    if suggestions:
        lines.append("## 建议归档的文件")
        lines.append("以下文件超过 90 天未修改：")
        lines.append("")
        lines.append("| 文件 | 最后修改 | 天数 | 原因 |")
        lines.append("|------|---------|------|------|")
        for item in suggestions:
            lines.append(f"| {item['file']} | {item['modified']} | {item['days']} | {item['reason']} |")
    else:
        lines.append("## ✅ 没有需要归档的文件")

    lines.append("")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Recount topics
# --------------------------------------------------------------------------- #

def recount_topics() -> dict[str, int]:
    """Accurately count files per topic by scanning the filesystem.

    Counting rules:
    - Scan vault/space/ (found/ + crafted/) and vault/flux/intake/ for .md files
    - Extract topic from frontmatter
    - For files in found/{topic}/ without frontmatter topic, use directory name
    - Merge case-insensitive duplicates (e.g., "AI" and "ai" → "ai")
    """
    topic_counts: dict[str, int] = defaultdict(int)
    topic_pat = re.compile(r'^topic:\s*"?([^"\n]+)"?\s*$')
    counted_files: set[Path] = set()

    def extract_topic_from_file(md_path: Path) -> str | None:
        try:
            text = md_path.read_text(encoding="utf-8")
        except Exception:
            return None
        if text.startswith("---"):
            end = text.find("---", 3)
            if end > 0:
                fm = text[3:end]
                for line in fm.split("\n"):
                    m = topic_pat.match(line.strip())
                    if m:
                        return m.group(1).strip()
        return None

    # Scan all .md in vault/space
    for md in SPACE_DIR.rglob("*.md"):
        topic = extract_topic_from_file(md)
        if topic:
            topic_counts[topic] += 1
            counted_files.add(md)

    # Scan vault/flux/intake
    intake_dir = FLUX_DIR / "intake"
    if intake_dir.exists():
        for md in intake_dir.rglob("*.md"):
            topic = extract_topic_from_file(md)
            if topic:
                topic_counts[topic] += 1
                counted_files.add(md)

    # Files in found/{topic}/ without frontmatter topic → use directory name
    found_dir = SPACE_DIR / "found"
    if found_dir.exists():
        for d in found_dir.iterdir():
            if d.is_dir():
                for md in d.rglob("*.md"):
                    if md not in counted_files:
                        topic_counts[d.name] += 1

    return dict(topic_counts)


def update_topics_json(counts: dict[str, int], dry_run: bool = False) -> dict[str, Any]:
    """Update topics.json with accurate content_count values.

    Also merges case-insensitive duplicates into the lowercase key.
    Returns the changes made.
    """
    if not TOPICS_JSON.exists():
        print(f"❌ topics.json 不存在: {TOPICS_JSON}")
        return {}

    data = json.loads(TOPICS_JSON.read_text(encoding="utf-8"))
    topics = data.get("topics", {})

    # Normalize counts: merge "AI" into "ai" etc.
    normalized: dict[str, int] = defaultdict(int)
    for k, v in counts.items():
        normalized[k.lower()] += v

    changes: dict[str, Any] = {}

    # Update existing topics
    for key, topic_data in topics.items():
        old_count = topic_data.get("content_count", 0)
        new_count = normalized.get(key, 0)
        if old_count != new_count:
            changes[key] = {"old": old_count, "new": new_count}
            topic_data["content_count"] = new_count

    # Check for topics in filesystem but not in topics.json
    for key, count in normalized.items():
        if key not in topics and count > 0:
            changes[f"(missing) {key}"] = {"old": "N/A", "new": count}

    data["updated_at"] = datetime.now().isoformat()

    if not dry_run and changes:
        TOPICS_JSON.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    return changes


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #

def main():
    parser = argparse.ArgumentParser(description="Vault 审计工具")
    parser.add_argument("--recount", action="store_true", help="仅修正 topics.json 计数")
    parser.add_argument("--dry-run", action="store_true", help="审计但不写文件")
    args = parser.parse_args()

    print(f"\n{'='*50}")
    print(f"🔍 Vault 审计 — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"{'='*50}\n")

    # --- Recount topics ---
    print("📊 扫描文件系统，统计各 topic 文件数...")
    counts = recount_topics()
    for k in sorted(counts.keys()):
        print(f"   {k}: {counts[k]}")

    changes = update_topics_json(counts, dry_run=args.dry_run)
    if changes:
        print(f"\n📝 topics.json 计数变更{'（dry-run 未写入）' if args.dry_run else ''}:")
        for key, diff in changes.items():
            print(f"   {key}: {diff['old']} → {diff['new']}")
    else:
        print("\n✅ topics.json 计数已是最新")

    if args.recount:
        return

    # --- Frontmatter audit ---
    print("\n📋 Frontmatter 完整性审计...")
    issues, total, complete = audit_frontmatter(SPACE_DIR)
    print(f"   总文件: {total}, 完整: {complete}, 缺字段: {total - complete}")

    report_fm = generate_frontmatter_report(issues, total, complete)
    if not args.dry_run:
        AI_CONTEXT_DIR.mkdir(parents=True, exist_ok=True)
        out_fm = AI_CONTEXT_DIR / "audit-frontmatter.md"
        out_fm.write_text(report_fm, encoding="utf-8")
        print(f"   → 报告已保存: {out_fm.relative_to(VAULT_ROOT)}")
    else:
        print("   → dry-run, 未写入报告")

    # --- Archive suggestions ---
    print("\n🗃️  归档建议审计...")
    suggestions = audit_archive(SPACE_DIR, days_threshold=90)
    print(f"   建议归档: {len(suggestions)} 个文件")

    report_archive = generate_archive_report(suggestions)
    if not args.dry_run:
        out_archive = AI_CONTEXT_DIR / "audit-archive.md"
        out_archive.write_text(report_archive, encoding="utf-8")
        print(f"   → 报告已保存: {out_archive.relative_to(VAULT_ROOT)}")
    else:
        print("   → dry-run, 未写入报告")

    print(f"\n{'='*50}")
    print("🎯 审计完成！")
    print(f"{'='*50}\n")


if __name__ == "__main__":
    main()
