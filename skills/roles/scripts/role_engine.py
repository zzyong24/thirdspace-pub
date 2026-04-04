"""Role Engine — 多角色 AI 协作系统核心引擎.

角色系统设计：
- 每个角色 = System Prompt + 知识背景 + 专用工具集 + 工作流
- 角色间通过 vault 文件系统协作（无需实时通信）
- 工具只负责 IO，智能分析交给 AI

核心功能：
1. 角色管理：加载、切换、列表
2. 营销工具：内容草稿、图片生成、钩子诊断、发布提醒
3. 产品工具：产品规格、用户反馈、Roadmap 更新
4. 商业工具：收入报告、定价分析、转化漏斗
5. 技术工具：技术方案文档
6. 运营工具：用户洞察、社群摘要
7. 视频工具：视频脚本生成、视频渲染、视频转写
"""

from __future__ import annotations

import re
import json
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional


class RoleEngine:
    """多角色 AI 协作系统引擎."""

    def __init__(self, context_dir: Path, tools_config: Any = None):
        """初始化.

        Args:
            context_dir: vault/space 目录路径
            tools_config: ToolsConfig 实例（可选，用于外部工具路径）
        """
        self.context_dir = Path(context_dir)
        self.vault_root = self.context_dir.parent
        self.definitions_dir = (
            Path(__file__).parent.parent / "definitions"
        )
        self._current_role: Optional[str] = None
        self._roles_cache: dict[str, dict] = {}
        self._tools_config = tools_config

    # ═══════════════════════════════════════════════════════════
    # 角色管理
    # ═══════════════════════════════════════════════════════════

    def _load_role_definition(self, role_name: str) -> Optional[dict]:
        """加载角色定义文件.

        Args:
            role_name: 角色名称（如 marketing, product, tech, business, operations）

        Returns:
            角色定义字典，包含 name, display_name, description, tools,
            knowledge_dirs, system_prompt
        """
        if role_name in self._roles_cache:
            return self._roles_cache[role_name]

        role_file = self.definitions_dir / f"{role_name}.md"
        if not role_file.exists():
            return None

        content = role_file.read_text(encoding="utf-8")
        role_def = self._parse_role_frontmatter(content)
        if role_def:
            self._roles_cache[role_name] = role_def
        return role_def

    def _parse_role_frontmatter(self, content: str) -> Optional[dict]:
        """解析角色定义文件的 YAML frontmatter.

        支持的字段：name, display_name, description, tools, knowledge_dirs, system_prompt
        """
        fm_match = re.match(r"^---\s*\n(.*?)\n---", content, re.DOTALL)
        if not fm_match:
            return None

        raw = fm_match.group(1)
        result: dict[str, Any] = {}

        # 解析简单的 key: value 对和列表
        current_key = None
        current_list: list[str] = []
        multiline_key = None
        multiline_lines: list[str] = []

        for line in raw.split("\n"):
            # 多行字符串模式（system_prompt: |）
            if multiline_key:
                if line and (line[0] == " " or line[0] == "\t"):
                    multiline_lines.append(line.strip())
                    continue
                elif line.strip() == "":
                    multiline_lines.append("")
                    continue
                else:
                    result[multiline_key] = "\n".join(multiline_lines).strip()
                    multiline_key = None
                    multiline_lines = []

            # 列表项
            if current_key and line.strip().startswith("- "):
                item = line.strip()[2:].strip().strip('"').strip("'")
                # 去掉行内注释
                if "#" in item:
                    item = item[:item.index("#")].strip()
                current_list.append(item)
                continue
            elif current_key and current_list:
                result[current_key] = current_list
                current_key = None
                current_list = []

            # key: value 对
            if ":" in line and not line.strip().startswith("-"):
                key, _, value = line.partition(":")
                key = key.strip()
                value = value.strip()

                if value == "|":
                    multiline_key = key
                    multiline_lines = []
                elif value == "" or value.startswith("\n"):
                    current_key = key
                    current_list = []
                else:
                    result[key] = value.strip('"').strip("'")

        # 收尾
        if current_key and current_list:
            result[current_key] = current_list
        if multiline_key:
            result[multiline_key] = "\n".join(multiline_lines).strip()

        return result if result.get("name") else None

    def list_roles(self) -> list[dict]:
        """列出所有可用角色.

        Returns:
            角色列表，每个元素包含 name, display_name, description, is_active
        """
        roles = []
        if not self.definitions_dir.exists():
            return roles

        for md_file in sorted(self.definitions_dir.glob("*.md")):
            if md_file.name.startswith("_"):
                continue  # 跳过 _global.md 等非角色文件
            role_def = self._load_role_definition(md_file.stem)
            if role_def:
                roles.append({
                    "name": role_def.get("name", md_file.stem),
                    "display_name": role_def.get("display_name", md_file.stem),
                    "description": role_def.get("description", ""),
                    "tools": role_def.get("tools", []),
                    "is_active": self._current_role == role_def.get("name"),
                })
        return roles

    def _load_global_preamble(self) -> str:
        """加载全局共识（_global.md），注入到每个角色的 system_prompt 前面."""
        global_file = self.definitions_dir / "_global.md"
        if not global_file.exists():
            return ""

        content = global_file.read_text(encoding="utf-8")
        # _global.md 不是标准角色文件，直接提取 system_prompt 或全文
        # 如果有 frontmatter 就跳过，取正文
        if content.startswith("---"):
            parts = content.split("---", 2)
            if len(parts) >= 3:
                return parts[2].strip()
        # 如果是纯 Markdown（以 # 开头），直接用全文
        return content.strip()

    def activate_role(self, role_name: str) -> dict:
        """激活指定角色.

        Args:
            role_name: 角色名称

        Returns:
            角色激活结果，包含 system_prompt、知识背景摘要
        """
        role_def = self._load_role_definition(role_name)
        if not role_def:
            available = [f.stem for f in self.definitions_dir.glob("*.md")]
            return {
                "error": f"角色 '{role_name}' 不存在",
                "available_roles": available,
            }

        self._current_role = role_name

        # 拼接全局共识 + 角色专属 prompt
        global_preamble = self._load_global_preamble()
        role_prompt = role_def.get("system_prompt", "")
        full_prompt = f"{global_preamble}\n\n---\n\n{role_prompt}" if global_preamble else role_prompt

        # 扫描知识背景
        knowledge_summary = self._scan_knowledge_dirs(
            role_def.get("knowledge_dirs", [])
        )

        return {
            "role": role_def.get("name"),
            "display_name": role_def.get("display_name"),
            "system_prompt": full_prompt,
            "tools": role_def.get("tools", []),
            "knowledge_summary": knowledge_summary,
            "message": f"✅ 已切换到 {role_def.get('display_name', role_name)}",
        }

    def get_role_context(self, role_name: str) -> dict:
        """获取角色的完整上下文.

        Args:
            role_name: 角色名称

        Returns:
            角色上下文，包含知识库内容摘要、待办、最近产出
        """
        role_def = self._load_role_definition(role_name)
        if not role_def:
            return {"error": f"角色 '{role_name}' 不存在"}

        # 知识背景
        knowledge = self._scan_knowledge_dirs(
            role_def.get("knowledge_dirs", [])
        )

        # 最近产出（扫描角色对应的输出目录）
        recent_outputs = self._scan_recent_outputs(role_name)

        # 待办事项
        pending_actions = self._scan_pending_actions(role_name)

        # 拼接全局共识 + 角色专属 prompt
        global_preamble = self._load_global_preamble()
        role_prompt = role_def.get("system_prompt", "")
        full_prompt = f"{global_preamble}\n\n---\n\n{role_prompt}" if global_preamble else role_prompt

        return {
            "role": role_def.get("name"),
            "display_name": role_def.get("display_name"),
            "system_prompt": full_prompt,
            "knowledge": knowledge,
            "recent_outputs": recent_outputs,
            "pending_actions": pending_actions,
        }

    def _scan_knowledge_dirs(self, dirs: list[str]) -> dict:
        """扫描角色的知识背景目录.

        Returns:
            各目录的文件统计和最近文件摘要
        """
        result = {}
        for rel_dir in dirs:
            full_dir = self.context_dir / rel_dir
            if not full_dir.exists():
                result[rel_dir] = {"exists": False, "count": 0, "recent": []}
                continue

            files = []
            for md_file in full_dir.rglob("*.md"):
                try:
                    mtime = datetime.fromtimestamp(md_file.stat().st_mtime)
                    files.append({
                        "name": md_file.name,
                        "path": str(md_file.relative_to(self.context_dir)),
                        "mtime": mtime.isoformat(),
                    })
                except Exception:
                    continue

            files.sort(key=lambda f: f["mtime"], reverse=True)
            result[rel_dir] = {
                "exists": True,
                "count": len(files),
                "recent": files[:5],
            }
        return result

    def _scan_recent_outputs(self, role_name: str) -> list[dict]:
        """扫描角色最近的产出文件."""
        output_dirs = {
            "marketing": ["crafted/content-queue"],
            "product": ["crafted/product"],
            "business": ["crafted/business"],
            "tech": ["crafted/dev"],
            "operations": ["crafted/tracker"],
        }

        dirs = output_dirs.get(role_name, [])
        outputs = []
        cutoff = datetime.now() - timedelta(days=14)

        for rel_dir in dirs:
            full_dir = self.context_dir / rel_dir
            if not full_dir.exists():
                continue
            for md_file in full_dir.rglob("*.md"):
                try:
                    mtime = datetime.fromtimestamp(md_file.stat().st_mtime)
                    if mtime < cutoff:
                        continue
                    content = md_file.read_text(encoding="utf-8")
                    title_match = re.search(r"^# (.+)$", content, re.MULTILINE)
                    title = title_match.group(1).strip() if title_match else md_file.stem
                    outputs.append({
                        "name": md_file.name,
                        "title": title,
                        "path": str(md_file.relative_to(self.context_dir)),
                        "mtime": mtime.isoformat(),
                    })
                except Exception:
                    continue

        outputs.sort(key=lambda o: o["mtime"], reverse=True)
        return outputs[:10]

    def _scan_pending_actions(self, role_name: str) -> list[dict]:
        """扫描角色相关的待办事项（从 todos.md）."""
        todos_file = self.context_dir / "crafted" / "actions" / "todos.md"
        if not todos_file.exists():
            return []

        content = todos_file.read_text(encoding="utf-8")
        domain_map = {
            "marketing": "creation",
            "product": "practice",
            "business": "practice",
            "tech": "practice",
            "operations": "practice",
        }
        target_domain = domain_map.get(role_name, "practice")

        pending = []
        for line in content.split("\n"):
            if not line.strip().startswith("- [ ]"):
                continue
            # 简单过滤：检查 domain tag
            if f"#action/{target_domain}" in line or role_name in line.lower():
                title = re.sub(r"- \[ \] ", "", line).strip()
                title = re.sub(r"\s*📅.*$", "", title)
                pending.append({"title": title})

        return pending[:10]

    # ═══════════════════════════════════════════════════════════
    # 营销角色工具
    # ═══════════════════════════════════════════════════════════

    def draft_content(
        self,
        topic: str,
        platform: str = "xiaohongshu",
        style: str = "痛点先行",
    ) -> dict:
        """生成内容草稿的上下文素材（IO 工具，不生成智能内容）.

        从 vault 检索与 topic 相关的素材，按平台格式要求组织，
        交给 AI 生成最终内容。

        Args:
            topic: 内容主题
            platform: 目标平台 xiaohongshu | douyin | bilibili | jike
            style: 风格 痛点先行 | 故事驱动 | 数据说话 | 教程型

        Returns:
            dict 包含相关素材、平台格式要求、输出路径
        """
        # 收集相关素材
        materials = self._search_vault_materials(topic)

        # 平台格式要求
        platform_specs = {
            "xiaohongshu": {
                "name": "小红书",
                "title_max": 20,
                "body_max": 1000,
                "tags_count": "6-10",
                "image_count": "3-6",
                "image_format": "xhs",
                "image_ratio": "3:4",
                "tips": "标题必须有 emoji，正文口语化，末尾放标签",
            },
            "douyin": {
                "name": "抖音图文",
                "title_max": 30,
                "body_max": 500,
                "tags_count": "3-5",
                "image_count": "5-9",
                "image_format": "pyq",
                "image_ratio": "9:16",
                "tips": "每张图一个核心观点，文案要有节奏感",
            },
            "bilibili": {
                "name": "B站",
                "title_max": 50,
                "body_max": 5000,
                "tags_count": "3-5",
                "image_count": "1-3",
                "image_format": "free",
                "image_ratio": "16:9",
                "tips": "结构清晰，可转视频脚本，深度优先",
            },
            "jike": {
                "name": "即刻",
                "title_max": 0,
                "body_max": 300,
                "tags_count": "1-3",
                "image_count": "1-2",
                "image_format": "free",
                "image_ratio": "1:1",
                "tips": "短动态，话题标签，互动感强",
            },
        }

        spec = platform_specs.get(platform, platform_specs["xiaohongshu"])

        # 构建输出路径
        date_str = datetime.now().strftime("%Y%m%d")
        safe_topic = re.sub(r'[^\w\u4e00-\u9fff-]', '_', topic)[:30]
        output_filename = f"{date_str}_{safe_topic}_{platform}.md"
        output_dir = self.context_dir / "crafted" / "content-queue"
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / output_filename

        return {
            "topic": topic,
            "platform": platform,
            "platform_spec": spec,
            "style": style,
            "materials": materials,
            "output_path": str(output_path),
            "output_dir": str(output_dir),
            "message": f"📋 已收集 {topic} 相关素材，平台：{spec['name']}，等待 AI 生成内容",
        }

    def save_draft_content(
        self,
        output_path: str,
        title: str,
        content: str,
        platform: str,
        tags: list[str] | None = None,
    ) -> str:
        """保存 AI 生成的内容草稿到文件.

        Args:
            output_path: 输出文件路径
            title: 内容标题
            content: 内容正文（Markdown）
            platform: 目标平台
            tags: 标签列表

        Returns:
            保存的文件路径
        """
        now = datetime.now()
        time_str = now.strftime("%Y-%m-%d %H:%M:%S")

        tags_list = tags or []
        all_tags = ["content-queue", platform] + tags_list
        tags_str = ", ".join(f'"{t}"' for t in all_tags)

        md_content = f"""---
type: "content-draft"
topic: "content-queue"
created: "{time_str}"
modified: "{time_str}"
tags: [{tags_str}]
origin: "crafted"
source: "mcp"
status: "draft"
platform: "{platform}"
---

# {title}

{content}

---

*由营销角色生成于 {time_str} | 平台：{platform}*
"""
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(md_content, encoding="utf-8")
        return str(output)

    def _search_vault_materials(self, topic: str) -> dict:
        """从 vault 中搜索与主题相关的素材.

        扫描 product/、reflections/、writing/ 等目录。
        """
        search_dirs = [
            "crafted/product",
            "crafted/reflections",
            "crafted/writing",
            "crafted/voiceover",
            "crafted/video-opt",
            "crafted/video-teardown",
            "found/reading",
        ]

        materials = {"matched_files": [], "total_scanned": 0}
        topic_lower = topic.lower()
        # 构建搜索关键词（包含原始 topic 和拆分后的词）
        keywords = [topic_lower]
        for word in topic.split():
            if len(word) >= 2:
                keywords.append(word.lower())

        for rel_dir in search_dirs:
            full_dir = self.context_dir / rel_dir
            if not full_dir.exists():
                continue

            for md_file in full_dir.rglob("*.md"):
                materials["total_scanned"] += 1
                try:
                    content = md_file.read_text(encoding="utf-8")
                    content_lower = content.lower()

                    # 检查文件名和内容是否匹配
                    name_match = any(kw in md_file.name.lower() for kw in keywords)
                    content_match = any(kw in content_lower for kw in keywords)

                    if name_match or content_match:
                        title_match = re.search(r"^# (.+)$", content, re.MULTILINE)
                        title = title_match.group(1).strip() if title_match else md_file.stem

                        # 提取相关段落（包含关键词的段落）
                        relevant_paragraphs = []
                        for para in content.split("\n\n"):
                            if any(kw in para.lower() for kw in keywords):
                                clean = para.strip()
                                if clean and len(clean) > 20:
                                    relevant_paragraphs.append(clean[:300])

                        materials["matched_files"].append({
                            "name": md_file.name,
                            "path": str(md_file.relative_to(self.context_dir)),
                            "title": title,
                            "relevant_excerpts": relevant_paragraphs[:3],
                        })
                except Exception:
                    continue

        # 限制返回数量
        materials["matched_files"] = materials["matched_files"][:15]
        return materials

    def diagnose_hook(self, content: str) -> dict:
        """诊断内容开头钩子质量（IO 工具：提供诊断框架，AI 做判断）.

        基于 dbskill 的钩子诊断方法论，提供结构化的诊断框架。
        实际的质量判断由 AI 完成。

        Args:
            content: 待诊断的内容文本

        Returns:
            dict 包含钩子文本、诊断框架、参考标准
        """
        lines = content.strip().split("\n")
        # 提取前 3 行作为钩子区域
        hook_area = "\n".join(lines[:3]) if lines else content[:200]

        # 钩子诊断框架（来自 dbskill 方法论）
        diagnosis_framework = {
            "hook_text": hook_area,
            "full_content_preview": content[:500],
            "criteria": [
                {
                    "name": "停留力",
                    "description": "前 3 秒能否让陌生人停下滑动？",
                    "scoring": "1-10 分，7 分以上为合格",
                    "check_points": [
                        "是否直接点到痛点？",
                        "是否有具体的数字或场景？",
                        "是否产生好奇心缺口？",
                    ],
                },
                {
                    "name": "共鸣感",
                    "description": "读者是否觉得'说的就是我'？",
                    "scoring": "1-10 分",
                    "check_points": [
                        "是否使用目标用户的语言？",
                        "是否描述了具体的场景？",
                        "是否触发情绪（焦虑/好奇/认同）？",
                    ],
                },
                {
                    "name": "承诺感",
                    "description": "读者是否相信继续看下去会有收获？",
                    "scoring": "1-10 分",
                    "check_points": [
                        "是否暗示了解决方案？",
                        "是否有可信的证据（经验/数据/案例）？",
                        "是否设置了阅读期待？",
                    ],
                },
            ],
            "anti_patterns": [
                "过于抽象（缺少具体场景）",
                "自嗨型开头（只关心自己，不关心读者）",
                "信息过载（一开始就塞太多信息）",
                "标题党（承诺过度，内容兑现不了）",
            ],
            "good_patterns": [
                "痛点 + 数字：'花了3个月踩的坑，5分钟帮你避开'",
                "反常识：'为什么我不建议新手学xxx'",
                "场景代入：'你有没有过xxx的经历？'",
                "结果前置：'用这个方法后，xxx提升了200%'",
            ],
        }

        return diagnosis_framework

    def publish_reminder(
        self,
        content_path: str,
        platform: str,
        scheduled_time: str = "",
        notes: str = "",
    ) -> dict:
        """创建发布提醒，写入 todos.md.

        Args:
            content_path: 待发布内容的文件路径
            platform: 目标平台
            scheduled_time: 建议发布时间（如 "2026-03-30 18:00"）
            notes: 备注

        Returns:
            dict 操作结果
        """
        platform_names = {
            "xiaohongshu": "小红书",
            "douyin": "抖音",
            "bilibili": "B站",
            "jike": "即刻",
        }
        platform_cn = platform_names.get(platform, platform)

        # 构建待办标题
        now = datetime.now()
        title = f"📣 发布到{platform_cn}"
        if scheduled_time:
            title += f"（{scheduled_time}）"

        # 构建详情
        detail_parts = [f"内容：[[{content_path}]]"]
        if scheduled_time:
            detail_parts.append(f"建议时间：{scheduled_time}")
        if notes:
            detail_parts.append(f"备注：{notes}")
        detail = " | ".join(detail_parts)

        # 直接写入 todos.md
        todos_file = self.context_dir / "crafted" / "actions" / "todos.md"
        if not todos_file.exists():
            # 创建基础 todos.md
            todos_file.parent.mkdir(parents=True, exist_ok=True)
            basic_content = f"""---
type: "actions"
topic: "actions"
created: "{now.strftime('%Y-%m-%d %H:%M:%S')}"
modified: "{now.strftime('%Y-%m-%d %H:%M:%S')}"
tags: ["actions", "todos"]
origin: "crafted"
source: "mcp"
status: "active"
---

# 待办事项

## 🎬 创作

## 🧠 思维

## ⚡ 实践

## 🧘 身心

## ✅ 已完成
"""
            todos_file.write_text(basic_content, encoding="utf-8")

        content = todos_file.read_text(encoding="utf-8")

        # ── 去重检查：同一 content_path + platform 不重复创建 ──
        # 检查 todos.md 中是否已存在指向同一内容+平台的提醒
        if f"[[{content_path}]]" in content and platform_cn in content:
            # 精确检查：同一行内同时包含内容路径和平台名
            for line in content.split("\n"):
                if f"[[{content_path}]]" in line and platform_cn in line:
                    return {
                        "message": f"⚠️ 发布提醒已存在，跳过重复创建：{title}",
                        "file": str(todos_file),
                        "content_path": content_path,
                        "platform": platform_cn,
                        "scheduled_time": scheduled_time or "尽快",
                        "skipped": True,
                    }
                # 也检查同一任务标题行 + 下一行详情
            for i, line in enumerate(content.split("\n")):
                if f"发布到{platform_cn}" in line:
                    # 检查下一行是否包含内容路径
                    lines_list = content.split("\n")
                    if i + 1 < len(lines_list) and f"[[{content_path}]]" in lines_list[i + 1]:
                        return {
                            "message": f"⚠️ 发布提醒已存在，跳过重复创建：{title}",
                            "file": str(todos_file),
                            "content_path": content_path,
                            "platform": platform_cn,
                            "scheduled_time": scheduled_time or "尽快",
                            "skipped": True,
                        }

        # 构建任务行
        due_date = ""
        if scheduled_time:
            # 尝试提取日期
            date_match = re.search(r"(\d{4}-\d{2}-\d{2})", scheduled_time)
            if date_match:
                due_date = date_match.group(1)
        if not due_date:
            due_date = now.strftime("%Y-%m-%d")

        task_line = f"- [ ] {title} 📅 {due_date} ⏫ #action/creation"
        detail_line = f"  > {detail}"

        # 在 🎬 创作 section 下追加
        section_header = "## 🎬 创作"
        lines = content.split("\n")
        inserted = False

        for i, line in enumerate(lines):
            if line.strip() == section_header:
                # 找到 section 结尾
                insert_pos = i + 1
                for j in range(i + 1, len(lines)):
                    if lines[j].startswith("## "):
                        insert_pos = j
                        break
                    if lines[j].strip():
                        insert_pos = j + 1

                lines.insert(insert_pos, detail_line)
                lines.insert(insert_pos, task_line)
                inserted = True
                break

        if not inserted:
            lines.extend(["", task_line, detail_line])

        # 更新 modified 时间
        new_content = "\n".join(lines)
        new_content = re.sub(
            r'modified: "[^"]*"',
            f'modified: "{now.strftime("%Y-%m-%d %H:%M:%S")}"',
            new_content,
        )
        todos_file.write_text(new_content, encoding="utf-8")

        return {
            "message": f"✅ 发布提醒已创建：{title}",
            "file": str(todos_file),
            "content_path": content_path,
            "platform": platform_cn,
            "scheduled_time": scheduled_time or "尽快",
        }

    def generate_role_image(
        self,
        markdown_content: str,
        export_format: str = "xhs",
        cover_title: str | None = None,
        cover_subtitle: str | None = None,
        output_dir: str | None = None,
    ) -> dict:
        """调用 Mkd2picExporter 生成图片.

        封装 mkd2pic 无头浏览器导出功能，为营销角色提供一键图片生成。

        Args:
            markdown_content: Markdown 内容
            export_format: 导出格式 xhs | pyq | free
            cover_title: 封面标题
            cover_subtitle: 封面副标题
            output_dir: 输出目录（默认存到 content-queue/images/）

        Returns:
            dict 包含生成的图片文件路径
        """
        # 默认输出到 content-queue/images/
        if not output_dir:
            output_dir = str(
                self.context_dir / "crafted" / "content-queue" / "images"
            )

        Path(output_dir).mkdir(parents=True, exist_ok=True)

        try:
            # 尝试导入 Mkd2picExporter
            import sys
            mkd2pic_scripts = (
                Path(__file__).parent.parent.parent
                / "mkd2pic" / "scripts"
            )
            if str(mkd2pic_scripts) not in sys.path:
                sys.path.insert(0, str(mkd2pic_scripts))

            from exporter import Mkd2picExporter

            exporter = Mkd2picExporter()
            files = exporter.export(
                content=markdown_content,
                mode="multi",
                cover_title=cover_title,
                cover_subtitle=cover_subtitle,
                export_format=export_format,
                output_dir=output_dir,
            )

            return {
                "files": files,
                "count": len(files),
                "output_dir": output_dir,
                "format": export_format,
                "message": f"✅ 已生成 {len(files)} 张图片",
            }
        except ImportError as e:
            return {
                "error": f"mkd2pic 环境未就绪: {e}",
                "hint": "请先安装: pip install playwright && playwright install chromium",
            }
        except Exception as e:
            return {
                "error": f"图片生成失败: {type(e).__name__}: {e}",
            }

    # ═══════════════════════════════════════════════════════════
    # 产品角色工具
    # ═══════════════════════════════════════════════════════════

    def draft_product_spec(
        self,
        product_name: str,
        feature_description: str = "",
    ) -> dict:
        """收集产品规格文档所需的上下文素材（IO 工具）.

        从 vault 中收集产品相关文档、用户反馈、roadmap 信息。

        Args:
            product_name: 产品名称
            feature_description: 功能描述

        Returns:
            dict 包含产品上下文、模板、输出路径
        """
        # 扫描产品相关目录
        product_materials = self._search_vault_materials(product_name)

        # 扫描 roadmap
        roadmap_dir = self.context_dir / "crafted" / "roadmap"
        roadmap_files = []
        if roadmap_dir.exists():
            for f in roadmap_dir.rglob("*.md"):
                try:
                    content = f.read_text(encoding="utf-8")
                    if product_name.lower() in content.lower():
                        roadmap_files.append({
                            "name": f.name,
                            "path": str(f.relative_to(self.context_dir)),
                            "preview": content[:500],
                        })
                except Exception:
                    continue

        # 构建输出路径
        date_str = datetime.now().strftime("%Y%m%d")
        safe_name = re.sub(r'[^\w\u4e00-\u9fff-]', '_', product_name)[:30]
        output_path = (
            self.context_dir / "crafted" / "product"
            / f"{date_str}_{safe_name}_spec.md"
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # PRD 模板
        prd_template = """---
type: "product-spec"
topic: "product"
created: "{time}"
modified: "{time}"
tags: ["product", "spec", "{product_name}"]
origin: "crafted"
source: "mcp"
status: "draft"
---

# {product_name} — 产品规格文档

## 问题背景
（用户面临什么问题？现有方案的痛点是什么？）

## 目标用户
| 用户类型 | 核心需求 | 使用场景 |
|----------|----------|----------|
| | | |

## 核心功能
### P0（必须做）
### P1（应该做）
### P2（可以做）

## 用户故事
- 作为 [角色]，我想要 [功能]，以便 [价值]

## 验收标准
- [ ] 标准 1
- [ ] 标准 2

## 技术约束
## 竞品参考
## 时间线
"""

        return {
            "product_name": product_name,
            "feature_description": feature_description,
            "materials": product_materials,
            "roadmap_files": roadmap_files,
            "prd_template": prd_template,
            "output_path": str(output_path),
            "message": f"📋 已收集 {product_name} 相关素材，等待 AI 生成产品规格文档",
        }

    def save_product_spec(
        self,
        output_path: str,
        content: str,
    ) -> str:
        """保存产品规格文档.

        Args:
            output_path: 输出文件路径
            content: 完整的产品规格文档内容

        Returns:
            保存的文件路径
        """
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(content, encoding="utf-8")
        return str(output)

    def gather_user_feedback(
        self,
        product_name: str,
        days: int = 30,
    ) -> dict:
        """从 vault 中收集用户反馈.

        扫描 tracker/、reflections/、content-queue/ 等目录中
        与产品相关的用户反馈和评论。

        Args:
            product_name: 产品名称
            days: 回溯天数

        Returns:
            dict 包含反馈列表和统计
        """
        cutoff = datetime.now() - timedelta(days=days)
        feedback_dirs = [
            "crafted/tracker",
            "crafted/reflections",
            "crafted/market",
        ]

        feedbacks = []
        product_lower = product_name.lower()

        for rel_dir in feedback_dirs:
            full_dir = self.context_dir / rel_dir
            if not full_dir.exists():
                continue

            for md_file in full_dir.rglob("*.md"):
                try:
                    mtime = datetime.fromtimestamp(md_file.stat().st_mtime)
                    if mtime < cutoff:
                        continue
                    content = md_file.read_text(encoding="utf-8")
                    if product_lower not in content.lower():
                        continue

                    title_match = re.search(r"^# (.+)$", content, re.MULTILINE)
                    title = title_match.group(1).strip() if title_match else md_file.stem

                    feedbacks.append({
                        "file": md_file.name,
                        "path": str(md_file.relative_to(self.context_dir)),
                        "title": title,
                        "preview": content[:300],
                        "mtime": mtime.isoformat(),
                    })
                except Exception:
                    continue

        feedbacks.sort(key=lambda f: f["mtime"], reverse=True)

        return {
            "product_name": product_name,
            "feedbacks": feedbacks[:20],
            "total_found": len(feedbacks),
            "days_scanned": days,
            "message": f"📊 找到 {len(feedbacks)} 条与 {product_name} 相关的反馈",
        }

    def update_roadmap(
        self,
        product_name: str,
        milestone: str,
        status: str,
        notes: str = "",
    ) -> dict:
        """更新 roadmap 进度.

        在 crafted/roadmap/ 下找到或创建产品的 roadmap 文件，
        更新指定里程碑的状态。

        Args:
            product_name: 产品名称
            milestone: 里程碑名称
            status: 状态 planned | in_progress | done | blocked
            notes: 备注

        Returns:
            dict 操作结果
        """
        roadmap_dir = self.context_dir / "crafted" / "roadmap"
        roadmap_dir.mkdir(parents=True, exist_ok=True)

        # 查找现有 roadmap 文件
        safe_name = re.sub(r'[^\w\u4e00-\u9fff-]', '_', product_name)[:30]
        roadmap_file = roadmap_dir / f"{safe_name}_roadmap.md"

        now = datetime.now()
        time_str = now.strftime("%Y-%m-%d %H:%M:%S")

        status_emoji = {
            "planned": "📋",
            "in_progress": "🚧",
            "done": "✅",
            "blocked": "🚫",
        }
        emoji = status_emoji.get(status, "📋")

        if roadmap_file.exists():
            content = roadmap_file.read_text(encoding="utf-8")

            # 检查里程碑是否已存在
            milestone_pattern = re.compile(
                rf"^\|\s*.*?{re.escape(milestone)}.*?\|",
                re.MULTILINE
            )
            if milestone_pattern.search(content):
                # 更新状态
                content = re.sub(
                    rf"(\|\s*.*?{re.escape(milestone)}.*?\|)\s*.*?\|",
                    rf"\1 {emoji} {status} |",
                    content,
                )
            else:
                # 追加新行
                notes_str = notes or "-"
                new_row = f"| {milestone} | {emoji} {status} | {time_str[:10]} | {notes_str} |"
                # 在表格末尾追加
                content = content.rstrip() + "\n" + new_row + "\n"

            # 更新 modified
            content = re.sub(
                r'modified: "[^"]*"',
                f'modified: "{time_str}"',
                content,
            )
            roadmap_file.write_text(content, encoding="utf-8")
        else:
            # 创建新的 roadmap 文件
            notes_str = notes or "-"
            content = f"""---
type: "roadmap"
topic: "roadmap"
created: "{time_str}"
modified: "{time_str}"
tags: ["roadmap", "{product_name}"]
origin: "crafted"
source: "mcp"
status: "active"
---

# {product_name} — Roadmap

| 里程碑 | 状态 | 更新日期 | 备注 |
|--------|------|----------|------|
| {milestone} | {emoji} {status} | {time_str[:10]} | {notes_str} |
"""
            roadmap_file.write_text(content, encoding="utf-8")

        return {
            "message": f"✅ Roadmap 已更新：{milestone} → {emoji} {status}",
            "file": str(roadmap_file),
            "product_name": product_name,
            "milestone": milestone,
            "status": status,
        }

    # ═══════════════════════════════════════════════════════════
    # 商业角色工具
    # ═══════════════════════════════════════════════════════════

    def revenue_report(self, period: str = "monthly") -> dict:
        """收集收入报告所需的数据（IO 工具）.

        从 vault 中扫描商业和追踪数据，为 AI 生成报告提供素材。

        Args:
            period: 报告周期 weekly | monthly | quarterly

        Returns:
            dict 包含收入数据、产品列表、趋势数据
        """
        days_map = {"weekly": 7, "monthly": 30, "quarterly": 90}
        days = days_map.get(period, 30)
        cutoff = datetime.now() - timedelta(days=days)

        # 扫描商业数据目录
        business_dir = self.context_dir / "crafted" / "business"
        tracker_dir = self.context_dir / "crafted" / "tracker"

        data_files = []
        for scan_dir in [business_dir, tracker_dir]:
            if not scan_dir.exists():
                continue
            for md_file in scan_dir.rglob("*.md"):
                try:
                    mtime = datetime.fromtimestamp(md_file.stat().st_mtime)
                    if mtime < cutoff:
                        continue
                    content = md_file.read_text(encoding="utf-8")
                    title_match = re.search(r"^# (.+)$", content, re.MULTILINE)
                    title = title_match.group(1).strip() if title_match else md_file.stem
                    data_files.append({
                        "file": md_file.name,
                        "path": str(md_file.relative_to(self.context_dir)),
                        "title": title,
                        "preview": content[:500],
                        "mtime": mtime.isoformat(),
                    })
                except Exception:
                    continue

        data_files.sort(key=lambda f: f["mtime"], reverse=True)

        # 构建输出路径
        date_str = datetime.now().strftime("%Y%m%d")
        output_path = (
            self.context_dir / "crafted" / "business"
            / f"{date_str}_revenue_{period}.md"
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # 报告模板
        report_template = f"""---
type: "report"
topic: "business"
created: "{{time}}"
modified: "{{time}}"
tags: ["business", "revenue", "{period}"]
origin: "crafted"
source: "mcp"
status: "draft"
---

# 收入报告 — {period.capitalize()}

## 关键指标
| 指标 | 本期 | 上期 | 变化 |
|------|------|------|------|
| GMV | | | |
| 净收入 | | | |
| 付费用户数 | | | |
| ARPU | | | |

## 收入来源分解
## 趋势分析
## 行动建议
"""

        return {
            "period": period,
            "days": days,
            "data_files": data_files[:20],
            "report_template": report_template,
            "output_path": str(output_path),
            "message": f"📊 已收集 {period} 周期的商业数据，共 {len(data_files)} 个相关文件",
        }

    def save_business_doc(
        self,
        output_path: str,
        content: str,
    ) -> str:
        """保存商业文档.

        Args:
            output_path: 输出路径
            content: 文档内容

        Returns:
            文件路径
        """
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(content, encoding="utf-8")
        return str(output)

    def pricing_analysis(self, product_name: str) -> dict:
        """收集定价分析所需的数据（IO 工具）.

        Args:
            product_name: 产品名称

        Returns:
            dict 包含竞品信息、用户反馈、当前定价数据
        """
        # 搜索竞品和定价相关素材
        materials = self._search_vault_materials(product_name)

        # 额外搜索 business/ 目录
        business_dir = self.context_dir / "crafted" / "business"
        pricing_files = []
        if business_dir.exists():
            for f in business_dir.rglob("*.md"):
                try:
                    content = f.read_text(encoding="utf-8")
                    if (product_name.lower() in content.lower()
                            or "定价" in content
                            or "pricing" in content.lower()):
                        pricing_files.append({
                            "name": f.name,
                            "path": str(f.relative_to(self.context_dir)),
                            "preview": content[:300],
                        })
                except Exception:
                    continue

        # 输出路径
        date_str = datetime.now().strftime("%Y%m%d")
        safe_name = re.sub(r'[^\w\u4e00-\u9fff-]', '_', product_name)[:30]
        output_path = (
            self.context_dir / "crafted" / "business"
            / f"{date_str}_{safe_name}_pricing.md"
        )

        # 定价分析模板
        pricing_template = f"""---
type: "analysis"
topic: "business"
created: "{{time}}"
modified: "{{time}}"
tags: ["business", "pricing", "{product_name}"]
origin: "crafted"
source: "mcp"
status: "draft"
---

# {product_name} — 定价分析

## 成本结构
| 成本项 | 金额/月 | 类型 |
|--------|---------|------|
| | | 固定/变动 |

## 竞品定价
| 竞品 | 价格 | 套餐 | 差异点 |
|------|------|------|--------|
| | | | |

## 价值感知分析
## 建议定价方案
### 方案 A：
### 方案 B：
## A/B 测试计划
"""

        return {
            "product_name": product_name,
            "materials": materials,
            "pricing_files": pricing_files,
            "pricing_template": pricing_template,
            "output_path": str(output_path),
            "message": f"📊 已收集 {product_name} 定价相关数据",
        }

    def conversion_funnel(self, product_name: str) -> dict:
        """收集转化漏斗分析的数据（IO 工具）.

        Args:
            product_name: 产品名称

        Returns:
            dict 包含漏斗数据和分析框架
        """
        materials = self._search_vault_materials(product_name)

        # 输出路径
        date_str = datetime.now().strftime("%Y%m%d")
        safe_name = re.sub(r'[^\w\u4e00-\u9fff-]', '_', product_name)[:30]
        output_path = (
            self.context_dir / "crafted" / "business"
            / f"{date_str}_{safe_name}_funnel.md"
        )

        # 漏斗模板
        funnel_template = f"""---
type: "analysis"
topic: "business"
created: "{{time}}"
modified: "{{time}}"
tags: ["business", "funnel", "{product_name}"]
origin: "crafted"
source: "mcp"
status: "draft"
---

# {product_name} — 转化漏斗分析

## 漏斗概览
| 阶段 | 人数 | 转化率 | 基准 |
|------|------|--------|------|
| 曝光 | | | |
| 点击 | | | |
| 注册/试用 | | | |
| 激活 | | | |
| 付费 | | | |
| 续费 | | | |

## 最大漏损点分析
## 优化建议
## 下一步行动
"""

        return {
            "product_name": product_name,
            "materials": materials,
            "funnel_template": funnel_template,
            "output_path": str(output_path),
            "message": f"📊 已准备 {product_name} 转化漏斗分析框架",
        }

    # ═══════════════════════════════════════════════════════════
    # 技术角色工具
    # ═══════════════════════════════════════════════════════════

    def tech_spec(
        self,
        feature_name: str,
        context: str = "",
    ) -> dict:
        """收集技术方案文档所需的上下文（IO 工具）.

        Args:
            feature_name: 功能名称
            context: 额外的上下文信息

        Returns:
            dict 包含技术上下文、模板、输出路径
        """
        # 搜索相关技术文档
        materials = self._search_vault_materials(feature_name)

        # 扫描 dev/ 目录
        dev_dir = self.context_dir / "crafted" / "dev"
        dev_files = []
        if dev_dir.exists():
            for f in dev_dir.rglob("*.md"):
                try:
                    content = f.read_text(encoding="utf-8")
                    if feature_name.lower() in content.lower():
                        dev_files.append({
                            "name": f.name,
                            "path": str(f.relative_to(self.context_dir)),
                            "preview": content[:300],
                        })
                except Exception:
                    continue

        # 输出路径
        date_str = datetime.now().strftime("%Y%m%d")
        safe_name = re.sub(r'[^\w\u4e00-\u9fff-]', '_', feature_name)[:30]
        output_path = (
            self.context_dir / "crafted" / "dev"
            / f"{date_str}_{safe_name}_tech_spec.md"
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # 技术方案模板
        tech_template = f"""---
type: "tech-spec"
topic: "dev"
created: "{{time}}"
modified: "{{time}}"
tags: ["dev", "tech-spec", "{feature_name}"]
origin: "crafted"
source: "mcp"
status: "draft"
---

# {feature_name} — 技术方案

## 背景
## 目标
## 方案选型

### 方案 A：
- 优势：
- 劣势：
- 工作量：

### 方案 B：
- 优势：
- 劣势：
- 工作量：

### 推荐方案
## 详细设计
## 风险评估
| 风险 | 影响 | 概率 | 缓解措施 |
|------|------|------|----------|
| | | | |

## 实施计划
| 阶段 | 内容 | 预估时间 |
|------|------|----------|
| | | |
"""

        return {
            "feature_name": feature_name,
            "context": context,
            "materials": materials,
            "dev_files": dev_files,
            "tech_template": tech_template,
            "output_path": str(output_path),
            "message": f"📋 已收集 {feature_name} 技术上下文",
        }

    def save_tech_spec(
        self,
        output_path: str,
        content: str,
    ) -> str:
        """保存技术方案文档."""
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(content, encoding="utf-8")
        return str(output)

    # ═══════════════════════════════════════════════════════════
    # 运营角色工具
    # ═══════════════════════════════════════════════════════════

    def user_insights(
        self,
        product_name: str = "",
        days: int = 14,
    ) -> dict:
        """汇总用户运营数据（IO 工具）.

        从 tracker/、market/、content-queue/ 扫描用户相关数据。

        Args:
            product_name: 产品名称（空则扫描所有）
            days: 回溯天数

        Returns:
            dict 包含用户相关数据摘要
        """
        cutoff = datetime.now() - timedelta(days=days)
        scan_dirs = [
            "crafted/tracker",
            "crafted/market",
            "crafted/content-queue",
        ]

        data_files = []
        for rel_dir in scan_dirs:
            full_dir = self.context_dir / rel_dir
            if not full_dir.exists():
                continue
            for md_file in full_dir.rglob("*.md"):
                try:
                    mtime = datetime.fromtimestamp(md_file.stat().st_mtime)
                    if mtime < cutoff:
                        continue
                    content = md_file.read_text(encoding="utf-8")
                    if product_name and product_name.lower() not in content.lower():
                        continue

                    title_match = re.search(r"^# (.+)$", content, re.MULTILINE)
                    title = title_match.group(1).strip() if title_match else md_file.stem

                    data_files.append({
                        "file": md_file.name,
                        "path": str(md_file.relative_to(self.context_dir)),
                        "title": title,
                        "preview": content[:300],
                        "mtime": mtime.isoformat(),
                        "source_dir": rel_dir,
                    })
                except Exception:
                    continue

        data_files.sort(key=lambda f: f["mtime"], reverse=True)

        return {
            "product_name": product_name or "(全部)",
            "days": days,
            "data_files": data_files[:20],
            "total_found": len(data_files),
            "message": f"📊 已收集 {days} 天内的用户运营数据，共 {len(data_files)} 个相关文件",
        }

    def community_digest(self, days: int = 7) -> dict:
        """生成社群动态摘要所需的数据（IO 工具）.

        扫描 content-queue/ 和 tracker/ 中的社群相关内容。

        Args:
            days: 回溯天数

        Returns:
            dict 包含社群相关数据
        """
        cutoff = datetime.now() - timedelta(days=days)

        # 扫描发布内容（content-queue）
        published = []
        queue_dir = self.context_dir / "crafted" / "content-queue"
        if queue_dir.exists():
            for md_file in queue_dir.rglob("*.md"):
                try:
                    mtime = datetime.fromtimestamp(md_file.stat().st_mtime)
                    if mtime < cutoff:
                        continue
                    content = md_file.read_text(encoding="utf-8")
                    title_match = re.search(r"^# (.+)$", content, re.MULTILINE)
                    title = title_match.group(1).strip() if title_match else md_file.stem

                    # 检测平台
                    platform = "unknown"
                    fm = re.match(r"^---\s*\n(.*?)\n---", content, re.DOTALL)
                    if fm:
                        pm = re.search(r'platform:\s*"?(\w+)"?', fm.group(1))
                        if pm:
                            platform = pm.group(1)

                    published.append({
                        "file": md_file.name,
                        "title": title,
                        "platform": platform,
                        "mtime": mtime.isoformat(),
                    })
                except Exception:
                    continue

        published.sort(key=lambda p: p["mtime"], reverse=True)

        # 扫描 tracker 数据
        tracker_files = []
        tracker_dir = self.context_dir / "crafted" / "tracker"
        if tracker_dir.exists():
            for md_file in tracker_dir.rglob("*.md"):
                try:
                    mtime = datetime.fromtimestamp(md_file.stat().st_mtime)
                    if mtime < cutoff:
                        continue
                    content = md_file.read_text(encoding="utf-8")
                    title_match = re.search(r"^# (.+)$", content, re.MULTILINE)
                    title = title_match.group(1).strip() if title_match else md_file.stem
                    tracker_files.append({
                        "file": md_file.name,
                        "title": title,
                        "preview": content[:300],
                        "mtime": mtime.isoformat(),
                    })
                except Exception:
                    continue

        return {
            "days": days,
            "published_content": published[:15],
            "tracker_data": tracker_files[:10],
            "published_count": len(published),
            "message": f"📊 {days} 天内发布 {len(published)} 条内容",
        }

    # ═══════════════════════════════════════════════════════════
    # 视频生成工具（my-artifacts 接入）
    # ═══════════════════════════════════════════════════════════

    def _get_artifacts_root(self) -> Optional[Path]:
        """获取 my-artifacts 工程根目录，未配置返回 None."""
        if self._tools_config and getattr(self._tools_config, "artifacts_root", ""):
            return Path(self._tools_config.artifacts_root)
        return None

    def generate_video_script(self, content: str, topic: str = "", style: str = "teach") -> dict:
        """准备视频脚本生成素材 — IO 工具.

        读取 my-artifacts 配置和 prompt 模板，连同用户内容一起返回给 AI。
        AI 负责生成口播稿，然后调用 save_video_script 保存。

        Args:
            content: Markdown 原文或主题观点
            topic: 作品目录名（如 "07-new-topic"），空则自动生成
            style: 风格 teach | story

        Returns:
            素材字典：prompt 模板、配置、建议目录路径
        """
        artifacts_root = self._get_artifacts_root()
        if not artifacts_root:
            return {"error": "my-artifacts 未配置，请在 config.local.yaml 中设置 tools.artifacts_root"}

        if not artifacts_root.exists():
            return {"error": f"my-artifacts 目录不存在: {artifacts_root}"}

        # 读取配置
        config_file = artifacts_root / ".claude" / "artifacts.config.json"
        artifacts_config = {}
        if config_file.exists():
            with config_file.open(encoding="utf-8") as f:
                artifacts_config = json.load(f)

        # 读取口播稿 prompt 模板
        prompt_template = ""
        prompt_path = artifacts_config.get("prompts", {}).get("script", "")
        if prompt_path and Path(prompt_path).exists():
            prompt_template = Path(prompt_path).read_text(encoding="utf-8")

        # 确定作品目录
        works_dir = artifacts_root / artifacts_config.get("works_dir", "works")
        if not topic:
            # 自动编号
            existing = sorted(works_dir.iterdir()) if works_dir.exists() else []
            next_num = len([d for d in existing if d.is_dir() and d.name[:2].isdigit()]) + 1
            topic = f"{next_num:02d}-new-topic"

        work_dir = works_dir / topic
        work_dir.mkdir(parents=True, exist_ok=True)

        return {
            "artifacts_root": str(artifacts_root),
            "work_dir": str(work_dir),
            "topic": topic,
            "content": content,
            "style": style,
            "prompt_template": prompt_template,
            "tts_config": artifacts_config.get("tts", {}),
            "video_config": artifacts_config.get("video", {}),
            "message": f"📝 已准备视频脚本素材，作品目录: {work_dir}",
        }

    def save_video_script(self, work_dir: str, script_content: str, script_full_content: str = "") -> dict:
        """保存 AI 生成的视频脚本 — IO 工具.

        Args:
            work_dir: 作品目录路径（由 generate_video_script 返回）
            script_content: 简版脚本内容（script.md）
            script_full_content: 完整脚本内容（script-full.md），可选

        Returns:
            保存结果
        """
        work_path = Path(work_dir)
        if not work_path.exists():
            work_path.mkdir(parents=True, exist_ok=True)

        # 保存简版脚本
        script_file = work_path / "script.md"
        script_file.write_text(script_content, encoding="utf-8")

        saved_files = [str(script_file)]

        # 保存完整脚本（如果有）
        if script_full_content:
            full_file = work_path / "script-full.md"
            full_file.write_text(script_full_content, encoding="utf-8")
            saved_files.append(str(full_file))

        return {
            "saved_files": saved_files,
            "work_dir": str(work_path),
            "message": f"✅ 视频脚本已保存到 {work_path}",
        }

    def render_video(self, work_dir: str, platform: str = "both", tts_voice: str = "") -> dict:
        """渲染最终视频 — 调用 Puppeteer + TTS + ffmpeg.

        前提：work_dir 中已有 vertical.html（幻灯片）和 script-full.md（口播稿）。

        Args:
            work_dir: 作品目录路径
            platform: 目标平台 douyin | xiaohongshu | both
            tts_voice: TTS 语音（空则用配置默认值）

        Returns:
            渲染结果：输出文件列表或错误信息
        """
        artifacts_root = self._get_artifacts_root()
        if not artifacts_root:
            return {"error": "my-artifacts 未配置，请在 config.local.yaml 中设置 tools.artifacts_root"}

        work_path = Path(work_dir)

        # 检查必要文件
        vertical_html = work_path / "vertical.html"
        script_full = work_path / "script-full.md"
        if not vertical_html.exists():
            return {"error": f"缺少幻灯片文件: {vertical_html}（请先生成 slides）"}
        if not script_full.exists():
            return {"error": f"缺少完整脚本: {script_full}（请先生成 script-full.md）"}

        # 调用 render-video-v.js
        render_script = artifacts_root / "tools" / "render-video-v.js"
        if not render_script.exists():
            return {"error": f"渲染脚本不存在: {render_script}"}

        # 获取 ffmpeg 路径
        ffmpeg_path = "ffmpeg"
        if self._tools_config and getattr(self._tools_config, "ffmpeg_path", ""):
            ffmpeg_path = self._tools_config.ffmpeg_path

        cmd = ["node", str(render_script), str(work_path)]
        if platform and platform != "both":
            cmd.extend(["--platform", platform])
        if tts_voice:
            cmd.extend(["--tts-voice", tts_voice])

        try:
            result = subprocess.run(
                cmd,
                cwd=str(artifacts_root),
                capture_output=True,
                text=True,
                timeout=600,  # 10 分钟超时
                env={
                    **__import__("os").environ,
                    "FFMPEG_PATH": ffmpeg_path,
                },
            )

            if result.returncode != 0:
                return {
                    "error": f"渲染失败（exit {result.returncode}）",
                    "stderr": result.stderr[-2000:] if result.stderr else "",
                    "stdout": result.stdout[-1000:] if result.stdout else "",
                }

            # 收集输出文件
            video_dir = work_path / "video"
            output_files = []
            if video_dir.exists():
                for f in video_dir.iterdir():
                    if f.suffix in (".mp4", ".srt"):
                        output_files.append(str(f))

            audio_dir = work_path / "audio"
            if audio_dir.exists():
                for f in audio_dir.iterdir():
                    if f.suffix == ".mp3":
                        output_files.append(str(f))

            return {
                "output_files": output_files,
                "work_dir": str(work_path),
                "stdout": result.stdout[-1000:] if result.stdout else "",
                "message": f"🎬 视频渲染完成！共 {len(output_files)} 个输出文件",
            }
        except subprocess.TimeoutExpired:
            return {"error": "渲染超时（超过 10 分钟）"}
        except FileNotFoundError:
            return {"error": "node 命令未找到，请确保 Node.js 已安装"}
        except Exception as e:
            return {"error": f"渲染异常: {type(e).__name__}: {e}"}

    # ═══════════════════════════════════════════════════════════
    # 视频转写工具（NoteClear 接入）
    # ═══════════════════════════════════════════════════════════

    def _get_noteclear_url(self) -> str:
        """获取 NoteClear API 地址，未配置返回空字符串."""
        if self._tools_config and getattr(self._tools_config, "noteclear_url", ""):
            return self._tools_config.noteclear_url.rstrip("/")
        return ""

    def transcribe_video(self, source: str, output_topic: str = "reading") -> dict:
        """视频 → 结构化 Markdown 笔记（调用 NoteClear API）.

        Args:
            source: 视频来源 — B站/YouTube URL 或本地视频文件路径
            output_topic: 输出 topic（默认 reading）

        Returns:
            转写结果：结构化 Markdown + 保存路径建议
        """
        import urllib.request
        import urllib.error
        import time as _time

        noteclear_url = self._get_noteclear_url()
        if not noteclear_url:
            return {"error": "NoteClear 未配置，请在 config.local.yaml 中设置 tools.noteclear_url"}

        # 1. 检查服务是否可用
        try:
            health_req = urllib.request.Request(f"{noteclear_url}/health")
            with urllib.request.urlopen(health_req, timeout=5) as resp:
                if resp.status != 200:
                    return {"error": f"NoteClear 服务不可用（status={resp.status}）"}
        except Exception as e:
            return {"error": f"NoteClear 服务连接失败: {e}\n请确保服务已启动: cd NoteClear && python run一键启动.sh"}

        # 2. 提交转写任务
        task_data = json.dumps({"video_url": source}).encode("utf-8")
        try:
            create_req = urllib.request.Request(
                f"{noteclear_url}/tasks/",
                data=task_data,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(create_req, timeout=30) as resp:
                task = json.loads(resp.read().decode("utf-8"))
                task_id = task["id"]
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            return {"error": f"提交任务失败（{e.code}）: {body[:500]}"}
        except Exception as e:
            return {"error": f"提交任务失败: {e}"}

        # 3. 轮询等待结果（最多 10 分钟）
        max_wait = 600
        poll_interval = 5
        elapsed = 0

        while elapsed < max_wait:
            _time.sleep(poll_interval)
            elapsed += poll_interval

            try:
                status_req = urllib.request.Request(f"{noteclear_url}/tasks/{task_id}")
                with urllib.request.urlopen(status_req, timeout=10) as resp:
                    task = json.loads(resp.read().decode("utf-8"))
            except Exception:
                continue

            status = task.get("status", "")

            if status == "COMPLETED":
                title = task.get("title", "未知标题")
                summary = task.get("summary", "")
                transcript = task.get("transcript", "")

                # 建议保存路径
                safe_title = re.sub(r'[^\w\u4e00-\u9fff-]', '_', title).strip('_')[:40]
                suggested_path = str(
                    self.context_dir / "found" / output_topic
                    / f"{datetime.now().strftime('%Y%m%d')}_{safe_title}.md"
                )

                return {
                    "task_id": task_id,
                    "title": title,
                    "author": task.get("author_name", ""),
                    "summary": summary,
                    "transcript": transcript[:5000] if transcript else "",
                    "transcript_full_length": len(transcript) if transcript else 0,
                    "audio_duration": task.get("audio_duration"),
                    "suggested_path": suggested_path,
                    "output_topic": output_topic,
                    "message": f"✅ 转写完成: {title}",
                }

            if status == "FAILED":
                return {
                    "task_id": task_id,
                    "error": f"转写失败: {task.get('error_message', '未知错误')}",
                }

        return {
            "task_id": task_id,
            "error": f"转写超时（等待 {max_wait} 秒），任务仍在进行中。可稍后查询 task_id: {task_id}",
        }

    # ═══════════════════════════════════════════════════════════
    # 飞书推送工具（lark-cli 接入）
    # ═══════════════════════════════════════════════════════════

    def _get_lark_cli_path(self) -> str:
        """获取 lark-cli 路径，未配置返回空字符串."""
        if self._tools_config and getattr(self._tools_config, "lark_cli_path", ""):
            return self._tools_config.lark_cli_path
        return ""

    def _get_lark_user_id(self) -> str:
        """获取飞书用户 open_id，未配置返回空字符串."""
        if self._tools_config and getattr(self._tools_config, "lark_user_id", ""):
            return self._tools_config.lark_user_id
        return ""

    def send_lark_message(self, content: str, msg_type: str = "markdown") -> dict:
        """通过 lark-cli 发送飞书消息给自己.

        Args:
            content: 消息内容（支持 text / markdown，默认 markdown）
            msg_type: 消息类型 text | markdown

        Returns:
            发送结果
        """
        lark_cli = self._get_lark_cli_path()
        if not lark_cli:
            return {"error": "lark-cli 未配置，请在 config.local.yaml 中设置 tools.lark_cli_path"}

        user_id = self._get_lark_user_id()
        if not user_id:
            return {"error": "飞书 user_id 未配置，请在 config.local.yaml 中设置 tools.lark_user_id"}

        try:
            if msg_type == "markdown":
                # lark-cli 发送 Markdown 富文本消息（bot 身份）
                cmd = [
                    lark_cli, "im", "+messages-send",
                    "--as", "bot",
                    "--user-id", user_id,
                    "--markdown", content,
                ]
            else:
                # 纯文本消息（bot 身份）
                cmd = [
                    lark_cli, "im", "+messages-send",
                    "--as", "bot",
                    "--user-id", user_id,
                    "--text", content,
                ]

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30,
            )

            if result.returncode != 0:
                return {
                    "error": f"发送失败（exit {result.returncode}）: {result.stderr[:500]}",
                }

            return {
                "message": f"✅ 飞书消息已发送",
                "content_preview": content[:100],
                "msg_type": msg_type,
            }
        except subprocess.TimeoutExpired:
            return {"error": "发送超时（30秒）"}
        except FileNotFoundError:
            return {"error": f"lark-cli 命令未找到: {lark_cli}"}
        except Exception as e:
            return {"error": f"发送异常: {type(e).__name__}: {e}"}

    def push_daily_briefing(self) -> dict:
        """生成并推送每日简报到飞书.

        读取待办焦点任务、习惯清单、最近 worklog，组装 Markdown 卡片推送。

        Returns:
            推送结果
        """
        now = datetime.now()
        lines = [f"📋 **每日简报** — {now.strftime('%Y-%m-%d %A')}", ""]

        # 1. 读取 todos.md 中未完成的焦点任务
        todos_file = self.context_dir / "crafted" / "actions" / "todos.md"
        if todos_file.exists():
            content = todos_file.read_text(encoding="utf-8")
            pending_tasks = []
            overdue_tasks = []
            today_str = now.strftime("%Y-%m-%d")

            for line in content.split("\n"):
                task_match = re.match(r"- \[ \] (.+)", line)
                if task_match:
                    task_text = task_match.group(1)
                    # 检查是否过期
                    date_match = re.search(r"📅\s*(\d{4}-\d{2}-\d{2})", task_text)
                    if date_match and date_match.group(1) < today_str:
                        overdue_tasks.append(task_text)
                    elif "⏫" in task_text:
                        pending_tasks.append(task_text)
                    else:
                        pending_tasks.append(task_text)

            if overdue_tasks:
                lines.append(f"🚨 **过期任务** ({len(overdue_tasks)} 个)")
                for t in overdue_tasks[:5]:
                    # 清理 emoji 标记，保留核心内容
                    clean = re.sub(r"📅\s*\d{4}-\d{2}-\d{2}", "", t)
                    clean = re.sub(r"[⏫🔼🔽]", "", clean)
                    clean = re.sub(r"#\w+/\w+", "", clean).strip()
                    lines.append(f"  ⚠️ {clean}")
                lines.append("")

            if pending_tasks:
                lines.append(f"📌 **今日待办** ({len(pending_tasks)} 个)")
                for t in pending_tasks[:5]:
                    clean = re.sub(r"📅\s*\d{4}-\d{2}-\d{2}", "", t)
                    clean = re.sub(r"[⏫🔼🔽]", "", clean)
                    clean = re.sub(r"#\w+/\w+", "", clean).strip()
                    lines.append(f"  · {clean}")
                if len(pending_tasks) > 5:
                    lines.append(f"  ... 还有 {len(pending_tasks) - 5} 个任务")
                lines.append("")
        else:
            lines.append("📌 暂无待办任务")
            lines.append("")

        # 2. 读取 habits.md 中今日习惯清单
        habits_file = self.context_dir / "crafted" / "actions" / "habits.md"
        if habits_file.exists():
            habits_content = habits_file.read_text(encoding="utf-8")
            habits = []
            for line in habits_content.split("\n"):
                # 匹配表格行：| emoji 名称 | 频率 | ...
                if line.startswith("|") and "每天" in line and "---" not in line and "习惯" not in line:
                    cols = [c.strip() for c in line.split("|") if c.strip()]
                    if cols:
                        habits.append(cols[0])

            if habits:
                lines.append("🔄 **今日习惯**")
                for h in habits:
                    lines.append(f"  ☐ {h}")
                lines.append("")

        # 3. 读取最近 worklog 的"明天最重要的事"
        daily_dir = self.context_dir / "daily"
        if daily_dir.exists():
            yesterday = (now - timedelta(days=1)).strftime("%Y-%m-%d")
            yesterday_file = daily_dir / f"{yesterday}.md"
            if yesterday_file.exists():
                yesterday_content = yesterday_file.read_text(encoding="utf-8")
                # 尝试找到"明天最重要的事"或类似标记
                important_match = re.search(
                    r"(?:明天最重要|最重要的事|tomorrow).{0,5}[\n:：]+\s*(.+?)(?:\n\n|\n##|\Z)",
                    yesterday_content,
                    re.DOTALL,
                )
                if important_match:
                    important = important_match.group(1).strip()
                    if important:
                        lines.append("⭐ **昨日预定焦点**")
                        lines.append(f"  {important[:200]}")
                        lines.append("")

        lines.append("---")
        lines.append("💪 开启高效的一天！")

        briefing = "\n".join(lines)
        return self.send_lark_message(briefing)

    def push_evening_reminder(self) -> dict:
        """推送晚间日记提醒.

        检查今日日记是否已创建，推送提醒消息。

        Returns:
            推送结果
        """
        now = datetime.now()
        today_str = now.strftime("%Y-%m-%d")

        # 检查今日 daily/ 是否已创建
        daily_dir = self.context_dir / "daily"
        today_file = daily_dir / f"{today_str}.md" if daily_dir.exists() else None
        has_daily = today_file and today_file.exists()

        if has_daily:
            content = today_file.read_text(encoding="utf-8")
            # 检查反思部分是否已写
            has_reflection = bool(re.search(r"##\s*.*反思", content)) and len(content) > 500
            if has_reflection:
                msg = f"📝 {today_str} 日记已完成，今日反思已写。\n\n✨ 好样的，继续保持！"
            else:
                msg = (
                    f"🌙 晚安提醒 — {today_str}\n\n"
                    f"日记已创建但反思还没写哦。\n\n"
                    f"花 5 分钟回顾一下今天：\n"
                    f"  1️⃣ 今天最有价值的一件事是什么？\n"
                    f"  2️⃣ 有什么做得不够好、明天可以改进的？\n"
                    f"  3️⃣ 明天最重要的一件事是什么？\n\n"
                    f"💡 打开 Obsidian 写日记吧"
                )
        else:
            msg = (
                f"🌙 晚安提醒 — {today_str}\n\n"
                f"⚠️ 今天还没写日记！\n\n"
                f"打开 Obsidian，创建今日笔记，花 5 分钟记录：\n"
                f"  1️⃣ 今天最有价值的一件事是什么？\n"
                f"  2️⃣ 有什么做得不够好、明天可以改进的？\n"
                f"  3️⃣ 明天最重要的一件事是什么？\n\n"
                f"💡 坚持日记是自我觉察的基石"
            )

        return self.send_lark_message(msg)

    def create_lark_task(self, title: str, due_date: str = "", notes: str = "") -> dict:
        """创建飞书任务（带提醒）.

        Args:
            title: 任务标题
            due_date: 截止日期（YYYY-MM-DD 格式，空则不设截止）
            notes: 任务备注

        Returns:
            创建结果
        """
        lark_cli = self._get_lark_cli_path()
        if not lark_cli:
            return {"error": "lark-cli 未配置，请在 config.local.yaml 中设置 tools.lark_cli_path"}

        try:
            cmd = [lark_cli, "task", "+create", "--summary", title]

            if due_date:
                # lark-cli task 的截止日期格式
                cmd.extend(["--due", due_date])

            if notes:
                cmd.extend(["--description", notes])

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30,
            )

            if result.returncode != 0:
                return {
                    "error": f"创建任务失败（exit {result.returncode}）: {result.stderr[:500]}",
                }

            return {
                "message": f"✅ 飞书任务已创建: {title}",
                "title": title,
                "due_date": due_date or "无截止日期",
                "stdout": result.stdout[:500] if result.stdout else "",
            }
        except subprocess.TimeoutExpired:
            return {"error": "创建超时（30秒）"}
        except FileNotFoundError:
            return {"error": f"lark-cli 命令未找到: {lark_cli}"}
        except Exception as e:
            return {"error": f"创建异常: {type(e).__name__}: {e}"}

    # ═══════════════════════════════════════════════════════════
    # 互联网趋势研究（last30days-skill 接入）
    # ═══════════════════════════════════════════════════════════

    def _get_last30days_root(self) -> str:
        """获取 last30days-skill 根目录，未配置返回空字符串."""
        if self._tools_config and getattr(self._tools_config, "last30days_root", ""):
            return self._tools_config.last30days_root
        return ""

    def research_trend(self, topic: str, days: int = 30) -> dict:
        """调用 last30days-skill 研究互联网趋势.

        多源并行搜索（Reddit、X、YouTube、HackerNews 等），返回结构化聚合结果。

        Args:
            topic: 研究主题（如 "AI agent framework"）
            days: 回溯天数（默认 30）

        Returns:
            结构化研究结果
        """
        last30days_root = self._get_last30days_root()
        if not last30days_root:
            return {"error": "last30days-skill 未配置，请在 config.local.yaml 中设置 tools.last30days_root"}

        script = Path(last30days_root) / "scripts" / "last30days.py"
        if not script.exists():
            return {"error": f"last30days 脚本不存在: {script}"}

        try:
            cmd = [
                "python3", str(script),
                topic,
                "--agent",
                "--emit=json",
                f"--days={days}",
            ]

            result = subprocess.run(
                cmd,
                cwd=last30days_root,
                capture_output=True,
                text=True,
                timeout=300,  # 5 分钟超时（多源搜索耗时）
            )

            if result.returncode != 0:
                return {
                    "error": f"研究失败（exit {result.returncode}）: {result.stderr[:1000]}",
                    "stdout": result.stdout[:500] if result.stdout else "",
                }

            # 尝试解析 JSON 输出
            output = result.stdout.strip()
            try:
                data = json.loads(output)
                return {
                    "message": f"✅ 趋势研究完成: {topic}",
                    "topic": topic,
                    "days": days,
                    "result": data,
                }
            except json.JSONDecodeError:
                # 非 JSON 输出，直接返回文本
                return {
                    "message": f"✅ 趋势研究完成: {topic}",
                    "topic": topic,
                    "days": days,
                    "result_text": output[:10000],
                }

        except subprocess.TimeoutExpired:
            return {"error": f"研究超时（5分钟），主题: {topic}"}
        except FileNotFoundError:
            return {"error": "python3 命令未找到"}
        except Exception as e:
            return {"error": f"研究异常: {type(e).__name__}: {e}"}
