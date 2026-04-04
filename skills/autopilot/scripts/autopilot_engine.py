"""Autopilot 引擎 — session_briefing / vault_place / verify_actions.

设计原则：
- 工具只做 IO 聚合，智能分析交给 AI
- roadmap 动态 glob 最新 .md，不硬编码文件名
- 日期通过 subprocess date 获取真实系统时间
- todos.md 解析：正则提取 checkbox + 📅 日期 + ⏫ 优先级
"""

from __future__ import annotations

import re
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any


# ── 星期映射 ──────────────────────────────────────────────
WEEKDAY_MAP = {
    0: "周一", 1: "周二", 2: "周三", 3: "周四",
    4: "周五", 5: "周六", 6: "周日",
}

# ── vault_place 类型映射 ─────────────────────────────────
# 与 vault-writing-spec.md 保持一致
TYPE_MAP: dict[str, dict[str, Any]] = {
    "article": {
        "dir": "crafted/writing",
        "type": "article",
        "topic": "writing",
        "prefix": "article",
        "extra_fields": {"platform": ""},
    },
    "marketing": {
        "dir": "crafted/market",  # 会追加 /{product}
        "type": "note",
        "topic": "market",
        "prefix": "market",
        "extra_fields": {"product": "", "platform": ""},
        "subdir_by_product": True,
    },
    "reflection": {
        "dir": "crafted/reflections",
        "type": "reflection",
        "topic": "reflections",
        "prefix": "reflect",
        "extra_fields": {},
    },
    "event": {
        "dir": "crafted/lifeos/events",
        "type": "event",
        "topic": "lifeos",
        "prefix": "event",
        "extra_fields": {"person": ""},
    },
    "product-spec": {
        "dir": "crafted/product",
        "type": "note",
        "topic": "product",
        "prefix": "prod",
        "extra_fields": {"product": ""},
    },
    "business": {
        "dir": "crafted/business",
        "type": "note",
        "topic": "business",
        "prefix": "biz",
        "extra_fields": {},
    },
    "content-queue": {
        "dir": "crafted/content-queue",
        "type": "tracker",
        "topic": "content-queue",
        "prefix": "queue",
        "extra_fields": {"platform": ""},
    },
    "tracker": {
        "dir": "crafted/tracker",
        "type": "tracker",
        "topic": "tracker",
        "prefix": "tracker",
        "extra_fields": {"product": "", "platform": ""},
    },
    "prompt": {
        "dir": "crafted/prompts",
        "type": "prompt",
        "topic": "prompts",
        "prefix": "prompt",
        "extra_fields": {},
    },
    "dev-note": {
        "dir": "crafted/dev",
        "type": "note",
        "topic": "dev",
        "prefix": "dev",
        "extra_fields": {"product": ""},
    },
    "tool-note": {
        "dir": "crafted/tools",
        "type": "note",
        "topic": "tools",
        "prefix": "tool",
        "extra_fields": {},
    },
    "roadmap": {
        "dir": "crafted/roadmap",
        "type": "roadmap",
        "topic": "roadmap",
        "prefix": "roadmap",
        "extra_fields": {},
    },
    "review-weekly": {
        "dir": "crafted/reviews",
        "type": "review",
        "topic": "reviews",
        "prefix": "weekly",
        "extra_fields": {"period": "weekly"},
    },
    "review-monthly": {
        "dir": "crafted/reviews",
        "type": "review",
        "topic": "reviews",
        "prefix": "monthly",
        "extra_fields": {"period": "monthly"},
    },
    "voiceover": {
        "dir": "crafted/voiceover",
        "type": "article",
        "topic": "voiceover",
        "prefix": "voiceover",
        "extra_fields": {"platform": ""},
    },
    "strategic-radar": {
        "dir": "crafted/AI",
        "type": "note",
        "topic": "AI",
        "prefix": "radar",
        "extra_fields": {},
    },
}


def _get_real_date() -> tuple[str, str, int]:
    """通过系统命令获取真实日期.

    Returns:
        (YYYY-MM-DD, 周X, weekday_num 0=Mon)
    """
    try:
        result = subprocess.run(
            ["date", "+%Y-%m-%d %u"],
            capture_output=True, text=True, timeout=5,
        )
        if result.returncode == 0:
            parts = result.stdout.strip().split()
            date_str = parts[0]
            weekday_num = int(parts[1]) - 1
            weekday = WEEKDAY_MAP.get(weekday_num, "周一")
            return date_str, weekday, weekday_num
    except Exception:
        pass
    now = datetime.now()
    return now.strftime("%Y-%m-%d"), WEEKDAY_MAP[now.weekday()], now.weekday()


def _safe_filename(title: str, max_len: int = 40) -> str:
    """安全文件名：保留中英文、数字、连字符."""
    return re.sub(r'[^\w\u4e00-\u9fff-]', '_', title).strip('_')[:max_len]


def _read_file_safe(path: Path, max_chars: int = 10000) -> str:
    """安全读取文件，超长截断."""
    if not path.exists():
        return ""
    try:
        text = path.read_text(encoding="utf-8")
        return text[:max_chars] if len(text) > max_chars else text
    except Exception:
        return ""


class AutopilotEngine:
    """Autopilot 引擎.

    Args:
        context_dir: vault/space 目录路径（即 $KB_ROOT/space）
    """

    def __init__(self, context_dir: Path):
        self.context_dir = Path(context_dir)
        self.crafted_dir = self.context_dir / "crafted"
        # ai-context 在 space 的同级
        self.ai_context_dir = self.context_dir.parent / "ai-context"

    # ═══════════════════════════════════════════════════════
    # session_briefing — 聚合状态 → 今日推荐数据
    # ═══════════════════════════════════════════════════════

    def session_briefing(self) -> dict[str, Any]:
        """聚合 profile + todos + roadmap + worklog + review → 结构化 briefing.

        返回结构化数据，智能分析交给 AI。
        """
        date_str, weekday, _ = _get_real_date()

        result: dict[str, Any] = {
            "date": date_str,
            "weekday": weekday,
            "profile_summary": "",
            "todos": {},
            "roadmap": {},
            "recent_worklog": [],
            "latest_review": "",
        }

        # 1. Profile 摘要
        profile_path = self.ai_context_dir / "profile.md"
        result["profile_summary"] = _read_file_safe(profile_path, 3000)

        # 2. Todos 解析
        result["todos"] = self._parse_todos()

        # 3. Roadmap（动态 glob 最新）
        result["roadmap"] = self._parse_roadmap()

        # 4. 最近 3 天 worklog
        result["recent_worklog"] = self._get_recent_worklogs(3)

        # 5. 最近 review
        result["latest_review"] = self._get_latest_review()

        return result

    def _parse_todos(self) -> dict[str, Any]:
        """解析 todos.md，提取焦点/待排期/超期项."""
        todos_path = self.crafted_dir / "actions" / "todos.md"
        content = _read_file_safe(todos_path)
        if not content:
            return {"error": "todos.md not found"}

        focus_items: list[dict] = []
        backlog_items: list[dict] = []
        overdue_items: list[dict] = []

        date_str, _, _ = _get_real_date()
        today = datetime.strptime(date_str, "%Y-%m-%d")

        # 提取 checkbox 行
        lines = content.split("\n")
        current_section = ""
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("## "):
                current_section = stripped
                continue

            # 匹配 checkbox 行（非缩进的 - [ ] 或 - [x]）
            m = re.match(r'^- \[([ x])\] (.+)', stripped)
            if not m:
                continue

            done = m.group(1) == "x"
            text = m.group(2)

            # 提取日期
            date_match = re.search(r'📅\s*(\d{4}-\d{2}-\d{2})', text)
            due_date = date_match.group(1) if date_match else None

            # 提取完成日期
            done_match = re.search(r'✅\s*(\d{4}-\d{2}-\d{2})', text)
            done_date = done_match.group(1) if done_match else None

            # 清理 text（去掉 tag/date 标记，保留核心内容）
            clean_text = re.sub(r'#\S+', '', text)
            clean_text = re.sub(r'📅\s*\d{4}-\d{2}-\d{2}', '', clean_text)
            clean_text = re.sub(r'[⏫🔼🔽]+', '', clean_text)
            clean_text = re.sub(r'✅\s*\d{4}-\d{2}-\d{2}', '', clean_text)
            clean_text = clean_text.strip()

            item = {
                "text": clean_text,
                "done": done,
                "due_date": due_date,
                "done_date": done_date,
                "section": current_section,
            }

            # 分类
            if current_section.startswith("## 🔥") or "本周焦点" in current_section:
                focus_items.append(item)
                # 检查超期（未完成 + 有截止日期 + 已过期）
                if not done and due_date:
                    try:
                        due = datetime.strptime(due_date, "%Y-%m-%d")
                        if due < today:
                            overdue_items.append(item)
                    except ValueError:
                        pass
            elif current_section.startswith("## 📦") or "待排期" in current_section:
                if not done:
                    backlog_items.append(item)

        return {
            "focus": focus_items,
            "backlog": backlog_items,
            "overdue": overdue_items,
            "focus_total": len(focus_items),
            "focus_done": sum(1 for i in focus_items if i["done"]),
            "focus_pending": sum(1 for i in focus_items if not i["done"]),
            "overdue_count": len(overdue_items),
        }

    def _parse_roadmap(self) -> dict[str, Any]:
        """动态 glob 最新 roadmap 文件."""
        roadmap_dir = self.crafted_dir / "roadmap"
        if not roadmap_dir.exists():
            return {"error": "roadmap dir not found"}

        # 按修改时间排序，取最新
        files = sorted(roadmap_dir.glob("*.md"), key=lambda f: f.stat().st_mtime, reverse=True)
        if not files:
            return {"error": "no roadmap files"}

        result = {}
        for f in files[:3]:  # 最多读 3 个
            result[f.name] = _read_file_safe(f, 5000)

        return result

    def _get_recent_worklogs(self, days: int = 3) -> list[dict[str, str]]:
        """获取最近 N 天的 worklog."""
        date_str, _, _ = _get_real_date()
        today = datetime.strptime(date_str, "%Y-%m-%d")
        worklogs = []

        worklog_base = self.crafted_dir / "work" / "worklog"

        for i in range(days):
            d = today - timedelta(days=i)
            y = d.strftime("%Y")
            m = d.strftime("%m")
            ds = d.strftime("%Y-%m-%d")
            wd = WEEKDAY_MAP[d.weekday()]
            filename = f"{ds}-{wd}.md"
            path = worklog_base / y / m / filename

            if path.exists():
                worklogs.append({
                    "date": ds,
                    "weekday": wd,
                    "content": _read_file_safe(path, 3000),
                })

        return worklogs

    def _get_latest_review(self) -> str:
        """获取最近的 review."""
        review_dir = self.crafted_dir / "reviews"
        if not review_dir.exists():
            return ""

        files = sorted(review_dir.glob("*.md"), key=lambda f: f.stat().st_mtime, reverse=True)
        if not files:
            return ""

        return _read_file_safe(files[0], 3000)

    # ═══════════════════════════════════════════════════════
    # vault_place — 内容类型 → 精确路径 + frontmatter
    # ═══════════════════════════════════════════════════════

    def vault_place(
        self,
        content_type: str,
        product: str | None = None,
        title: str | None = None,
    ) -> dict[str, Any]:
        """根据内容类型返回精确路径 + 完整 frontmatter YAML.

        Args:
            content_type: 16 种内容类型之一（见 TYPE_MAP）
            product: 产品名（marketing/product-spec/dev-note 等需要）
            title: 文件标题（用于生成文件名）
        """
        if content_type not in TYPE_MAP:
            return {
                "error": f"未知内容类型: {content_type}",
                "valid_types": list(TYPE_MAP.keys()),
            }

        spec = TYPE_MAP[content_type]
        date_str, weekday, _ = _get_real_date()
        date_compact = date_str.replace("-", "")
        now_ts = f"{date_str} {datetime.now().strftime('%H:%M:%S')}"

        # 确定目录
        dir_path = spec["dir"]
        if spec.get("subdir_by_product") and product:
            dir_path = f"{dir_path}/{product.lower()}"

        # 确定文件名
        title_safe = _safe_filename(title or "untitled")
        if content_type == "review-weekly":
            # 计算 ISO 周数
            dt = datetime.strptime(date_str, "%Y-%m-%d")
            week_num = dt.isocalendar()[1]
            filename = f"weekly_{dt.year}-W{week_num:02d}.md"
        elif content_type == "review-monthly":
            dt = datetime.strptime(date_str, "%Y-%m-%d")
            filename = f"monthly_{dt.year}-{dt.month:02d}.md"
        else:
            filename = f"{spec['prefix']}_{date_compact}_{title_safe}.md"

        full_path = f"space/{dir_path}/{filename}"

        # 构建 frontmatter
        fm_type = spec["type"]
        fm_topic = spec["topic"]
        tags = [fm_topic, fm_type, "crafted"]
        if product:
            tags.append(product.lower())

        frontmatter_lines = [
            "---",
            f'type: "{fm_type}"',
            f'topic: "{fm_topic}"',
            f'created: "{now_ts}"',
            f'modified: "{now_ts}"',
            f'tags: {tags}',
            f'origin: "crafted"',
            f'source: "mcp"',
            f'status: "active"',
        ]

        # 添加额外字段
        extra = dict(spec.get("extra_fields", {}))
        if product and "product" in extra:
            extra["product"] = product
        for k, v in extra.items():
            if v:
                frontmatter_lines.append(f'{k}: "{v}"')

        frontmatter_lines.append("---")
        frontmatter = "\n".join(frontmatter_lines)

        return {
            "path": full_path,
            "absolute_path": str(self.context_dir / dir_path / filename),
            "directory": str(self.context_dir / dir_path),
            "filename": filename,
            "frontmatter": frontmatter,
            "content_type": content_type,
            "spec": {
                "type": fm_type,
                "topic": fm_topic,
            },
        }

    # ═══════════════════════════════════════════════════════
    # verify_actions — 行动验证
    # ═══════════════════════════════════════════════════════

    def verify_actions(self, days_back: int = 7) -> dict[str, Any]:
        """验证行动进度：完成/待完成/超期/roadmap 进度/worklog 覆盖率.

        Args:
            days_back: 回溯天数（检查 worklog 覆盖率）
        """
        date_str, _, _ = _get_real_date()
        today = datetime.strptime(date_str, "%Y-%m-%d")

        result: dict[str, Any] = {
            "date": date_str,
            "todos_summary": {},
            "roadmap_summary": {},
            "worklog_coverage": {},
        }

        # 1. Todos 统计
        todos = self._parse_todos()
        result["todos_summary"] = {
            "focus_total": todos.get("focus_total", 0),
            "focus_done": todos.get("focus_done", 0),
            "focus_pending": todos.get("focus_pending", 0),
            "overdue_count": todos.get("overdue_count", 0),
            "overdue_items": [
                i["text"] for i in todos.get("overdue", [])
            ],
            "backlog_count": len(todos.get("backlog", [])),
        }

        # 2. Roadmap 简报
        roadmap_dir = self.crafted_dir / "roadmap"
        if roadmap_dir.exists():
            files = sorted(roadmap_dir.glob("*.md"), key=lambda f: f.stat().st_mtime, reverse=True)
            result["roadmap_summary"] = {
                "files": [f.name for f in files],
                "latest": files[0].name if files else None,
                "latest_modified": files[0].stat().st_mtime if files else None,
            }

        # 3. Worklog 覆盖率
        worklog_base = self.crafted_dir / "work" / "worklog"
        total_days = 0
        covered_days = 0
        non_empty_days = 0

        for i in range(days_back):
            d = today - timedelta(days=i)
            # 跳过未来日期
            if d > today:
                continue
            total_days += 1

            y = d.strftime("%Y")
            m = d.strftime("%m")
            ds = d.strftime("%Y-%m-%d")
            wd = WEEKDAY_MAP[d.weekday()]
            filename = f"{ds}-{wd}.md"
            path = worklog_base / y / m / filename

            if path.exists():
                covered_days += 1
                content = _read_file_safe(path, 5000)
                # 检查是否有实际内容（不只是模板）
                if re.search(r'### \d{2}:\d{2}', content) or "**[" in content:
                    non_empty_days += 1

        result["worklog_coverage"] = {
            "days_checked": total_days,
            "days_with_file": covered_days,
            "days_with_content": non_empty_days,
            "coverage_rate": f"{non_empty_days}/{total_days}" if total_days > 0 else "N/A",
        }

        # AI 提示
        result["ai_hint"] = (
            "请基于以上数据评估：\n"
            "1. 当前行动是否 on track / at risk / overdue\n"
            "2. 超期项需要什么处理（延期/放弃/降级）\n"
            "3. worklog 覆盖率是否健康（>70% 为健康）"
        )

        return result
