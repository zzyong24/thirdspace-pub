"""ThirdSpace MCP Server — Open Source Edition.

Core Philosophy:
- Everything is an Item, Topic is the only classification axis
- ItemManager is the single data access layer
- MCP tools only do IO, intelligence is handled by AI
- All content assets have unified Frontmatter, paths, and retrieval

Open Source tools included:
- Topic management (5 tools)
- Notes & Knowledge cards (3 tools)
- Worklog (3 tools)
- Prompt management (1 tool)
- Ship-Learn-Next plans (5 tools)
- Project documentation (2 tools)
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from ts.config import Config, load_config
from ts.items.manager import ItemManager, Item

# Add skills to path
SKILLS_BASE = Path(__file__).parent.parent.parent / "skills"
SKILL_DIR = SKILLS_BASE / "ship-learn-next" / "scripts"
MVP_SKILL_DIR = SKILLS_BASE / "mvp-project" / "scripts"
WORKLOG_SKILL_DIR = SKILLS_BASE / "worklog" / "scripts"
for _skill_dir in (SKILL_DIR, MVP_SKILL_DIR, WORKLOG_SKILL_DIR):
    if str(_skill_dir) not in sys.path:
        sys.path.insert(0, str(_skill_dir))

# Create MCP Server
mcp = FastMCP("thirdspace")

# Global cache
_config: Config | None = None
_item_manager: ItemManager | None = None


def get_config() -> Config:
    global _config
    if _config is None:
        _config = load_config()
    return _config


def get_manager() -> ItemManager:
    global _item_manager
    if _item_manager is None:
        config = get_config()
        _item_manager = ItemManager(
            space_dir=config.sync.context_dir,
            flux_dir=config.sync.raw_dir,
        )
        # Sync core topics from config to topics.json
        for key, tc in config.context.get_all_topics().items():
            _item_manager.ensure_topic(key, tc.name, tc.description)
    return _item_manager


def _safe_filename(title: str, max_len: int = 40) -> str:
    import re
    return re.sub(r'[^\w\u4e00-\u9fff-]', '_', title).strip('_')[:max_len]


# ══════════════════════════════════════════════════════════════
# Infrastructure: Topic + Unified Retrieval
# ══════════════════════════════════════════════════════════════


@mcp.tool()
async def list_topics() -> str:
    """List all topics with content statistics."""
    try:
        mgr = get_manager()
        topics = mgr.list_topics()
        if not topics:
            return "No topics configured."

        lines = ["## Available Topics", ""]
        lines.append("| Key | Name | Description | Count |")
        lines.append("|-----|------|-------------|-------|")
        for key, topic in topics.items():
            lines.append(f"| `{key}` | {topic.name} | {topic.description[:30]} | {topic.content_count} |")
        lines.append("")
        lines.append(f"**Total**: {len(topics)} topics")
        return "\n".join(lines)
    except Exception as e:
        return f"Failed to list topics: {type(e).__name__}: {e}"


@mcp.tool()
async def manage_topic(
    action: str,
    topic_key: str | None = None,
    name: str | None = None,
    description: str | None = None,
    keywords: list[str] | None = None,
    parent: str | None = None,
) -> str:
    """Manage topics — create, update, delete, or query.

    Args:
        action: Operation type (create | update | delete | list | suggest_merge | recount)
        topic_key: Topic key
        name: Display name
        description: Topic description
        keywords: Keyword list
        parent: Parent topic key
    """
    try:
        mgr = get_manager()

        if action == "list":
            return await list_topics()

        elif action == "create":
            if not topic_key or not name:
                return "❌ Creating a topic requires topic_key and name"
            if topic_key in mgr.topics:
                return f"❌ Topic '{topic_key}' already exists"
            topic = mgr.create_topic(
                key=topic_key, name=name,
                description=description or f"{name} related content",
                keywords=keywords or [name], parent=parent,
            )
            return f"✅ Topic created: {topic_key} ({topic.name})"

        elif action == "update":
            if not topic_key:
                return "❌ Update requires topic_key"
            kwargs: dict[str, Any] = {}
            if name:
                kwargs["name"] = name
            if description:
                kwargs["description"] = description
            if keywords:
                kwargs["keywords"] = keywords
            if parent:
                kwargs["parent"] = parent
            result = mgr.update_topic(topic_key, **kwargs)
            return f"✅ Topic '{topic_key}' updated" if result else f"❌ Topic '{topic_key}' not found"

        elif action == "delete":
            if not topic_key:
                return "❌ Delete requires topic_key"
            ok = mgr.delete_topic(topic_key)
            return f"✅ Topic '{topic_key}' deleted" if ok else f"❌ Topic '{topic_key}' not found"

        elif action == "suggest_merge":
            suggestions = mgr.suggest_merge()
            if not suggestions:
                return "No similar topic pairs found."
            lines = ["## Suggested Merges", ""]
            for t1, t2, sim in suggestions[:10]:
                lines.append(f"- `{t1}` ↔ `{t2}` (similarity: {sim:.0%})")
            return "\n".join(lines)

        elif action == "recount":
            counts = mgr.recount_all()
            lines = ["## Content Count Recalculated", ""]
            for k, c in counts.items():
                lines.append(f"- `{k}`: {c}")
            return "\n".join(lines)

        else:
            return f"❌ Unknown action: {action}"
    except Exception as e:
        return f"Operation failed: {type(e).__name__}: {e}"


@mcp.tool()
async def get_context(topic: str | None = None) -> str:
    """Get content overview for a topic (recursively searches all subdirectories).

    Args:
        topic: Topic key. If omitted, returns global overview.
    """
    try:
        mgr = get_manager()

        if topic:
            items = mgr.get_topic_items(topic)
            if not items:
                return f"Topic '{topic}' has no content."

            lines = [f"## {topic} Content ({len(items)} items)", ""]
            lines.append("| Type | Title | Created | Origin |")
            lines.append("|------|-------|---------|--------|")
            for item in items:
                title = item.get("title", item.get("file_name", ""))[:40]
                lines.append(
                    f"| {item.get('type', '-')} | {title} "
                    f"| {item.get('created', '-')[:10]} | {item.get('origin', '-')} |"
                )
            return "\n".join(lines)

        # Global overview
        stats = mgr.stats()
        lines = ["## Knowledge Base Overview", ""]
        lines.append(f"**Total items**: {stats['total']}")
        lines.append(f"**Topics**: {stats['topic_count']}")
        lines.append("")

        if stats["by_topic"]:
            lines.append("### By Topic")
            for k, c in stats["by_topic"].items():
                lines.append(f"- `{k}`: {c}")
            lines.append("")

        if stats["by_type"]:
            lines.append("### By Type")
            for k, c in stats["by_type"].items():
                lines.append(f"- `{k}`: {c}")

        return "\n".join(lines)
    except Exception as e:
        return f"Failed to get context: {type(e).__name__}: {e}"


@mcp.tool()
async def query_context(query: str, topics: list[str] | None = None) -> str:
    """Search content across topics.

    Args:
        query: Search keywords
        topics: Limit search to these topics
    """
    try:
        mgr = get_manager()

        if topics:
            all_results = []
            for t in topics:
                all_results.extend(mgr.search_items(query, topic=t))
        else:
            all_results = mgr.search_items(query)

        if not all_results:
            return f'No content matching "{query}" found.'

        lines = [f"## Search: '{query}'", f"**Found {len(all_results)} matches**", ""]
        for item in all_results[:10]:
            title = item.get("title", item.get("file_name", "unknown"))
            lines.append(f"### {title}")
            lines.append(f"> Topic: {item.get('topic', '-')} | Type: {item.get('type', '-')} | Origin: {item.get('origin', '-')}")
            if item.get("snippet"):
                lines.append(f"\n{item['snippet'][:300]}...")
            lines.append("\n---\n")
        return "\n".join(lines)
    except Exception as e:
        return f"Search failed: {type(e).__name__}: {e}"


@mcp.tool()
async def search_recent(days: int = 7, topic: str | None = None) -> str:
    """Search content from the last N days.

    Args:
        days: How many days to look back
        topic: Limit to topic
    """
    try:
        mgr = get_manager()
        results = mgr.get_recent(days=days, topic=topic)

        if not results:
            return f"No new content in the last {days} days."

        lines = [f"## Last {days} Days", f"**Found {len(results)} items**", ""]
        for item in results:
            title = item.get("title", item.get("file_name", ""))
            lines.append(f"- **{title}** ({item.get('topic', '-')}, {item.get('mtime', '')[:10]})")

        return "\n".join(lines)
    except Exception as e:
        return f"Search failed: {type(e).__name__}: {e}"


# ══════════════════════════════════════════════════════════════
# Notes & Knowledge Cards
# ══════════════════════════════════════════════════════════════


@mcp.tool()
async def add_note(content: str, topic: str, title: str | None = None) -> str:
    """Quickly add a note to a topic.

    Args:
        content: Note content
        topic: Topic key
        title: Note title
    """
    try:
        mgr = get_manager()
        now = datetime.now()
        note_title = title or f"Note {now.strftime('%H:%M')}"

        item = Item(
            title=note_title,
            content=f"# {note_title}\n\n{content}",
            item_type="note",
            topic=topic,
            origin="crafted",
            source="mcp",
        )
        filepath = mgr.save_item(item)
        return f"✅ Note added to `{topic}`\nFile: {filepath}"
    except Exception as e:
        return f"Failed to add note: {type(e).__name__}: {e}"


async def _fetch_html_with_playwright(url: str, timeout: int = 60000, wait_after: int = 5000) -> str:
    """Fetch dynamic web pages using Playwright."""
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        try:
            page = await browser.new_page()
            await page.goto(url, wait_until="domcontentloaded", timeout=timeout)
            await page.wait_for_timeout(wait_after)
            try:
                await page.wait_for_selector(
                    "article, .article-content, #js_content, .content, main",
                    timeout=10000,
                )
            except Exception:
                pass
            return await page.content()
        finally:
            await browser.close()


@mcp.tool()
async def collect_content(
    url: str,
    html: str | None = None,
    topic: str | None = None,
    download_images: bool = True,
) -> str:
    """Collect web content into the knowledge base.

    Step 1: Fetch page, extract body text, save raw content to flux/intake/.
    Returns body text for AI to generate knowledge card, then call save_knowledge_card.

    Args:
        url: Web page URL
        html: HTML content (optional)
        topic: Target topic (default: reading)
        download_images: Whether to download images
    """
    try:
        from ts.extractors import WebExtractor, ImageHandler
        from ts.extractors.sites import WechatExtractor, ZhihuExtractor
        from urllib.parse import urlparse

        config = get_config()
        raw_dir = Path(config.sync.raw_dir)
        mgr = get_manager()

        if not html:
            try:
                html = await _fetch_html_with_playwright(url)
            except ImportError:
                return "⚠️ Playwright required: pip install playwright && playwright install chromium"
            except Exception as e:
                return f"❌ Fetch failed: {type(e).__name__}: {e}"

        domain = urlparse(url).netloc.lower()
        if "mp.weixin.qq.com" in domain or "weixin.qq.com" in domain:
            extractor = WechatExtractor()
        elif "zhihu.com" in domain:
            extractor = ZhihuExtractor()
        else:
            extractor = WebExtractor()

        extracted = await extractor.extract(url, html)

        image_infos = []
        processed_content = extracted.content
        if download_images and extracted.images:
            assets_dir = raw_dir / "intake" / "assets" / "images"
            image_handler = ImageHandler(assets_dir=assets_dir)
            processed_content, image_infos = await image_handler.process_content(
                extracted.content, source_url=url
            )

        final_topic = topic or "reading"
        mgr.ensure_topic(final_topic)

        # Save raw content to flux/intake/
        now = datetime.now()
        safe_title = _safe_filename(extracted.title, 50)
        collect_dir = raw_dir / "intake"
        collect_dir.mkdir(parents=True, exist_ok=True)
        raw_filename = f"{extracted.site_type}_{now.strftime('%Y%m%d_%H%M%S')}_{safe_title}.md"
        raw_filepath = collect_dir / raw_filename

        # URL dedup
        is_duplicate = False
        for existing_file in collect_dir.glob("*.md"):
            try:
                head = existing_file.read_text(encoding="utf-8")[:500]
                if url in head:
                    is_duplicate = True
                    raw_filepath = existing_file
                    break
            except Exception:
                continue

        if not is_duplicate:
            raw_filepath.write_text(
                f"# {extracted.title}\n\n**URL**: {url}\n\n{processed_content}",
                encoding="utf-8",
            )

        content_for_ai = processed_content[:8000]
        if len(processed_content) > 8000:
            content_for_ai += "\n\n...(content truncated at 8000 chars)"

        return f"""✅ Content fetched

📄 Title: {extracted.title}
👤 Author: {extracted.author or 'Unknown'}
🏠 Source: {extracted.site_name or extracted.site_type}
📅 Published: {extracted.publish_date or 'Unknown'}
📊 Words: {extracted.word_count}
📍 Topic: {final_topic}
📁 Raw file: {raw_filepath.name}

---
⚡ Please generate a knowledge card based on the text below, then call save_knowledge_card.
Generate: 1) Summary 2) Key points 3) Thinking questions 4) Tags

---
【Content Start】

{content_for_ai}

【Content End】

---
Metadata (pass to save_knowledge_card):
- title: {extracted.title}
- topic: {final_topic}
- site_type: {extracted.site_type}
- url: {url}
- author: {extracted.author or ''}
- publish_date: {extracted.publish_date or ''}
- site_name: {extracted.site_name or extracted.site_type}
- raw_filepath: {raw_filepath.name}
"""
    except ImportError as e:
        return f"⚠️ Missing dependency: {e}\npip install trafilatura beautifulsoup4"
    except Exception as e:
        return f"❌ Collection failed: {type(e).__name__}: {e}"


@mcp.tool()
async def save_knowledge_card(
    title: str,
    summary: str,
    key_points: list[str],
    thinking_questions: list[str],
    tags: list[str] | None = None,
    topic: str = "reading",
    site_type: str = "web",
    url: str = "",
    author: str = "",
    publish_date: str = "",
    site_name: str = "",
    raw_filepath: str = "",
) -> str:
    """Save AI-generated knowledge card to the knowledge base.

    Args:
        title: Article title
        summary: AI-generated summary
        key_points: Key takeaways list
        thinking_questions: Deep thinking questions
        tags: Tag list
        topic: Topic key
        site_type: Source site type
        url: Original URL
        author: Author
        publish_date: Publish date
        site_name: Site name
        raw_filepath: Raw content filename
    """
    try:
        mgr = get_manager()

        body_lines = [f"# {title}", ""]

        if raw_filepath:
            body_lines.append(f"> **Raw text**: [[flux/intake/{raw_filepath}]]")
        body_lines.extend([
            f"> **Source**: {site_name or site_type}",
            f"> **Author**: {author or 'Unknown'}",
            f"> **Published**: {publish_date or 'Unknown'}",
        ])
        if url:
            body_lines.append(f"> **URL**: [{url}]({url})")
        body_lines.extend(["", "---", "", "## Summary", "", summary, "", "## Key Points", ""])
        for i, point in enumerate(key_points, 1):
            body_lines.append(f"{i}. {point}")
        body_lines.extend(["", "## Deep Thinking", ""])
        for q in thinking_questions:
            body_lines.append(f"- [ ] {q}")
        body_lines.extend(["", "---", f"\n*Collected at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*"])

        item = Item(
            title=title,
            content="\n".join(body_lines),
            item_type="card",
            topic=topic,
            origin="found",
            source=site_type,
            tags=tags or [],
            url=url,
            author=author,
            extra={
                "publish_date": publish_date,
                "site_name": site_name,
            },
        )

        filepath = mgr.save_item(item, subdir=site_type)
        return f"""✅ Knowledge card saved

📄 Title: {title}
📍 Topic: {topic}
💾 Path: {filepath}
📝 Summary: {summary[:80]}...
🔑 Points: {len(key_points)}
❓ Questions: {len(thinking_questions)}
"""
    except Exception as e:
        return f"❌ Save failed: {type(e).__name__}: {e}"


# ══════════════════════════════════════════════════════════════
# Ship-Learn-Next Plans
# ══════════════════════════════════════════════════════════════


@mcp.tool()
async def create_ship_plan(
    topic: str,
    focus: str | None = None,
    duration_weeks: int = 4,
) -> str:
    """Create a Ship-Learn-Next practice plan from knowledge base content.

    Step 1: Read relevant content from the knowledge base, return to AI.
    AI generates the plan, then calls save_ship_plan.

    Args:
        topic: Source topic key
        focus: Focus area
        duration_weeks: Plan duration in weeks
    """
    try:
        mgr = get_manager()

        if topic not in mgr.topics:
            available = ", ".join(mgr.topics.keys())
            return f"Topic '{topic}' not found. Available: {available}"

        items = mgr.list_items(topic=topic, limit=10)
        knowledge_pieces = []
        for meta in items:
            try:
                content = Path(meta["file_path"]).read_text(encoding="utf-8")
                if focus:
                    lines = content.split("\n")
                    relevant = [l for l in lines if focus.lower() in l.lower()]
                    if relevant:
                        knowledge_pieces.append(f"--- {meta['file_name']} ---\n" + "\n".join(relevant[:15]))
                else:
                    knowledge_pieces.append(f"--- {meta['file_name']} ---\n" + content[:2000])
            except Exception:
                continue

        if not knowledge_pieces:
            return f"Topic '{topic}' has no content."

        all_knowledge = "\n\n".join(knowledge_pieces)[:8000]
        plan_name = focus or f"{topic} learning plan"

        return f"""✅ Knowledge materials ready

📍 Topic: {topic}
🎯 Focus: {focus or 'All'}
📅 Duration: {duration_weeks} weeks
📄 Materials: {len(knowledge_pieces)} pieces

---
⚡ Please generate a Ship-Learn-Next plan, then call save_ship_plan.

Generate:
1. plan_name, learning_goal, expected_outcomes
2. weeks: each with theme, ship_task, ship_criteria, learn_prompts

---
【Materials Start】

{all_knowledge}

【Materials End】

---
Metadata:
- plan_name: {plan_name}
- source_topic: {topic}
- duration_weeks: {duration_weeks}
"""
    except Exception as e:
        return f"Read failed: {type(e).__name__}: {e}"


@mcp.tool()
async def save_ship_plan(
    plan_name: str,
    source_topic: str,
    learning_goal: str,
    expected_outcomes: list[str],
    weeks: list[dict],
    duration_weeks: int = 4,
) -> str:
    """Save AI-generated Ship-Learn-Next plan.

    Args:
        plan_name: Plan name
        source_topic: Source topic
        learning_goal: Learning goal
        expected_outcomes: Expected outcomes
        weeks: Weekly plans
        duration_weeks: Number of weeks
    """
    try:
        from datetime import timedelta

        mgr = get_manager()
        now = datetime.now()

        lines = [
            f"# Ship-Learn-Next Plan - {plan_name}",
            "",
            "## Learning Goal", "", learning_goal, "",
            "## Expected Outcomes", "",
        ]
        for outcome in expected_outcomes:
            lines.append(f"- {outcome}")
        lines.extend(["", "## Iteration Plan", ""])

        for i, week in enumerate(weeks):
            week_num = i + 1
            start = now + timedelta(days=i * 7)
            end = start + timedelta(days=6)
            lines.extend([
                f"### Week {week_num}: {week.get('theme', f'Round {week_num}')}",
                f"**Period**: {start.strftime('%m/%d')} - {end.strftime('%m/%d')}", "",
                f"**🚀 SHIP**: {week.get('ship_task', '')}", "",
                f"**✅ Criteria**: {week.get('ship_criteria', '')}", "",
                "**📝 LEARN**:",
            ])
            for prompt in week.get("learn_prompts", []):
                lines.append(f"- [ ] {prompt}")
            lines.extend(["", "**⏭️ NEXT**: Adjust next week based on reflection", "", "---", ""])

        item = Item(
            title=plan_name,
            content="\n".join(lines),
            item_type="plan",
            topic=source_topic,
            origin="crafted",
            source="mcp",
            extra={
                "plan_type": "ship-learn-next",
                "duration_weeks": str(duration_weeks),
            },
        )
        filepath = mgr.save_item(item)
        return f"""✅ Plan saved

📄 Plan: {plan_name}
📍 Topic: {source_topic}
📅 Duration: {duration_weeks} weeks
💾 Path: {filepath}
"""
    except Exception as e:
        return f"❌ Save failed: {type(e).__name__}: {e}"


@mcp.tool()
async def track_iteration(
    plan_id: str, week: int, ship_result: str,
    learn_reflection: str, next_adjustment: str = "",
) -> str:
    """Record Ship-Learn-Next iteration result.

    Args:
        plan_id: Plan ID or name
        week: Week number
        ship_result: Deliverable description
        learn_reflection: Reflection content
        next_adjustment: Adjustment suggestions
    """
    try:
        try:
            from tracker import IterationTracker
        except ImportError:
            import importlib.util
            tracker_path = SKILL_DIR / "tracker.py"
            if not tracker_path.exists():
                return "Error: cannot load tracker module"
            spec = importlib.util.spec_from_file_location("tracker", tracker_path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            IterationTracker = module.IterationTracker

        config = get_config()
        plans_dir = Path(config.sync.context_dir) / "crafted"
        tracker = IterationTracker(plans_dir=plans_dir)
        result = tracker.track_iteration(
            plan_id=plan_id, week=week,
            ship_result=ship_result, learn_reflection=learn_reflection,
            next_adjustment=next_adjustment,
        )
        if "error" in result:
            return f"Record failed: {result['error']}"

        return f"✅ Week {week} recorded\n**SHIP**: {ship_result[:80]}...\n**LEARN**: {learn_reflection[:80]}..."
    except Exception as e:
        return f"Record failed: {type(e).__name__}: {e}"


@mcp.tool()
async def list_ship_plans() -> str:
    """List all Ship-Learn-Next plans."""
    try:
        mgr = get_manager()
        all_plans = []
        for origin in ("crafted", "found"):
            base = mgr.space_dir / origin
            if not base.exists():
                continue
            for topic_dir in base.iterdir():
                if not topic_dir.is_dir():
                    continue
                plans_dir = topic_dir / "plans"
                if plans_dir.exists():
                    for md_file in plans_dir.rglob("*.md"):
                        meta = mgr._parse_frontmatter(md_file)
                        meta["file_path"] = str(md_file)
                        meta["file_name"] = md_file.name
                        try:
                            text = md_file.read_text(encoding="utf-8")
                            for line in text.split("\n"):
                                if line.startswith("# "):
                                    meta["title"] = line[2:].strip()
                                    break
                        except Exception:
                            pass
                        all_plans.append(meta)
        items = all_plans
        if not items:
            return "No plans yet. Use `create_ship_plan` to create one."

        lines = ["## Ship-Learn-Next Plans", ""]
        for item in items:
            title = item.get("title", item.get("file_name", ""))
            lines.append(f"- **{title}** (topic: {item.get('topic', '-')}, {item.get('created', '')[:10]})")
        return "\n".join(lines)
    except Exception as e:
        return f"Failed to list: {type(e).__name__}: {e}"


@mcp.tool()
async def export_plan_to_ppt(plan_id: str, style: str = "snoopy") -> str:
    """Export a plan to PPT.

    Args:
        plan_id: Plan ID
        style: Visual style
    """
    try:
        try:
            from exporter import PlanExporter
        except ImportError:
            import importlib.util
            path = SKILL_DIR / "exporter.py"
            if not path.exists():
                return "Error: cannot load exporter module"
            spec = importlib.util.spec_from_file_location("exporter", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            PlanExporter = module.PlanExporter

        config = get_config()
        plans_dir = Path(config.sync.context_dir) / "crafted"
        exporter = PlanExporter(plans_dir=plans_dir)
        result = exporter.export_to_ppt(plan_id=plan_id, style=style)

        if "error" in result:
            return f"Export failed: {result['error']}"
        if result.get("success"):
            return f"✅ PPT exported: {result['output_file']}\nSlides: {result['slide_count']}"
        return "Export failed"
    except Exception as e:
        return f"Export failed: {type(e).__name__}: {e}"


# ══════════════════════════════════════════════════════════════
# Project Documentation
# ══════════════════════════════════════════════════════════════


@mcp.tool()
async def generate_project_doc(project_path: str) -> str:
    """Scan project directory and return raw data for AI to generate docs.

    Args:
        project_path: Absolute path to project root
    """
    try:
        project = Path(project_path).resolve()
        if not project.is_dir():
            return f"Error: directory does not exist - {project_path}"

        try:
            from scanner import ProjectScanner
        except ImportError:
            import importlib.util
            path = MVP_SKILL_DIR / "scanner.py"
            if not path.exists():
                return "Error: cannot load scanner module"
            spec = importlib.util.spec_from_file_location("scanner", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            ProjectScanner = module.ProjectScanner

        scanner = ProjectScanner()
        data = scanner.scan(project_path)

        readme_content = ""
        for name in ["README.md", "readme.md"]:
            rp = project / name
            if rp.exists():
                readme_content = rp.read_text(encoding="utf-8")[:6000]
                break

        return f"""✅ Project scanned

📦 Name: {data['project_name']}
🛠️ Tech stack: {data['tech_stack_display']}

---
⚡ Please generate project documentation, then call save_project_doc.

【Scan Data】
Project: {data['project_name']}
Description: {data['one_liner']}
Tech stack: {data['tech_stack_display']}
Directory structure:
```
{data['directory_tree']}
```
{('【README】' + chr(10) + readme_content) if readme_content else ''}
---
Metadata:
- project_name: {data['project_name']}
- project_path: {data['local_path']}
"""
    except Exception as e:
        return f"Scan failed: {type(e).__name__}: {e}"


@mcp.tool()
async def save_project_doc(project_name: str, project_path: str, content: str) -> str:
    """Save AI-generated project documentation.

    Args:
        project_name: Project name
        project_path: Project path
        content: Document content
    """
    try:
        mgr = get_manager()
        item = Item(
            title=project_name,
            content=content,
            topic="project",
            origin="crafted",
            source="mcp",
            extra={"project_path": project_path},
        )
        filepath = mgr.save_item(item)
        return f"✅ Project doc saved\n📦 Project: {project_name}\n💾 Path: {filepath}"
    except Exception as e:
        return f"❌ Save failed: {type(e).__name__}: {e}"


# ══════════════════════════════════════════════════════════════
# Worklog
# ══════════════════════════════════════════════════════════════


def _get_worklog_manager():
    try:
        from worklog_manager import WorklogManager
    except ImportError:
        import importlib.util
        path = WORKLOG_SKILL_DIR / "worklog_manager.py"
        if not path.exists():
            raise ImportError("Cannot load worklog_manager module")
        spec = importlib.util.spec_from_file_location("worklog_manager", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        WorklogManager = module.WorklogManager

    config = get_config()
    worklog_dir = Path(config.sync.context_dir) / "crafted" / "work" / "worklog"
    return WorklogManager(worklog_dir)


@mcp.tool()
async def create_worklog(content: str = "") -> str:
    """Create today's worklog.

    Args:
        content: Optional initial content
    """
    try:
        manager = _get_worklog_manager()
        msg, filepath = manager.create_worklog(content)
        return f"{msg}\n💾 File: {filepath}"
    except Exception as e:
        return f"Create failed: {type(e).__name__}: {e}"


@mcp.tool()
async def append_worklog(content: str, section: str | None = None) -> str:
    """Append content to today's worklog.

    Args:
        content: Formatted content
        section: Target section name
    """
    try:
        manager = _get_worklog_manager()
        if section:
            msg, filepath = manager.append_to_section(content, section)
        else:
            msg, filepath = manager.append_worklog(content)
        return f"{msg}\n💾 File: {filepath}" if filepath else msg
    except Exception as e:
        return f"Append failed: {type(e).__name__}: {e}"


@mcp.tool()
async def rebuild_worklog_index() -> str:
    """Rebuild worklog index."""
    try:
        manager = _get_worklog_manager()
        msg, filepath = manager.rebuild_index()
        return f"{msg}\n💾 Index: {filepath}"
    except Exception as e:
        return f"Rebuild failed: {type(e).__name__}: {e}"


# ══════════════════════════════════════════════════════════════
# Prompt Management
# ══════════════════════════════════════════════════════════════


@mcp.tool()
async def manage_prompt(
    action: str,
    category: str | None = None,
    name: str | None = None,
    content: str | None = None,
    new_category: str | None = None,
    new_name: str | None = None,
) -> str:
    """Manage the Prompt library.

    Args:
        action: list | get | add | update | delete | move | list_categories | add_category
        category: Category directory name
        name: Prompt filename (without .md)
        content: Prompt content
        new_category: Target category
        new_name: New name
    """
    try:
        config = get_config()
        prompts_dir = Path(config.sync.context_dir) / "crafted" / "prompts"
        prompts_dir.mkdir(parents=True, exist_ok=True)

        if action == "list":
            categories = sorted(
                [d for d in prompts_dir.iterdir() if d.is_dir() and not d.name.startswith(".")],
                key=lambda d: d.name,
            )
            if not categories:
                return "📂 Prompt library is empty."

            lines = ["## Prompt Library", ""]
            total = 0
            for cat_dir in categories:
                files = sorted(cat_dir.glob("*.md"))
                total += len(files)
                lines.append(f"### 📁 {cat_dir.name} ({len(files)})")
                for f in files:
                    lines.append(f"- {f.stem}")
                lines.append("")
            lines.insert(1, f"{len(categories)} categories, {total} prompts\n")
            return "\n".join(lines)

        elif action == "list_categories":
            categories = sorted(
                [d for d in prompts_dir.iterdir() if d.is_dir() and not d.name.startswith(".")],
            )
            if not categories:
                return "📂 No categories yet."
            lines = ["## Prompt Categories", "", "| Category | Count |", "|----------|-------|"]
            for d in categories:
                lines.append(f"| {d.name} | {len(list(d.glob('*.md')))} |")
            return "\n".join(lines)

        elif action == "add_category":
            if not new_category:
                return "❌ Need new_category"
            if not all(c.isascii() for c in new_category):
                return "❌ Category name must be English kebab-case"
            cat_dir = prompts_dir / new_category
            if cat_dir.exists():
                return f"❌ Category '{new_category}' already exists"
            cat_dir.mkdir(parents=True, exist_ok=True)
            return f"✅ Category '{new_category}' created"

        elif action == "get":
            if not category or not name:
                return "❌ Need category and name"
            filepath = prompts_dir / category / f"{name}.md"
            if not filepath.exists():
                cat_dir = prompts_dir / category
                if not cat_dir.exists():
                    return f"❌ Category '{category}' not found"
                matches = [f for f in cat_dir.glob("*.md") if name.lower() in f.stem.lower()]
                if matches:
                    filepath = matches[0]
                else:
                    return f"❌ '{name}' not found"
            return f"## {filepath.stem}\n**Category**: {category}\n\n---\n\n{filepath.read_text(encoding='utf-8')}"

        elif action == "add":
            if not category or not name or not content:
                return "❌ Need category, name, content"
            if not all(c.isascii() for c in category):
                return "❌ Category name must be English kebab-case"
            cat_dir = prompts_dir / category
            cat_dir.mkdir(parents=True, exist_ok=True)
            filepath = cat_dir / f"{name}.md"
            if filepath.exists():
                return f"❌ '{name}' already exists, use update"
            filepath.write_text(content, encoding="utf-8")

            mgr = get_manager()
            mgr.ensure_topic("prompts", "Prompt Library", "Curated prompt collection")
            mgr._increment_count("prompts")

            return f"✅ Prompt added: {category}/{name}"

        elif action == "update":
            if not category or not name or not content:
                return "❌ Need category, name, content"
            filepath = prompts_dir / category / f"{name}.md"
            if not filepath.exists():
                return f"❌ '{name}' not found"
            filepath.write_text(content, encoding="utf-8")
            return f"✅ Prompt updated: {category}/{name}"

        elif action == "delete":
            if not category or not name:
                return "❌ Need category and name"
            filepath = prompts_dir / category / f"{name}.md"
            if not filepath.exists():
                return f"❌ '{name}' not found"
            filepath.unlink()
            return f"✅ Prompt deleted: {category}/{name}"

        elif action == "move":
            if not category or not name or not new_category:
                return "❌ Need category, name, new_category"
            if not all(c.isascii() for c in new_category):
                return "❌ Target category must be English"
            src = prompts_dir / category / f"{name}.md"
            if not src.exists():
                return f"❌ '{name}' not found"
            dest_dir = prompts_dir / new_category
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest_name = new_name or name
            dest = dest_dir / f"{dest_name}.md"
            if dest.exists():
                return f"❌ Target already exists: {new_category}/{dest_name}"
            src.rename(dest)
            return f"✅ Moved: {category}/{name} → {new_category}/{dest_name}"

        else:
            return f"❌ Unknown action: {action}"
    except Exception as e:
        return f"Operation failed: {type(e).__name__}: {e}"


# ══════════════════════════════════════════════════════════════
# Entry Point
# ══════════════════════════════════════════════════════════════

def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
