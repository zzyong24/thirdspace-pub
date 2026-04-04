"""Action Engine v3 — Obsidian 原生交互版.

核心设计变更（v2 → v3）：
- 数据源从 actions.json 迁移到 Markdown 文件（todos.md）
- 一次性待办：写入 todos.md，用户在 Obsidian 中直接勾选 checkbox
- 习惯/每日打卡：定义在 habits.md，通过每日笔记模板打卡
- MCP 只负责「写入新行动」，不负责「打卡/完成」（在 Obsidian 中操作）
- actions.json 保留为只读归档，不再作为活跃数据源

交互模型：
  AI 反思闭环 → MCP add_action() → 追加到 todos.md → 用户在 Obsidian 中勾选
  用户每日打开日记 → 勾选习惯 checkbox → Dataview + Heatmap Calendar 自动可视化

工具只负责 IO，智能分析交给 AI。
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional


class ActionEngine:
    """行动追踪引擎 v3 — 写入 Obsidian Tasks 格式的 Markdown."""

    # 合法的领域
    VALID_DOMAINS = ("creation", "thinking", "practice", "wellness")
    # 合法的优先级
    VALID_PRIORITIES = ("high", "medium", "low")

    # 领域对应的中文标题和 section 标识
    DOMAIN_SECTIONS = {
        "creation": "🎬 创作",
        "thinking": "🧠 思维",
        "practice": "⚡ 实践",
        "wellness": "🧘 身心",
    }

    # 优先级对应的 Obsidian Tasks emoji
    PRIORITY_EMOJI = {
        "high": "⏫",
        "medium": "🔼",
        "low": "🔽",
    }

    def __init__(self, context_dir: Path):
        """初始化.

        Args:
            context_dir: vault/space 目录路径
        """
        self.context_dir = Path(context_dir)
        self.actions_dir = self.context_dir / "crafted" / "actions"
        self.todos_file = self.actions_dir / "todos.md"

    # ─── 核心操作：添加行动 ──────────────────────────────

    def add_action(
        self,
        title: str,
        domain: str = "practice",
        detail: str = "",
        priority: str = "medium",
        due_date: str | None = None,
        source_type: str = "manual",
        source_file: str = "",
        source_label: str = "",
    ) -> dict:
        """添加新的一次性待办到 todos.md.

        在对应的领域 section 下追加一条 Obsidian Tasks 格式的任务。

        Args:
            title: 行动标题
            domain: 领域 creation | thinking | practice | wellness
            detail: 详细描述（写成引用块跟在任务后面）
            priority: 优先级 high | medium | low
            due_date: 截止日期 YYYY-MM-DD（不填则自动设为 7 天后）
            source_type: 来源类型 reflection | manual | plan
            source_file: 来源文件路径
            source_label: 来源标签

        Returns:
            dict 包含新建的行动数据和操作状态
        """
        # 参数校验
        if domain not in self.VALID_DOMAINS:
            return {"error": f"无效领域: {domain}，可选: {self.VALID_DOMAINS}"}
        if priority not in self.VALID_PRIORITIES:
            return {"error": f"无效优先级: {priority}，可选: {self.VALID_PRIORITIES}"}

        # 默认截止日期 7 天后
        if not due_date:
            due_date = (datetime.now() + timedelta(days=7)).strftime("%Y-%m-%d")

        # 构建 Obsidian Tasks 格式的任务行
        task_line = self._build_task_line(title, domain, priority, due_date)
        detail_line = ""
        if detail:
            # 清理 detail，确保单行引用
            clean_detail = detail.replace("\n", " ").strip()
            if len(clean_detail) > 200:
                clean_detail = clean_detail[:197] + "..."
            detail_line = f"  > {clean_detail}"

        # 来源信息（作为额外引用行，使用 Obsidian wiki-link 便于跳转）
        source_line = ""
        if source_file:
            # 去掉 .md 后缀用于 wiki-link
            link_name = source_file.replace(".md", "") if source_file.endswith(".md") else source_file
            display = source_label or link_name
            source_line = f"  > 📎 来源：[[{link_name}|{display}]]"
        elif source_label:
            source_line = f"  > 📎 来源：{source_label}"

        # 读取 todos.md 并在对应 section 下追加
        content = self._read_todos()
        section_header = f"## {self.DOMAIN_SECTIONS[domain]}"

        # 找到对应 section，在其最后一个任务后追加
        new_content = self._insert_task_in_section(
            content, section_header, task_line, detail_line, source_line
        )

        # 写回文件
        self._write_todos(new_content)

        return {
            "action": {
                "title": title,
                "domain": domain,
                "priority": priority,
                "due_date": due_date,
                "source_type": source_type,
                "source_label": source_label,
            },
            "message": f"✅ 行动已添加到 todos.md: {title}",
            "file": str(self.todos_file),
        }

    def add_habit(
        self,
        name: str,
        emoji: str,
        frequency: str = "每天",
        domain: str = "wellness",
        tag: str = "",
    ) -> dict:
        """添加新习惯到 habits.md 和日记模板.

        支持日频和非日频习惯：
        - 日频（"每天"）：直接写入 daily-template 的 checkbox
        - 非日频（含"周"/"月"等关键词）：用 Templater 条件语法包裹，
          只在对应日期显示（如周日、月末等）

        Args:
            name: 习惯名称（如 "写作 15 分钟"）
            emoji: 习惯图标（如 "✍️"）
            frequency: 频率描述（如 "每天"、"每周日 + 月末"）
            domain: 领域
            tag: 自定义标签（不填则自动生成 #habit/{domain}）

        Returns:
            dict 操作结果
        """
        if not tag:
            tag = f"#habit/{domain}"

        habits_file = self.actions_dir / "habits.md"
        template_file = self.actions_dir / "daily-template.md"

        result_messages = []

        # 1. 更新 habits.md 的习惯清单表格
        if habits_file.exists():
            content = habits_file.read_text(encoding="utf-8")
            domain_icon = self.DOMAIN_SECTIONS.get(domain, domain)
            new_row = f"| {emoji} {name} | {frequency} | {domain_icon} | `{tag}` |"

            # 找到表格最后一行（在 > 💡 之前）
            lines = content.split("\n")
            insert_idx = None
            for i, line in enumerate(lines):
                if line.startswith("> 💡"):
                    insert_idx = i
                    break

            if insert_idx is not None:
                lines.insert(insert_idx, new_row)
                habits_file.write_text("\n".join(lines), encoding="utf-8")
                result_messages.append("✅ 已添加到 habits.md")

        # 2. 更新 daily-template.md
        if template_file.exists():
            content = template_file.read_text(encoding="utf-8")
            checkbox_line = f"- [ ] {emoji} {name} {tag}"

            # 判断是否为非日频习惯
            is_non_daily = self._is_non_daily_frequency(frequency)

            if is_non_daily:
                # 非日频习惯：用 Templater 条件语法包裹
                condition = self._build_templater_condition(frequency)
                new_lines = [
                    condition,
                    checkbox_line,
                    "<%* } %>",
                ]
                new_task = "\n".join(new_lines)
            else:
                new_task = checkbox_line

            # 在习惯打卡 section 的最后一个 checkbox / Templater 块后追加
            lines = content.split("\n")
            last_habit_idx = None
            in_habit_section = False
            for i, line in enumerate(lines):
                if "习惯打卡" in line:
                    in_habit_section = True
                elif in_habit_section and (
                    line.startswith("- [ ]")
                    or line.strip().startswith("<%*")
                    or line.strip().startswith("<%")
                ):
                    last_habit_idx = i
                elif in_habit_section and line.startswith("---"):
                    break

            if last_habit_idx is not None:
                lines.insert(last_habit_idx + 1, new_task)
                template_file.write_text("\n".join(lines), encoding="utf-8")
                result_messages.append("✅ 已添加到 daily-template.md")

        if not result_messages:
            return {"error": "未找到 habits.md 或 daily-template.md"}

        freq_note = ""
        if self._is_non_daily_frequency(frequency):
            freq_note = f"（非日频习惯，已用 Templater 条件控制，只在对应日期显示）"

        return {
            "message": " | ".join(result_messages),
            "habit": {"name": name, "emoji": emoji, "domain": domain, "tag": tag},
            "note": freq_note,
        }

    @staticmethod
    def _is_non_daily_frequency(frequency: str) -> bool:
        """判断是否为非日频习惯.

        Args:
            frequency: 频率描述文本

        Returns:
            True 如果不是每天打卡的习惯
        """
        daily_keywords = ["每天", "每日", "daily"]
        freq_lower = frequency.lower().strip()
        return not any(kw in freq_lower for kw in daily_keywords)

    @staticmethod
    def _build_templater_condition(frequency: str) -> str:
        """根据频率描述生成 Templater 条件语法.

        支持的模式：
        - 含"周日" → day() === 0
        - 含"月末" → date() === daysInMonth()
        - 含"周一"~"周六" → 对应 day() 值
        - 多条件用 || 连接

        Args:
            frequency: 频率描述（如 "每周日 + 月末"）

        Returns:
            Templater 条件行，如 '<%* const today = moment(...); if (...) { %>'
        """
        conditions = []
        day_map = {
            "周一": 1, "周二": 2, "周三": 3, "周四": 4,
            "周五": 5, "周六": 6, "周日": 0,
        }

        for day_name, day_num in day_map.items():
            if day_name in frequency:
                conditions.append(f"today.day() === {day_num}")

        if "月末" in frequency or "月底" in frequency:
            conditions.append("today.date() === today.daysInMonth()")

        if not conditions:
            # 无法解析的频率，默认不做条件限制（每天都显示）
            conditions.append("true")

        cond_str = " || ".join(conditions)
        return (
            f'<%* const today = moment(tp.date.now("YYYY-MM-DD")); '
            f'if ({cond_str}) {{ %>'
        )

    # ─── 查询（读取 Markdown 解析任务状态）─────────────────

    def get_pending_summary(self) -> dict:
        """获取待办摘要（供周报等消费）.

        从 todos.md 解析未完成的任务。

        Returns:
            dict 包含按领域分组的待办摘要
        """
        content = self._read_todos()
        tasks = self._parse_tasks(content)

        pending = [t for t in tasks if not t["completed"]]
        by_domain: dict[str, list] = {}

        for t in pending:
            domain = t.get("domain", "practice")
            by_domain.setdefault(domain, []).append({
                "title": t["title"],
                "priority": t.get("priority", "medium"),
                "due_date": t.get("due_date", ""),
                "is_overdue": t.get("is_overdue", False),
            })

        overdue_count = sum(1 for t in pending if t.get("is_overdue"))

        return {
            "by_domain": by_domain,
            "total_pending": len(pending),
            "overdue_count": overdue_count,
        }

    def list_actions(
        self,
        status: str | None = None,
        domain: str | None = None,
        overdue_only: bool = False,
        include_done: bool = False,
    ) -> dict:
        """查询行动项.

        从 todos.md 解析所有任务并过滤。

        Args:
            status: 按状态过滤 pending | done
            domain: 按领域过滤
            overdue_only: 只显示过期的
            include_done: 是否包含已完成

        Returns:
            dict 包含过滤后的行动列表和统计
        """
        content = self._read_todos()
        tasks = self._parse_tasks(content)

        filtered = []
        for t in tasks:
            if not include_done and t["completed"]:
                continue
            if status == "pending" and t["completed"]:
                continue
            if status == "done" and not t["completed"]:
                continue
            if domain and t.get("domain") != domain:
                continue
            if overdue_only and not t.get("is_overdue"):
                continue
            filtered.append(t)

        overdue_count = sum(1 for t in filtered if t.get("is_overdue"))

        return {
            "actions": filtered,
            "total": len(filtered),
            "overdue_count": overdue_count,
        }

    # ─── Markdown 读写 ───────────────────────────────────

    def _read_todos(self) -> str:
        """读取 todos.md 文件内容."""
        self.actions_dir.mkdir(parents=True, exist_ok=True)
        if self.todos_file.exists():
            return self.todos_file.read_text(encoding="utf-8")
        return ""

    def _write_todos(self, content: str) -> None:
        """写入 todos.md 文件."""
        self.actions_dir.mkdir(parents=True, exist_ok=True)
        # 更新 frontmatter 中的 modified 时间
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        content = re.sub(
            r'modified: "[^"]*"',
            f'modified: "{now_str}"',
            content,
        )
        self.todos_file.write_text(content, encoding="utf-8")

    def _build_task_line(
        self,
        title: str,
        domain: str,
        priority: str,
        due_date: str,
    ) -> str:
        """构建 Obsidian Tasks 格式的任务行.

        格式: - [ ] 标题 📅 YYYY-MM-DD ⏫ #action/domain

        Args:
            title: 任务标题
            domain: 领域
            priority: 优先级
            due_date: 截止日期

        Returns:
            格式化的任务行字符串
        """
        parts = [f"- [ ] {title}"]

        if due_date:
            parts.append(f"📅 {due_date}")

        # 只有 high 和 low 才加优先级标记，medium 不加（减少噪音）
        if priority == "high":
            parts.append("⏫")
        elif priority == "low":
            parts.append("🔽")

        parts.append(f"#action/{domain}")

        return " ".join(parts)

    def _insert_task_in_section(
        self,
        content: str,
        section_header: str,
        task_line: str,
        detail_line: str = "",
        source_line: str = "",
    ) -> str:
        """在指定 section 的末尾插入任务.

        在 section 的最后一个 `- [ ]` 或 `- [x]` 行（及其引用行）之后插入。
        如果 section 不存在，在 `## ✅ 已完成` 之前创建新 section。

        Args:
            content: 完整的 markdown 内容
            section_header: 要插入的 section 标题（如 "## 🎬 创作"）
            task_line: 任务行
            detail_line: 详情引用行
            source_line: 来源引用行

        Returns:
            更新后的完整 markdown 内容
        """
        lines = content.split("\n")

        # 查找 section 位置
        section_start = None
        section_end = None

        for i, line in enumerate(lines):
            if line.strip() == section_header:
                section_start = i
            elif section_start is not None and line.startswith("## "):
                section_end = i
                break

        # 构建要插入的行
        insert_lines = [task_line]
        if detail_line:
            insert_lines.append(detail_line)
        if source_line:
            insert_lines.append(source_line)

        if section_start is not None:
            # section 存在，找最后一个任务行（含其引用行）的位置
            insert_pos = section_start + 1
            # 跳过 section 内的内容，找到最后一个非空行
            for i in range(section_start + 1, section_end or len(lines)):
                line = lines[i].strip()
                if line.startswith("- [") or line.startswith(">") or line == "":
                    insert_pos = i + 1
                elif line.startswith("## ") or line.startswith("---"):
                    break
                else:
                    insert_pos = i + 1

            # 在最后一个任务块之后插入
            for j, insert_line in enumerate(insert_lines):
                lines.insert(insert_pos + j, insert_line)
        else:
            # section 不存在，在 "## ✅ 已完成" 之前创建
            done_section_idx = None
            for i, line in enumerate(lines):
                if "## ✅ 已完成" in line:
                    done_section_idx = i
                    break

            if done_section_idx is not None:
                # 在 "已完成" 之前插入新 section
                new_section = [
                    "",
                    section_header,
                    "",
                ] + insert_lines + [""]
                for j, new_line in enumerate(new_section):
                    lines.insert(done_section_idx + j, new_line)
            else:
                # 文件末尾追加
                lines.extend(["", section_header, ""] + insert_lines)

        return "\n".join(lines)

    # ─── 解析 Markdown Tasks ──────────────────────────────

    def _parse_tasks(self, content: str) -> list[dict]:
        """从 todos.md 解析所有任务.

        Returns:
            list of dict，每个 dict 包含 title, completed, domain, priority, due_date, is_overdue
        """
        tasks = []
        now = datetime.now()
        current_domain = "practice"

        for line in content.split("\n"):
            # 检测 section 标题来确定 domain
            for domain, section_name in self.DOMAIN_SECTIONS.items():
                if f"## {section_name}" in line:
                    current_domain = domain
                    break

            # 解析任务行
            task_match = re.match(r"- \[([ xX])\] (.+)", line)
            if not task_match:
                continue

            completed = task_match.group(1).lower() == "x"
            text = task_match.group(2)

            # 提取截止日期
            due_match = re.search(r"📅\s*(\d{4}-\d{2}-\d{2})", text)
            due_date = due_match.group(1) if due_match else ""

            # 提取优先级
            priority = "medium"
            if "⏫" in text:
                priority = "high"
            elif "🔽" in text:
                priority = "low"

            # 提取 domain tag（覆盖 section 推断）
            domain_match = re.search(r"#action/(\w+)", text)
            if domain_match:
                tag_domain = domain_match.group(1)
                if tag_domain in self.VALID_DOMAINS:
                    current_domain = tag_domain

            # 清理标题（移除元数据）
            title = text
            title = re.sub(r"\s*📅\s*\d{4}-\d{2}-\d{2}", "", title)
            title = re.sub(r"\s*[⏫🔼🔽]", "", title)
            title = re.sub(r"\s*#action/\w+", "", title)
            title = re.sub(r"\s*✅\s*\d{4}-\d{2}-\d{2}", "", title)  # 完成日期
            title = title.strip()

            # 判断是否过期
            is_overdue = False
            if due_date and not completed:
                try:
                    due_dt = datetime.strptime(due_date, "%Y-%m-%d")
                    if now > due_dt:
                        is_overdue = True
                except ValueError:
                    pass

            tasks.append({
                "title": title,
                "completed": completed,
                "domain": current_domain,
                "priority": priority,
                "due_date": due_date,
                "is_overdue": is_overdue,
            })

        return tasks

    # ─── actions.json 同步 ──────────────────────────────

    def sync_completed_to_json(self) -> dict:
        """将 todos.md 中已勾完的任务同步到 actions.json.

        扫描 todos.md 中 completed 的任务，如果 actions.json 中存在
        title 匹配的条目且 status != "completed"，则更新其 status。

        Returns:
            同步结果
        """
        import json as _json

        if not self.legacy_json.exists():
            return {"message": "actions.json 不存在，无需同步", "synced": 0}

        # 读取 todos.md 中的已完成任务
        content = self._read_todos()
        tasks = self._parse_tasks(content)
        completed_titles = {t["title"] for t in tasks if t["completed"]}

        if not completed_titles:
            return {"message": "暂无已完成任务", "synced": 0}

        # 读取 actions.json
        try:
            raw = self.legacy_json.read_text(encoding="utf-8")
            actions = _json.loads(raw)
        except (ValueError, _json.JSONDecodeError):
            return {"error": "actions.json 解析失败", "synced": 0}

        # 同步状态
        synced = 0
        if isinstance(actions, list):
            for action in actions:
                title = action.get("title", "")
                if title in completed_titles and action.get("status") != "completed":
                    action["status"] = "completed"
                    action["completed_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    synced += 1
        elif isinstance(actions, dict):
            # 可能是 {items: [...]} 结构
            items = actions.get("items", actions.get("actions", []))
            for action in items:
                title = action.get("title", "")
                if title in completed_titles and action.get("status") != "completed":
                    action["status"] = "completed"
                    action["completed_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    synced += 1

        if synced > 0:
            self.legacy_json.write_text(
                _json.dumps(actions, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

        return {
            "message": f"✅ 已同步 {synced} 个已完成任务到 actions.json",
            "synced": synced,
            "total_completed": len(completed_titles),
        }
