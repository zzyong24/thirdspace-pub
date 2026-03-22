# ThirdSpace

> AI-native personal knowledge management via MCP (Model Context Protocol)

ThirdSpace is a personal knowledge management system built on the MCP protocol. It turns your AI assistant into a knowledge partner — collecting, organizing, and helping you act on what you learn.

## ✨ Core Philosophy

**Tool does IO, AI does Intelligence.**

Every MCP tool follows the `Tool → AI → Tool` pattern:
1. **Tool A** (IO): Fetch / read / scan raw data → return to AI
2. **AI** (LLM): Read data → understand, analyze, generate
3. **Tool B** (IO): Receive AI output → save / write / persist

This means the system gets smarter as AI models improve — no hardcoded templates, no rigid logic.

## 🛠️ Features

| Category | Tools | Description |
|----------|-------|-------------|
| **Topic Management** | 5 tools | Create, query, search, and organize topics |
| **Notes** | 1 tool | Quick note capture to any topic |
| **Knowledge Cards** | 2 tools | Collect web content → AI generates summary, key points, thinking questions → save as Obsidian-compatible card |
| **Worklog** | 3 tools | Daily work journal with smart section append and index |
| **Prompt Library** | 1 tool | CRUD for organized prompt templates |
| **Ship-Learn-Next** | 5 tools | Knowledge → practice iteration plans with tracking and PPT export |
| **Project Docs** | 2 tools | Scan any project directory → AI generates documentation |

**Total: 19 MCP tools** — all Obsidian-compatible, all data stored as Markdown.

## 🚀 Quick Start

### 1. Install

```bash
git clone https://github.com/zyongzhu/thirdspace.git
cd thirdspace
pip install -e .
```

### 2. Configure

```bash
cp config.example.yaml config.yaml
# Edit config.yaml — set your vault paths
```

The config defines:
- **Topics**: Pre-defined knowledge categories (reading, work, ideas, ai, etc.)
- **Sync paths**: Where your Markdown vault lives

### 3. Connect to your AI assistant

Add to your MCP client config (e.g., Claude Desktop, CodeBuddy, etc.):

```json
{
  "mcpServers": {
    "thirdspace": {
      "command": "python",
      "args": ["-m", "ts"],
      "cwd": "/path/to/thirdspace"
    }
  }
}
```

### 4. Start using

Talk to your AI assistant naturally:

- *"Collect this article: https://..."* → fetches, extracts, AI generates knowledge card
- *"Add a note about X to my reading topic"* → saves note
- *"Create a learning plan for AI topic"* → Ship-Learn-Next plan
- *"Generate docs for /path/to/my/project"* → project documentation
- *"Create today's worklog"* → daily journal

## 📁 Data Structure

All data is stored as plain Markdown files in an Obsidian-compatible vault:

```
vault/
├── space/                    # Your Obsidian vault
│   ├── crafted/              # Original content (notes, plans, worklogs)
│   │   ├── {topic}/          # Organized by topic
│   │   ├── work/worklog/     # Work journals
│   │   └── prompts/          # Prompt library
│   └── found/                # Collected content (knowledge cards)
│       └── {topic}/{source}/ # By topic and source type
└── flux/                     # Raw data (git-ignored)
    ├── topics.json           # Topic registry
    └── intake/               # Raw fetched content
```

### Unified Frontmatter

Every file has consistent YAML frontmatter:

```yaml
---
type: "card"
topic: "reading"
created: "2026-03-22 14:30:00"
modified: "2026-03-22 14:30:00"
tags: ["reading", "card", "found"]
origin: "found"
source: "wechat"
status: "active"
---
```

## 🏗️ Architecture

```
thirdspace/
├── src/ts/
│   ├── mcp_server.py          # MCP Server — all tools registered here
│   ├── config/settings.py     # Config loader (YAML → dataclasses)
│   ├── items/manager.py       # ItemManager — unified data layer
│   └── extractors/            # Web content extractors
│       ├── web.py             # Generic (trafilatura + bs4)
│       └── sites/             # Site-specific (WeChat, Zhihu)
└── skills/
    ├── worklog/               # Worklog manager
    ├── ship-learn-next/       # Learning plan engine
    └── mvp-project/           # Project scanner
```

### Key Design Decisions

- **ItemManager** is the single data access layer — all reads/writes go through it
- **Topics** auto-create on first use — no need to pre-configure everything
- **Extractors** are pluggable — add your own for any website
- **Skills** are independent modules — each has its own scripts/ directory

## 🔌 Extending

### Add a custom extractor

```python
from ts.extractors.base import BaseExtractor
from ts.extractors.models import ExtractedContent

class MyExtractor(BaseExtractor):
    name = "mysite"
    supported_domains = ["mysite.com"]

    async def extract(self, url: str, html: str) -> ExtractedContent:
        # Your extraction logic here
        ...
```

### Add a custom skill

1. Create `skills/my-skill/scripts/my_engine.py`
2. Create `skills/my-skill/SKILL.md` (documentation)
3. Register tools in `mcp_server.py`

## 📋 Tool Reference

### Topic Management

| Tool | Description |
|------|-------------|
| `list_topics` | List all topics with statistics |
| `manage_topic` | CRUD operations + merge suggestions + recount |
| `get_context` | Content overview for a topic |
| `query_context` | Full-text search across topics |
| `search_recent` | Find content from last N days |

### Knowledge Collection

| Tool | Description |
|------|-------------|
| `add_note` | Quick note to any topic |
| `collect_content` | Fetch web page → extract body (IO) |
| `save_knowledge_card` | Save AI-generated knowledge card (IO) |

### Ship-Learn-Next

| Tool | Description |
|------|-------------|
| `create_ship_plan` | Read knowledge materials (IO) |
| `save_ship_plan` | Save AI-generated plan (IO) |
| `track_iteration` | Record weekly iteration results |
| `list_ship_plans` | List all plans |
| `export_plan_to_ppt` | Export plan to PowerPoint |

### Worklog

| Tool | Description |
|------|-------------|
| `create_worklog` | Create today's journal |
| `append_worklog` | Append content to journal |
| `rebuild_worklog_index` | Rebuild journal index |

### Prompt Library

| Tool | Description |
|------|-------------|
| `manage_prompt` | Full CRUD for prompts with categories |

### Project Documentation

| Tool | Description |
|------|-------------|
| `generate_project_doc` | Scan project structure (IO) |
| `save_project_doc` | Save AI-generated docs (IO) |

## 🤝 Contributing

Contributions welcome! Areas where help is appreciated:

- **New extractors** for popular websites
- **New skills** for common workflows
- **Documentation** improvements
- **Bug fixes** and edge case handling

## 📄 License

MIT — see [LICENSE](LICENSE)

## 🙏 Acknowledgments

Built with:
- [MCP](https://modelcontextprotocol.io/) — Model Context Protocol by Anthropic
- [trafilatura](https://github.com/adbar/trafilatura) — Web content extraction
- [Obsidian](https://obsidian.md/) — Where your knowledge lives
