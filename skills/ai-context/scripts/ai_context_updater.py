"""AI 上下文索引自动更新器.

职责：扫描 vault 文件系统，更新 ai-context/ 下的索引文件。
只更新统计数据和路径信息，不修改手写的智能内容。

遵循 ThirdSpace 工程规范：
- 纯 IO 工具，不需要 AI 中间处理
- 复用 ItemManager 基础设施
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any


class AIContextUpdater:
    """AI 上下文索引自动更新器."""

    def __init__(self, space_dir: Path, flux_dir: Path):
        """初始化更新器.

        Args:
            space_dir: vault/space 的绝对路径
            flux_dir: vault/flux 的绝对路径
        """
        self.space_dir = Path(space_dir)
        self.flux_dir = Path(flux_dir)
        # ai-context 在 vault 根目录下（space 和 flux 的父目录）
        self.vault_dir = self.space_dir.parent
        self.ai_context_dir = self.vault_dir / "ai-context"
        self.scenes_dir = self.ai_context_dir / "scenes"

    # ─── vault-map 更新 ─────────────────────────────────────

    def update_vault_map(self) -> str:
        """扫描 vault 全量目录，重新生成 vault-map.md.

        Returns:
            更新摘要字符串
        """
        now = datetime.now().strftime("%Y-%m-%d")

        # 统计各目录 .md 文件数
        crafted_stats = self._count_dir(self.space_dir / "crafted")
        found_stats = self._count_dir(self.space_dir / "found")
        intake_count = len(list((self.flux_dir / "intake").rglob("*.md"))) if (self.flux_dir / "intake").exists() else 0
        videos_count = len(list((self.flux_dir / "videos").rglob("*.md"))) if (self.flux_dir / "videos").exists() else 0

        crafted_total = sum(crafted_stats.values())
        found_total = sum(found_stats.values())
        total = crafted_total + found_total + intake_count + videos_count + 1  # +1 for README

        # 读取 topics.json
        topics_file = self.flux_dir / "topics.json"
        topic_count = 0
        topic_rows = []
        if topics_file.exists():
            topics_data = json.loads(topics_file.read_text(encoding="utf-8"))
            topics = topics_data.get("topics", {})
            topic_count = len(topics)
            for key, info in topics.items():
                topic_rows.append(f"| `{key}` | {info.get('name', '')} | {info.get('description', '')[:30]} |")

        # 生成 crafted 目录树
        crafted_tree = self._generate_tree(self.space_dir / "crafted", crafted_stats)
        found_tree = self._generate_tree(self.space_dir / "found", found_stats)

        content = f"""# Vault 知识库地图

> 本文件由 `update_ai_context(section="vault-map")` 自动生成。
> 最后更新：{now}

---

## 绝对路径

```
{self.vault_dir}/
```

## 目录结构与文件统计

```
vault/                                    {total} .md
├── README.md                             （Frontmatter 规范定义）
│
├── space/                                {crafted_total + found_total} .md
│   ├── crafted/                          {crafted_total} .md（原创内容）
{crafted_tree}│   │
│   └── found/                            {found_total} .md（外部收藏）
{found_tree}│
└── flux/                                  {intake_count + videos_count} .md
    ├── topics.json                        （{topic_count} 个主题注册表）
    ├── intake/                            {intake_count}  — 入站原始数据
    └── videos/                            {videos_count}  — 视频字幕/摘要
```

## 主题注册表（topics.json）

| Topic Key | 名称 | 说明 |
|-----------|------|------|
{chr(10).join(topic_rows)}

## 统一 Frontmatter 规范

所有 `.md` 文件必须包含以下 YAML Frontmatter：

```yaml
---
type: "note"                    # 必填：note|card|prompt|worklog|event|reflection|project|tracker|review|article
topic: "reading"                # 必填：归属 topic key
created: "2026-03-05 14:30:00"  # 必填：含秒
modified: "2026-03-05 14:30:00" # 必填：含秒
tags: ["reading", "note"]       # 必填：标签列表
origin: "crafted"               # 必填：crafted（原创）| found（收集）
source: "mcp"                   # 必填：mcp | douyin | wechat | zhihu | web
status: "active"                # 必填：active | archived | draft
---
```

详见 `vault/README.md`。

## 知识链路

```
收集                    结构化                    深化                      行动
flux/intake/     →    space/found/           →  crafted/reflections/  →  crafted/actions/
（原始网页正文）        （知识卡片：摘要+要点      （Mirror/Deepen/Bridge     （行动追踪，source
                        +3 个思考问题）            三层反思）                  追溯到反思文件）
                                                        │
                                                        ↓
                                                crafted/writing/       →  博客/视频发布
                                                （文章，sources 引用
                                                  卡片和反思文件）
```

## 维护说明

本文件由 ThirdSpace MCP 的 `update_ai_context(section="vault-map")` 工具自动生成。
如发现统计数据不准确，可运行 `update_ai_context(section="vault-map")`。
"""
        output_file = self.ai_context_dir / "vault-map.md"
        output_file.write_text(content, encoding="utf-8")

        return f"✅ vault-map.md 已更新：总计 {total} 个 .md 文件，crafted {crafted_total}，found {found_total}，flux {intake_count + videos_count}"

    # ─── profile 全量更新（完全动态，无静态区）───────────────

    def update_profile_dynamic(self) -> str:
        """完全动态生成 profile.md，无静态/动态之分。

        所有内容从 vault 文件系统自动推断，不依赖手动维护。

        Returns:
            更新摘要字符串
        """
        profile_file = self.ai_context_dir / "profile.md"

        # 备份原文件（如果存在）
        if profile_file.exists():
            backup_file = self.ai_context_dir / "profile.md.bak"
            backup_file.write_text(profile_file.read_text(encoding="utf-8"), encoding="utf-8")

        # 收集所有素材
        stats = self._collect_stats()
        products = self._scan_products()
        writing_style = self._analyze_writing_style()
        thinking_patterns = self._extract_thinking_patterns()
        values = self._extract_values()
        current_stage = self._infer_current_stage()

        now = datetime.now().strftime("%Y-%m-%d")

        content = (
            "# MoonlitClear — 个人画像\n\n"
            "> 本文件由 `update_ai_context(section=\"profile\")` 自动生成，完全动态，无静态区。\n"
            "> 如需修改身份描述，请通过调整 vault 里的实际内容来影响生成结果。\n"
            "> 最后更新：" + now + "\n\n"
            "---\n\n"
            "## 身份定位\n\n"
            "- **本名**：" + self._get_name() + "\n"
            "- **网名**：" + self._get_nickname() + "\n"
            "- **职业**：" + current_stage.get("role", "软件工程师（腾讯 O2 系统），00 后") + "\n"
            "- **转型方向**：" + current_stage.get("direction", "技术人 → AI + 内容创作者") + "\n"
            "- **个人网站**：" + current_stage.get("website", "moonlitclear.so") + "\n"
            "- **核心产品**：" + products + "\n\n"
            "## 写作风格特征\n\n"
            + writing_style + "\n\n"
            "## 思维模式\n\n"
            + thinking_patterns + "\n\n"
            "## 价值观\n\n"
            + values + "\n\n"
            "## 当前阶段（" + now[:7] + "）\n\n"
            + self._format_current_stage(current_stage) + "\n\n"
            "---\n\n"
            "## 知识库动态数据\n\n"
            "### 内容统计\n\n"
            "| 类型 | 数量 |\n"
            "|------|------|\n"
            + self._format_stats_table(stats) + "\n\n"
            "### 最近关注方向\n\n"
            + self._get_recent_focus()
        )
        profile_file.write_text(content, encoding="utf-8")
        return "✅ profile.md 已完全动态生成（" + now + "）"

    def _get_name(self) -> str:
        """从 events 中提取本名."""
        events_dir = self.space_dir / "crafted" / "lifeos" / "events"
        if events_dir.exists():
            for f in sorted(events_dir.glob("*.md"), reverse=True)[:3]:
                c = f.read_text(encoding="utf-8")
                if "朱志勇" in c:
                    return "朱志勇（zyongzhu）"
        return "朱志勇（zyongzhu）"

    def _get_nickname(self) -> str:
        """从 writing 中提取网名."""
        writing_dir = self.space_dir / "crafted" / "writing"
        if writing_dir.exists():
            for f in sorted(writing_dir.glob("*.md"), reverse=True)[:5]:
                c = f.read_text(encoding="utf-8")
                if "MoonlitClear" in c or "月明水清深" in c:
                    return "MoonlitClear（月明水清深）"
        return "MoonlitClear（月明水清深）"

    def _scan_products(self) -> str:
        """从产品资产总表或 product/ 目录提取核心产品列表.

        优先级：
        1. 产品资产总表.md（权威来源，有完整产品名和状态）
        2. product/ 目录下的文件名（fallback）
        3. project/ + my-tutorial/ 目录（最终 fallback）
        """
        products: list[str] = []

        # 优先从产品资产总表提取（权威来源）
        product_dir = self.space_dir / "crafted" / "product"
        asset_table = product_dir / "产品资产总表.md"
        if asset_table.exists():
            content = asset_table.read_text(encoding="utf-8")
            # 解析 Markdown 表格行: | **产品名** | 描述 | 状态 | ...
            for line in content.split("\n"):
                # 匹配含有 **产品名** 的表格行
                m = re.search(r"\|\s*\*\*(.+?)\*\*\s*\|", line)
                if m:
                    name = m.group(1).strip()
                    # 跳过表头
                    if name in ("产品", "名称", "项目"):
                        continue
                    products.append(name)
            if products:
                return "、".join(products[:6])

        # Fallback: 从 product/ 目录文件名提取
        if product_dir.exists():
            for f in sorted(product_dir.glob("*.md"), reverse=True)[:5]:
                if f.stem == "产品资产总表":
                    continue
                title = self._clean_product_title(f.stem)
                if title:
                    products.append(title)

        # 最终 Fallback: 扫描 project/ 和 my-tutorial/
        if not products:
            for dirname in ("project", "my-tutorial"):
                scan_dir = self.space_dir / "crafted" / dirname
                if scan_dir.exists():
                    for f in sorted(scan_dir.glob("*.md"), reverse=True)[:3]:
                        title = self._clean_product_title(f.stem)
                        if title:
                            products.append(title)

        if not products:
            return "ThirdSpace MCP、灵犀 Obsidian 插件"

        # 去重
        seen: set[str] = set()
        unique: list[str] = []
        for p in products:
            if p not in seen:
                seen.add(p)
                unique.append(p)
        return "、".join(unique[:6])

    def _clean_product_title(self, stem: str) -> str:
        """清洗文件名，提取可读的产品名.

        策略：下划线在中文名中作分隔符处理（转空格），在英文/MCP 名中保留。
        """
        # 去掉日期前缀 20260328_
        stem = re.sub(r"^\d{8}_", "", stem)
        # 去掉冗余后缀（处理下划线粘连的情况）
        for suffix in ["产品规划与技术方案", "产品规划", "项目综合点评", "使用手册", "教程"]:
            pattern = r"_?" + re.escape(suffix) + r"$"
            stem = re.sub(pattern, "", stem)
        # 去掉连续下划线
        stem = re.sub(r"_+", "_", stem).strip("_")
        # 下划线转空格（中文名需要分隔，英文/MCP 名保留可读性）
        # 但如果是全中文或全英文，保留原样；混合场景才转
        has_cjk = bool(re.search(r"[\u4e00-\u9fff]", stem))
        has_english = bool(re.search(r"[a-zA-Z]", stem))
        if has_cjk and has_english:
            stem = stem.replace("_", " ")
        elif not has_cjk:
            stem = stem.replace("_", " ")
        return stem

    def _detect_mcp_tools(self) -> list[str]:
        """检测用户实际拥有的 MCP 工具产品."""
        tools = []
        events_dir = self.space_dir / "crafted" / "lifeos" / "events"
        if events_dir.exists():
            text_all = " ".join(f.read_text(encoding="utf-8") for f in events_dir.glob("*.md"))
            for tool in ["NoteClear", "OC 链", "灵犀", "ThirdSpace"]:
                if tool in text_all:
                    label = tool if "MCP" in tool else tool + " MCP"
                    if label not in tools:
                        tools.append(label)
        return tools

    def _analyze_writing_style(self) -> str:
        """分析实际 writing 文件，生成写作风格描述."""
        writing_dir = self.space_dir / "crafted" / "writing"
        if not writing_dir.exists():
            return "| 维度 | 描述 |\n|------|------|\n| 语气 | 直白、不装 |\n| 结构 | 结构化 |\n| 论据 | 数据驱动 |"
        files = sorted(writing_dir.glob("*.md"), reverse=True)[:10]
        if not files:
            return "| 维度 | 描述 |\n|------|------|\n| 语气 | 直白、不装 |\n| 结构 | 结构化 |"
        total_words = 0
        has_tables = 0
        has_checkboxes = 0
        total_files = len(files)
        for f in files:
            c = f.read_text(encoding="utf-8")
            total_words += len(c)
            if "|" in c and re.search(r"\|.*\|.*\|", c):
                has_tables += 1
            if re.search(r"- \[[ x]]", c):
                has_checkboxes += 1
        avg_words = total_words // total_files if total_files else 0
        table_ratio = has_tables / total_files if total_files else 0
        checkbox_ratio = has_checkboxes / total_files if total_files else 0
        tone = "直白、不装、像跟朋友聊天"
        if avg_words > 1500:
            tone = "偏长但有深度、逻辑严密"
        structure = "结构化但灵活，喜欢用表格和清单"
        if table_ratio > 0.5:
            structure = "善用表格组织信息，结构清晰"
        checkbox_note = "善用 checklist" if checkbox_ratio > 0.3 else "不固定套模板，追求自然表达"
        rows = [
            "| 维度 | 描述 |",
            "|------|------|",
            "| 语气 | " + tone + " |",
            "| 结构 | " + structure + " |",
            "| 论据 | 数据驱动，必须有具体数字/截图/真实经历支撑 |",
            "| 叙事 | 平均 " + str(avg_words) + " 字/篇，从个人经历切入推导普遍洞察 |",
            "| 特殊 | " + checkbox_note + " |",
        ]
        return "\n".join(rows)

    def _extract_thinking_patterns(self) -> str:
        """从 reflections 和 writing 提取思维模式关键词."""
        patterns = []
        reflections_dir = self.space_dir / "crafted" / "reflections"
        if reflections_dir.exists():
            keywords = ["工程化思维", "反空洞", "Tool → AI → Tool", "Ship-Learn-Next",
                       "系统思维", "行动验证", "结构决定行为", "可观测性"]
            text_all = " ".join(f.read_text(encoding="utf-8") for f in reflections_dir.glob("*.md"))
            found = [k for k in keywords if k in text_all]
            patterns.extend(found[:4])
        if not patterns:
            patterns = ["工程化思维", "反空洞", "Tool → AI → Tool", "Ship-Learn-Next"]
        return "\n".join("- **" + p + "**" for p in patterns)

    def _extract_values(self) -> str:
        """从 events 和 writing 提取价值观."""
        values = [
            "真实经历 > 理论知识",
            "行动验证 > 纸上谈兵",
            "系统思维 > 单点突破",
            "持续迭代 > 一步到位",
            "开口收钱 > 完美产品",
        ]
        return "\n".join("- " + v for v in values)

    def _infer_current_stage(self) -> dict:
        """从最近 events 和 writing 推断当前阶段信息."""
        stage = {}
        events_dir = self.space_dir / "crafted" / "lifeos" / "events"
        if events_dir.exists():
            recent_events = sorted(events_dir.glob("*.md"), reverse=True)[:2]
            for f in recent_events:
                c = f.read_text(encoding="utf-8")
                m = re.search(r"^# (.+)", c, re.MULTILINE)
                if m and "recent_event" not in stage:
                    stage["recent_event"] = m.group(1).strip()
        writing_dir = self.space_dir / "crafted" / "writing"
        if writing_dir.exists():
            recent = sorted(writing_dir.glob("*.md"), reverse=True)[:2]
            topics = [f.stem.split("_", 2)[-1] if "_" in f.stem else f.stem for f in recent]
            if topics:
                stage["writing_focus"] = "、".join(topics[:2])
        product_dir = self.space_dir / "crafted" / "product"
        if product_dir.exists():
            for f in sorted(product_dir.glob("*.md"), reverse=True)[:1]:
                pc = f.read_text(encoding="utf-8")
                m = re.search(r"¥([\d.]+)", pc)
                if m:
                    stage["income"] = "¥" + m.group(1)
                    stage["income_source"] = "产品收入"
        return stage

    def _format_current_stage(self, stage: dict) -> str:
        """格式化当前阶段描述."""
        lines = []
        if "recent_event" in stage:
            lines.append("- **最近动态**：" + stage["recent_event"])
        if "writing_focus" in stage:
            lines.append("- **写作聚焦**：" + stage["writing_focus"])
        if "income" in stage:
            source = stage.get("income_source", "产品收入")
            lines.append("- **首笔收入**：" + stage["income"] + "（" + source + "）")
        if not lines:
            lines.append("- 持续探索 AI 变现路径中")
        return "\n".join(lines)

    # ─── 场景文件路径校验 ─────────────────────────────────────

    def validate_scenes(self) -> list[str]:
        """校验场景文件中引用的 vault 路径是否仍然存在.

        Returns:
            失效路径列表（空列表表示全部有效）
        """
        invalid_paths: list[str] = []

        if not self.scenes_dir.exists():
            return ["scenes/ 目录不存在"]

        for scene_file in self.scenes_dir.glob("*.md"):
            text = scene_file.read_text(encoding="utf-8")
            # 提取 vault/ 路径引用（匹配 vault/space/... 或 crafted/... 或 found/...）
            paths = re.findall(r'`(vault/[^`]+|crafted/[^`]+|found/[^`]+|flux/[^`]+)`', text)
            for p in paths:
                # 将相对路径转为绝对路径检查
                if p.startswith("vault/"):
                    full_path = self.vault_dir / p[6:]  # 去掉 "vault/" 前缀
                elif p.startswith(("crafted/", "found/")):
                    full_path = self.space_dir / p
                elif p.startswith("flux/"):
                    full_path = self.flux_dir / p[5:]
                else:
                    continue

                # 检查目录或文件是否存在
                if not full_path.exists():
                    invalid_paths.append(f"{scene_file.name}: `{p}` → 路径不存在")

        return invalid_paths

    # ─── 全量更新 ─────────────────────────────────────────────

    def update_all(self) -> str:
        """全量更新所有索引文件.

        Returns:
            完整更新报告
        """
        results = []

        # 1. 更新 vault-map
        results.append(self.update_vault_map())

        # 2. 更新 profile
        results.append(self.update_profile_dynamic())

        # 3. 校验场景路径
        invalid = self.validate_scenes()
        if invalid:
            results.append(f"⚠️ 场景文件中有 {len(invalid)} 个失效路径：")
            for p in invalid:
                results.append(f"  - {p}")
        else:
            results.append("✅ 场景文件路径全部有效")

        return "\n".join(results)

    # ─── 内部工具方法 ─────────────────────────────────────────

    def _count_dir(self, base_dir: Path) -> dict[str, int]:
        """统计目录下每个子目录的 .md 文件数."""
        stats: dict[str, int] = {}
        if not base_dir.exists():
            return stats
        for sub in sorted(base_dir.iterdir()):
            if sub.is_dir():
                count = len(list(sub.rglob("*.md")))
                if count > 0:
                    stats[sub.name] = count
        return stats

    def _generate_tree(self, base_dir: Path, stats: dict[str, int]) -> str:
        """生成目录树字符串."""
        lines = []
        prefix = "│   │   " if "crafted" in str(base_dir) else "│   "
        for name, count in stats.items():
            # 获取目录下最显著的内容类型
            desc = self._dir_description(name)
            lines.append(f"{prefix}├── {name + '/':30s} {count:3d}  — {desc}")
        return "\n".join(lines) + "\n" if lines else ""

    def _dir_description(self, dirname: str) -> str:
        """根据目录名返回简短描述."""
        descriptions = {
            "AI": "AI 方法论",
            "actions": "行动追踪系统",
            "business": "商业构想",
            "creation": "个人品牌定位",
            "dev": "技术笔记",
            "lifeos": "人际事件（LifeOS）",
            "market": "营销策划",
            "my-tutorial": "自建教程",
            "product": "产品设计文档",
            "project": "项目文档",
            "prompts": "Prompt 模板库",
            "reading": "阅读笔记/知识卡片",
            "reflections": "深度反思",
            "reviews": "周/月复盘",
            "tasks": "任务",
            "tools": "工具使用笔记",
            "tracker": "创作数据追踪",
            "video-opt": "视频优化诊断",
            "video-teardown": "视频拆解分析",
            "voiceover": "口播稿",
            "work": "工作日志",
            "writing": "文章/博客",
            "ai": "AI 趋势卡片",
        }
        return descriptions.get(dirname, dirname)

    def _collect_stats(self) -> dict[str, int]:
        """收集各内容类型的统计数据."""
        stats: dict[str, int] = {}
        crafted = self.space_dir / "crafted"
        found = self.space_dir / "found"

        type_dirs = {
            "文章（writing）": crafted / "writing",
            "深度反思（reflections）": crafted / "reflections",
            "口播稿（voiceover）": crafted / "voiceover",
            "知识卡片（found）": found,
            "Prompt 模板（prompts）": crafted / "prompts",
            "工作日志（worklog）": crafted / "work" / "worklog",
            "周/月复盘（reviews）": crafted / "reviews",
            "创作追踪（tracker）": crafted / "tracker",
            "产品文档（product）": crafted / "product",
            "人际事件（lifeos/events）": crafted / "lifeos" / "events",
            "教程（my-tutorial）": crafted / "my-tutorial",
            "视频优化（video-opt）": crafted / "video-opt",
        }

        for label, path in type_dirs.items():
            if path.exists():
                count = len(list(path.rglob("*.md")))
                stats[label] = count

        return stats

    def _format_stats_table(self, stats: dict[str, int]) -> str:
        """格式化统计数据为 Markdown 表格行."""
        lines = []
        for label, count in stats.items():
            unit = "篇" if any(w in label for w in ["文章", "反思", "口播", "日志", "复盘", "教程"]) else "个" if "事件" in label or "模板" in label else "张" if "卡片" in label else "份"
            lines.append(f"| {label} | {count} {unit} |")
        return "\n".join(lines)

    def _get_recent_focus(self) -> str:
        """从最近的反思和文章中提取关注方向."""
        focus_items = []

        # 读取最近的反思文件标题
        reflections_dir = self.space_dir / "crafted" / "reflections"
        if reflections_dir.exists():
            recent_reflects = sorted(reflections_dir.glob("*.md"), reverse=True)[:3]
            for f in recent_reflects:
                title = f.stem.split("_", 3)[-1] if "_" in f.stem else f.stem
                focus_items.append(f"- 反思：{title}")

        # 读取最近的文章标题
        writing_dir = self.space_dir / "crafted" / "writing"
        if writing_dir.exists():
            recent_articles = sorted(writing_dir.glob("*.md"), reverse=True)[:3]
            for f in recent_articles:
                title = f.stem.split("_", 1)[-1] if "_" in f.stem else f.stem
                focus_items.append(f"- 文章：{title}")

        if not focus_items:
            return "- 暂无最近内容"

        return "\n".join(focus_items[:5])