"""统一内容管理器 - 一切皆 Item，Topic 是唯一分类轴.

设计原则：
- 所有内容资产都是 Item，统一存储、统一检索、统一统计
- Topic 是唯一的分类轴，所有 Item 必须归属至少一个 Topic
- 统一 Frontmatter 格式：topic, tags, created, source（不再有 type 字段）
- 统一文件路径：space/{origin}/{topic}/ 或 space/{origin}/{topic}/{subdir}/
- 统一文件名：{topic}_{YYYYMMDD}_{safe_title}.md
- 特殊形态（plan/event/reflect）有固定子目录，其余直接放 topic 目录下
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# ─── Frontmatter 验证 ─────────────────────────────────────────

# vault-writing-spec.md 定义的 7 个必填字段 + origin/source
REQUIRED_FRONTMATTER_FIELDS = [
    "title", "created", "modified", "topic", "type", "status", "tags",
]


def _sanitize_tag(tag: str) -> str:
    """Obsidian 不支持含空格的 tag，统一替换为连字符."""
    return tag.strip().replace(" ", "-")


def validate_frontmatter(frontmatter: dict[str, Any], filepath: str = "") -> dict[str, Any]:
    """确保所有必填字段存在，缺失则填充默认值.

    在写入 .md 文件前调用，防止产生不完整的 frontmatter。
    不会因缺失字段而阻止写入，但会记录 warning 以便排查。

    Args:
        frontmatter: 要验证的 frontmatter 字典
        filepath: 文件路径（用于日志）

    Returns:
        补全后的 frontmatter 字典
    """
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    defaults: dict[str, Any] = {
        "created": now,
        "modified": now,
        "status": "active",
        "tags": [],
        "origin": "crafted",
        "source": "manual",
        "type": "note",
        "topic": "uncategorized",
    }

    missing: list[str] = []
    for f in REQUIRED_FRONTMATTER_FIELDS:
        val = frontmatter.get(f)
        if val is None or val == "" or val == []:
            if f in defaults:
                frontmatter[f] = defaults[f]
                missing.append(f)
            else:
                missing.append(f)

    if missing:
        logger.warning(
            "Frontmatter 缺失字段已自动补全: %s (file: %s)",
            ", ".join(missing),
            filepath or "unknown",
        )

    # Sanitize tags: 空格 → 连字符
    if isinstance(frontmatter.get("tags"), list):
        frontmatter["tags"] = [_sanitize_tag(t) for t in frontmatter["tags"]]

    return frontmatter


# ─── Item 数据模型 ───────────────────────────────────────────

@dataclass
class Item:
    """统一内容条目."""

    title: str
    content: str
    item_type: str = ""  # 仅特殊形态使用：plan, event, reflection（普通内容留空）
    topic: str = ""  # 归属的 topic key
    origin: str = "crafted"  # crafted | found
    source: str = "mcp"  # mcp, douyin, wechat, zhihu, web, ...
    tags: list[str] = field(default_factory=list)
    url: str = ""
    author: str = ""
    status: str = "active"  # active, archived, draft
    extra: dict[str, Any] = field(default_factory=dict)  # 各类型特有的扩展字段
    created: str = ""
    modified: str = ""
    file_path: str = ""  # 写入后填充

    def to_frontmatter(self) -> str:
        """生成统一的 YAML Frontmatter.
        
        遵循 vault/README.md 和 .codebuddy/rules/project-standards.mdc 的规范。
        必填字段：type, topic, created, modified, tags, origin, source, status
        """
        now = self.created or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        mod = self.modified or now

        # type 字段：优先用 item_type，否则根据内容推断
        item_type = self.item_type or "note"

        tag_set = set([self.topic, self.origin] + self.tags)
        if item_type:
            tag_set.add(item_type)
        all_tags = [_sanitize_tag(t) for t in tag_set if t]
        tags_str = ", ".join(f'"{t}"' for t in all_tags)

        lines = [
            "---",
            f'type: "{item_type}"',
            f'topic: "{self.topic}"',
            f'created: "{now}"',
            f'modified: "{mod}"',
            f"tags: [{tags_str}]",
            f'origin: "{self.origin}"',
            f'source: "{self.source}"',
            f'status: "{self.status}"',
        ]

        if self.url:
            lines.append(f'url: "{self.url}"')
        if self.author:
            lines.append(f'author: "{self.author}"')

        # 将 extra 中的字段也写入 frontmatter
        for k, v in self.extra.items():
            if isinstance(v, str):
                lines.append(f'{k}: "{v}"')
            elif isinstance(v, list):
                v_str = ", ".join(f'"{i}"' for i in v)
                lines.append(f"{k}: [{v_str}]")
            elif isinstance(v, bool):
                lines.append(f"{k}: {str(v).lower()}")
            elif v is not None:
                lines.append(f"{k}: {v}")

        lines.append("---")
        return "\n".join(lines)


# ─── Topic 数据模型 ──────────────────────────────────────────

@dataclass
class Topic:
    """主题."""

    name: str
    description: str
    keywords: list[str] = field(default_factory=list)
    parent: str | None = None
    created_at: str = ""
    updated_at: str = ""
    auto_created: bool = False
    content_count: int = 0
    related_topics: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Topic:
        return cls(
            name=data.get("name", ""),
            description=data.get("description", ""),
            keywords=data.get("keywords", []),
            parent=data.get("parent"),
            created_at=data.get("created_at", ""),
            updated_at=data.get("updated_at", ""),
            auto_created=data.get("auto_created", False),
            content_count=data.get("content_count", 0),
            related_topics=data.get("related_topics", []),
        )


# ─── ItemManager ─────────────────────────────────────────────

class ItemManager:
    """统一内容管理器.

    职责：
    1. Topic CRUD + 自动创建 + content_count 实时统计
    2. Item 写入（统一路径 + 统一 Frontmatter）
    3. Item 检索（按 topic / 关键词 / 时间）
    4. Item 列表（按 topic 分组统计）
    """

    # 特殊形态 -> 子目录名（只有有固定模板结构的才需要子目录）
    TYPE_SUBDIRS: dict[str, str] = {
        "worklog": "worklog",
        "plan": "plans",
        "event": "events",
        "reflection": "reflections",
    }

    def __init__(self, space_dir: str | Path, flux_dir: str | Path) -> None:
        self.space_dir = Path(space_dir)
        self.flux_dir = Path(flux_dir)
        self.topics_file = self.flux_dir / "topics.json"

        # 确保目录存在
        self.space_dir.mkdir(parents=True, exist_ok=True)
        self.flux_dir.mkdir(parents=True, exist_ok=True)

        # 加载 topics
        self.topics: dict[str, Topic] = {}
        self._load_topics()

    # ─── Topic 管理 ───────────────────────────────────────

    def _load_topics(self) -> None:
        if self.topics_file.exists():
            try:
                data = json.loads(self.topics_file.read_text(encoding="utf-8"))
                for key, td in data.get("topics", {}).items():
                    self.topics[key] = Topic.from_dict(td)
            except (json.JSONDecodeError, KeyError):
                self.topics = {}

    def _save_topics(self) -> None:
        data = {
            "topics": {k: t.to_dict() for k, t in self.topics.items()},
            "updated_at": datetime.now().isoformat(),
        }
        self.topics_file.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def ensure_topic(self, key: str, name: str = "", description: str = "") -> Topic:
        """确保 topic 存在，不存在则自动创建.

        这是核心方法：任何写入操作前都应调用，保证 topic 一定存在。
        """
        key = self._normalize_key(key)
        if key in self.topics:
            return self.topics[key]

        # 自动创建
        now = datetime.now().isoformat()
        topic = Topic(
            name=name or key.replace("-", " ").title(),
            description=description or f"{name or key} 相关内容",
            keywords=[name or key],
            created_at=now,
            updated_at=now,
            auto_created=not name,  # 有名字说明是显式创建
            content_count=0,
        )
        self.topics[key] = topic
        self._save_topics()
        return topic

    def create_topic(
        self,
        key: str,
        name: str,
        description: str = "",
        keywords: list[str] | None = None,
        parent: str | None = None,
    ) -> Topic:
        """显式创建 topic."""
        key = self._normalize_key(key)
        if key in self.topics:
            return self.topics[key]

        now = datetime.now().isoformat()
        topic = Topic(
            name=name,
            description=description or f"{name}相关内容",
            keywords=keywords or [name],
            parent=parent,
            created_at=now,
            updated_at=now,
            auto_created=False,
        )
        self.topics[key] = topic
        self._save_topics()
        return topic

    def update_topic(self, key: str, **kwargs: Any) -> Topic | None:
        if key not in self.topics:
            return None
        topic = self.topics[key]
        for field_name, value in kwargs.items():
            if hasattr(topic, field_name) and value is not None:
                setattr(topic, field_name, value)
        topic.updated_at = datetime.now().isoformat()
        self._save_topics()
        return topic

    def delete_topic(self, key: str) -> bool:
        if key not in self.topics:
            return False
        del self.topics[key]
        self._save_topics()
        return True

    def list_topics(self) -> dict[str, Topic]:
        return self.topics

    def suggest_merge(self) -> list[tuple[str, str, float]]:
        """建议合并的相似 topic 对."""
        suggestions = []
        keys = list(self.topics.keys())
        for i, k1 in enumerate(keys):
            for k2 in keys[i + 1:]:
                kw1 = set(self.topics[k1].keywords)
                kw2 = set(self.topics[k2].keywords)
                if not kw1 or not kw2:
                    continue
                sim = len(kw1 & kw2) / len(kw1 | kw2)
                if sim >= 0.6:
                    suggestions.append((k1, k2, sim))
        suggestions.sort(key=lambda x: x[2], reverse=True)
        return suggestions

    def _increment_count(self, topic_key: str) -> None:
        if topic_key in self.topics:
            self.topics[topic_key].content_count += 1
            self._save_topics()

    def recount_topic(self, topic_key: str) -> int:
        """重新统计某个 topic 下的实际文件数."""
        count = 0
        for origin in ("crafted", "found"):
            origin_dir = self.space_dir / origin
            if not origin_dir.exists():
                continue
            # 递归搜索该 topic 下的所有 md 文件
            topic_dir = origin_dir / topic_key
            if topic_dir.exists():
                count += len(list(topic_dir.rglob("*.md")))
            # 也搜索在其他目录中 frontmatter 含该 topic 的文件（代价较高，暂不做）
        if topic_key in self.topics:
            self.topics[topic_key].content_count = count
            self._save_topics()
        return count

    def recount_all(self) -> dict[str, int]:
        """重新统计所有 topic 的内容数."""
        result = {}
        for key in self.topics:
            result[key] = self.recount_topic(key)
        return result

    # ─── Markdown 修复 ──────────────────────────────────────

    @staticmethod
    def _fix_markdown_tables(text: str) -> str:
        """修复 Markdown 表格的常见格式问题.

        解决的问题：
        - 分隔行尾部多余的 | （如 |------|----|| → |------|------|）
        - 分隔行的列数与表头行不一致（自动补齐或裁剪）

        设计决策：
        - 只修复分隔行（由 |、-、:、空格组成的行），不动内容行
        - 通过检测上一行（表头）的列数来校准分隔行
        - 保守策略：只在明确识别到表格结构时才修复
        """
        lines = text.split("\n")
        fixed_lines: list[str] = []

        # 匹配表格分隔行：只包含 |、-、:、空格的行
        sep_pattern = re.compile(r"^\|[\s:|-]+\|?\s*$")

        for i, line in enumerate(lines):
            if sep_pattern.match(line) and i > 0:
                # 找到分隔行，检查上一行（表头）的列数
                header_line = fixed_lines[-1] if fixed_lines else ""
                header_cols = len(
                    [c for c in header_line.split("|") if c.strip() != ""]
                ) if "|" in header_line else 0

                if header_cols > 0:
                    # 提取分隔行中的 cell 定义（如 ---, :--:, ---: 等）
                    cells = [
                        c.strip()
                        for c in line.split("|")
                        if c.strip() != ""
                    ]
                    # 过滤掉空的 cell（由多余的 || 产生）
                    cells = [c for c in cells if re.match(r"^[:|-]+$", c)]

                    # 校准列数：补齐或裁剪到与表头一致
                    if len(cells) < header_cols:
                        cells.extend(["---"] * (header_cols - len(cells)))
                    elif len(cells) > header_cols:
                        cells = cells[:header_cols]

                    # 重建分隔行
                    line = "| " + " | ".join(cells) + " |"

            fixed_lines.append(line)

        return "\n".join(fixed_lines)

    # ─── Item 写入 ────────────────────────────────────────

    def save_item(self, item: Item, subdir: str = "", filename: str = "") -> Path:
        """统一的 Item 写入方法.

        路径规则：
        - space/{origin}/{topic}/{subdir}/{filename}.md
        - 如果 subdir 为空，则 space/{origin}/{topic}/{filename}.md

        Args:
            item: 要保存的 Item
            subdir: 额外子目录（如 prompt 的 category，worklog 的年月）
            filename: 自定义文件名（不含 .md），不传则自动生成

        Returns:
            写入的文件路径
        """
        now = datetime.now()
        if not item.created:
            item.created = now.strftime("%Y-%m-%d %H:%M:%S")
        if not item.modified:
            item.modified = now.strftime("%Y-%m-%d %H:%M:%S")

        # 确保 topic 存在
        self.ensure_topic(item.topic)

        # 构建目录路径
        target_dir = self.space_dir / item.origin / item.topic
        if subdir:
            target_dir = target_dir / subdir

        # 添加 type 子目录（如果有定义且没有自定义 subdir）
        if not subdir:
            type_subdir = self.TYPE_SUBDIRS.get(item.item_type, "")
            if type_subdir:
                target_dir = target_dir / type_subdir

        target_dir.mkdir(parents=True, exist_ok=True)

        # 生成文件名
        if not filename:
            safe_title = self._safe_filename(item.title, max_len=40)
            filename = f"{now.strftime('%Y%m%d')}_{safe_title}"

        filepath = target_dir / f"{filename}.md"

        # 修复 Markdown 表格格式问题（分隔行多余管道符等）
        item.content = self._fix_markdown_tables(item.content)

        # 验证 frontmatter 完整性（写入前拦截缺失字段）
        fm_dict = {
            "title": item.title,
            "type": item.item_type or "note",
            "topic": item.topic,
            "created": item.created,
            "modified": item.modified,
            "tags": item.tags,
            "origin": item.origin,
            "source": item.source,
            "status": item.status,
        }
        validated = validate_frontmatter(fm_dict, str(filepath))
        # 回写被补全的字段到 item
        if not item.item_type:
            item.item_type = validated.get("type", "note")
        if not item.topic:
            item.topic = validated.get("topic", "uncategorized")

        # 构建完整内容
        full_content = f"{item.to_frontmatter()}\n\n{item.content}"
        filepath.write_text(full_content, encoding="utf-8")

        # 更新计数
        self._increment_count(item.topic)

        # 回填路径
        item.file_path = str(filepath)
        return filepath

    def update_item(self, filepath: str | Path, new_content: str) -> Path:
        """更新已有 Item 的内容（保留 Frontmatter，更新 modified）."""
        fp = Path(filepath)
        if not fp.exists():
            raise FileNotFoundError(f"文件不存在: {filepath}")

        existing = fp.read_text(encoding="utf-8")

        # 提取并更新 frontmatter
        if existing.startswith("---"):
            parts = existing.split("---", 2)
            if len(parts) >= 3:
                fm = parts[1]
                # 更新 modified 时间
                now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                fm = re.sub(
                    r'modified: ".*?"',
                    f'modified: "{now}"',
                    fm,
                )
                new_content = self._fix_markdown_tables(new_content)
                full_content = f"---{fm}---\n\n{new_content}"
                fp.write_text(full_content, encoding="utf-8")
                return fp

        # 没有 frontmatter 的文件 — 补充默认 frontmatter 再写入
        new_content = self._fix_markdown_tables(new_content)
        # 从路径推断 topic 和 origin
        rel = fp.relative_to(self.space_dir) if str(fp).startswith(str(self.space_dir)) else None
        inferred_origin = rel.parts[0] if rel and len(rel.parts) >= 2 else "crafted"
        inferred_topic = rel.parts[1] if rel and len(rel.parts) >= 2 else "uncategorized"
        fm_dict = validate_frontmatter(
            {"title": fp.stem, "topic": inferred_topic, "origin": inferred_origin},
            str(fp),
        )
        fm_lines = ["---"]
        for k, v in fm_dict.items():
            if isinstance(v, list):
                v_str = ", ".join(f'"{i}"' for i in v)
                fm_lines.append(f"{k}: [{v_str}]")
            else:
                fm_lines.append(f'{k}: "{v}"')
        fm_lines.append("---")
        full_content = "\n".join(fm_lines) + "\n\n" + new_content
        fp.write_text(full_content, encoding="utf-8")
        return fp

    def append_to_item(self, filepath: str | Path, content: str) -> Path:
        """向已有 Item 追加内容."""
        fp = Path(filepath)
        if not fp.exists():
            raise FileNotFoundError(f"文件不存在: {filepath}")

        existing = fp.read_text(encoding="utf-8")
        content = self._fix_markdown_tables(content)
        fp.write_text(existing + "\n" + content, encoding="utf-8")
        return fp

    # ─── Item 检索 ────────────────────────────────────────

    def list_items(
        self,
        topic: str | None = None,
        item_type: str | None = None,
        origin: str | None = None,
        limit: int = 50,
        include_archived: bool = False,
    ) -> list[dict[str, Any]]:
        """列出符合条件的 Items（返回摘要信息列表）."""
        results = []

        origins = [origin] if origin else ["crafted", "found"]

        for o in origins:
            base = self.space_dir / o
            if not base.exists():
                continue

            if topic:
                dirs = [base / topic]
            else:
                dirs = [d for d in base.iterdir() if d.is_dir()]

            for d in dirs:
                if not d.exists():
                    continue
                for md_file in sorted(d.rglob("*.md"), key=lambda f: f.stat().st_mtime, reverse=True):
                    meta = self._parse_frontmatter(md_file)
                    if not include_archived and meta.get("status") == "archived":
                        continue
                    if item_type and meta.get("type") != item_type:
                        continue
                    meta["file_path"] = str(md_file)
                    meta["file_name"] = md_file.name
                    # 提取标题（第一个 # 开头的行）
                    if "title" not in meta:
                        try:
                            text = md_file.read_text(encoding="utf-8")
                            for line in text.split("\n"):
                                if line.startswith("# "):
                                    meta["title"] = line[2:].strip()
                                    break
                        except Exception:
                            pass
                    results.append(meta)
                    if len(results) >= limit:
                        return results

        return results

    def search_items(
        self,
        query: str,
        topic: str | None = None,
        item_type: str | None = None,
        days: int | None = None,
        limit: int = 20,
        include_archived: bool = False,
    ) -> list[dict[str, Any]]:
        """全文搜索 Items."""
        results = []
        query_lower = query.lower()
        cutoff = datetime.now() - timedelta(days=days) if days else None

        for origin in ("crafted", "found"):
            base = self.space_dir / origin
            if not base.exists():
                continue

            search_dirs = [base / topic] if topic else [d for d in base.iterdir() if d.is_dir()]

            for d in search_dirs:
                if not d.exists():
                    continue
                for md_file in d.rglob("*.md"):
                    try:
                        if cutoff:
                            mtime = datetime.fromtimestamp(md_file.stat().st_mtime)
                            if mtime < cutoff:
                                continue

                        text = md_file.read_text(encoding="utf-8")
                        if query_lower not in text.lower():
                            continue

                        meta = self._parse_frontmatter(md_file)
                        if not include_archived and meta.get("status") == "archived":
                            continue
                        if item_type and meta.get("type") != item_type:
                            continue

                        # 提取匹配的段落片段
                        for line in text.split("\n"):
                            if line.startswith("# "):
                                meta["title"] = line[2:].strip()
                                break

                        meta["file_path"] = str(md_file)
                        meta["file_name"] = md_file.name
                        # 提取匹配上下文
                        idx = text.lower().find(query_lower)
                        start = max(0, idx - 100)
                        end = min(len(text), idx + len(query) + 200)
                        meta["snippet"] = text[start:end]

                        results.append(meta)
                        if len(results) >= limit:
                            return results
                    except Exception:
                        continue

        return results

    def get_recent(
        self,
        days: int = 7,
        topic: str | None = None,
        item_type: str | None = None,
        limit: int = 30,
        include_archived: bool = False,
    ) -> list[dict[str, Any]]:
        """获取最近 N 天的内容."""
        cutoff = datetime.now() - timedelta(days=days)
        results = []

        for origin in ("crafted", "found"):
            base = self.space_dir / origin
            if not base.exists():
                continue

            search_dirs = [base / topic] if topic else [d for d in base.iterdir() if d.is_dir()]

            for d in search_dirs:
                if not d.exists():
                    continue
                for md_file in d.rglob("*.md"):
                    try:
                        mtime = datetime.fromtimestamp(md_file.stat().st_mtime)
                        if mtime < cutoff:
                            continue

                        meta = self._parse_frontmatter(md_file)
                        if not include_archived and meta.get("status") == "archived":
                            continue
                        if item_type and meta.get("type") != item_type:
                            continue

                        # 提取标题
                        text = md_file.read_text(encoding="utf-8")
                        for line in text.split("\n"):
                            if line.startswith("# "):
                                meta["title"] = line[2:].strip()
                                break

                        meta["file_path"] = str(md_file)
                        meta["file_name"] = md_file.name
                        meta["mtime"] = mtime.isoformat()
                        results.append(meta)
                    except Exception:
                        continue

        results.sort(key=lambda x: x.get("mtime", ""), reverse=True)
        return results[:limit]

    def get_item_content(self, filepath: str | Path) -> str:
        """读取 Item 的完整内容."""
        fp = Path(filepath)
        if not fp.exists():
            raise FileNotFoundError(f"文件不存在: {filepath}")
        return fp.read_text(encoding="utf-8")

    def get_topic_items(self, topic: str) -> list[dict[str, Any]]:
        """获取某个 topic 下所有 items 的摘要信息（递归搜索）."""
        return self.list_items(topic=topic, limit=200)

    # ─── 统计 ─────────────────────────────────────────────

    def stats(self) -> dict[str, Any]:
        """返回全局统计信息."""
        total = 0
        by_topic: dict[str, int] = {}
        by_type: dict[str, int] = {}

        for origin in ("crafted", "found"):
            base = self.space_dir / origin
            if not base.exists():
                continue
            for topic_dir in base.iterdir():
                if not topic_dir.is_dir():
                    continue
                for md_file in topic_dir.rglob("*.md"):
                    total += 1
                    topic_name = topic_dir.name
                    by_topic[topic_name] = by_topic.get(topic_name, 0) + 1

                    meta = self._parse_frontmatter(md_file)
                    t = meta.get("type", "unknown")
                    by_type[t] = by_type.get(t, 0) + 1

        return {
            "total": total,
            "by_topic": dict(sorted(by_topic.items(), key=lambda x: x[1], reverse=True)),
            "by_type": dict(sorted(by_type.items(), key=lambda x: x[1], reverse=True)),
            "topic_count": len(self.topics),
        }

    # ─── 工具方法 ─────────────────────────────────────────

    def _parse_frontmatter(self, filepath: Path) -> dict[str, Any]:
        """解析 Markdown 文件的 YAML Frontmatter."""
        try:
            text = filepath.read_text(encoding="utf-8")
            if not text.startswith("---"):
                return {}

            parts = text.split("---", 2)
            if len(parts) < 3:
                return {}

            fm_text = parts[1].strip()
            meta: dict[str, Any] = {}
            for line in fm_text.split("\n"):
                line = line.strip()
                if ":" not in line:
                    continue
                key, _, value = line.partition(":")
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                # 简单解析 list
                if value.startswith("[") and value.endswith("]"):
                    items = value[1:-1].split(",")
                    meta[key] = [i.strip().strip('"').strip("'") for i in items if i.strip()]
                else:
                    meta[key] = value
            return meta
        except Exception:
            return {}

    @staticmethod
    def _safe_filename(title: str, max_len: int = 40) -> str:
        return re.sub(r'[^\w\u4e00-\u9fff-]', '_', title).strip('_')[:max_len]

    @staticmethod
    def _normalize_key(key: str) -> str:
        return key.lower().strip().replace(" ", "-").replace("_", "-")
