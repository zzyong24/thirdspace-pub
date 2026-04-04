#!/usr/bin/env python3
"""
init_vault.py — ThirdSpace Vault 初始化脚本

在指定目录下创建 ThirdSpace 所需的 Vault 目录结构和基础文件。
不包含任何私人数据，所有内容均为空白模板。

用法：
  python3 scripts/init_vault.py                    # 在当前目录的 vault/ 下初始化
  python3 scripts/init_vault.py ~/my-vault         # 在指定目录初始化
  python3 scripts/init_vault.py ~/my-vault --force  # 覆盖已有文件
"""

import json
import sys
from datetime import datetime
from pathlib import Path

# ===== Vault 目录结构 =====
DIRS = [
    "flux/intake/assets/images",
    "space/crafted/prompts",
    "space/crafted/work/worklog",
    "space/crafted/lifeos/events",
    "space/crafted/reflections",
    "space/crafted/reviews",
    "space/crafted/writing",
    "space/crafted/project",
    "space/found",
    "ai-context",
]

# ===== topics.json 初始模板 =====
TOPICS_TEMPLATE = {
    "reading": {
        "key": "reading",
        "name": "阅读学习",
        "description": "读书笔记、知识卡片、学习复盘",
        "keywords": ["阅读", "读书", "知识", "学习"],
        "content_count": 0,
        "created": "",
        "updated": "",
    },
    "ai": {
        "key": "ai",
        "name": "AI 相关",
        "description": "AI 产品、技术思考、工具使用",
        "keywords": ["AI", "大模型", "Claude", "prompt"],
        "content_count": 0,
        "created": "",
        "updated": "",
    },
    "writing": {
        "key": "writing",
        "name": "写作创作",
        "description": "文章、口播稿、创作复盘",
        "keywords": ["写作", "文章", "创作", "口播"],
        "content_count": 0,
        "created": "",
        "updated": "",
    },
    "work": {
        "key": "work",
        "name": "工作记录",
        "description": "工作日志、周报、项目复盘",
        "keywords": ["工作", "日报", "周报", "复盘"],
        "content_count": 0,
        "created": "",
        "updated": "",
    },
    "reflection": {
        "key": "reflection",
        "name": "反思成长",
        "description": "深度反思、闭环记录、行动验证",
        "keywords": ["反思", "成长", "行动", "复盘"],
        "content_count": 0,
        "created": "",
        "updated": "",
    },
}

# ===== ai-context/profile.md 空白模板 =====
PROFILE_TEMPLATE = """---
type: "note"
topic: "ai"
created: "{now}"
modified: "{now}"
tags: ["ai", "note", "crafted"]
origin: "crafted"
source: "mcp"
status: "active"
---

# AI 上下文 — 用户画像

> 本文件由 ThirdSpace MCP 维护，作为 AI 对话时的背景上下文。
> 请在此描述你自己：身份、工作、兴趣、当前聚焦方向。

## 关于我

（在此填写你的基本信息）

## 当前聚焦

（在此填写你现在最关注的方向）

## 偏好设置

- 回复风格：直白、结构化
- 语言：中文
"""

# ===== vault-map.md 空白模板 =====
VAULT_MAP_TEMPLATE = """---
type: "note"
topic: "ai"
created: "{now}"
modified: "{now}"
tags: ["ai", "note", "crafted"]
origin: "crafted"
source: "mcp"
status: "active"
---

# Vault 地图

> 本文件记录 Vault 的内容分布，由 `update_ai_context` 工具自动维护。

## 主题统计

（运行 `update_ai_context` 后自动填充）

## 目录结构

```
vault/
├── flux/           # 原始数据流（不进 Git）
│   ├── topics.json # 主题注册表
│   └── intake/     # 网页抓取原文
├── space/          # 知识空间（进 Git）
│   ├── crafted/    # 原创内容
│   └── found/      # 收集内容
└── ai-context/     # AI 上下文索引
```
"""

# ===== .gitignore =====
GITIGNORE = """# 原始数据（可能含隐私，不进 Git）
flux/intake/
flux/intake/assets/

# 保留 topics.json（主题注册表需要版本控制）
!flux/topics.json

# 系统文件
.DS_Store
Thumbs.db
*.log

# Obsidian 缓存
.obsidian/workspace.json
.obsidian/workspace-mobile.json
"""


def init_vault(vault_path: Path, force: bool = False) -> None:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    print(f"🚀 初始化 ThirdSpace Vault: {vault_path}")

    # 1. 创建目录结构
    for d in DIRS:
        target = vault_path / d
        target.mkdir(parents=True, exist_ok=True)
        # 确保 git 能追踪空目录
        gitkeep = target / ".gitkeep"
        if not gitkeep.exists():
            gitkeep.touch()
    print(f"  ✅ 目录结构已创建（{len(DIRS)} 个目录）")

    # 2. 创建 topics.json
    topics_path = vault_path / "flux" / "topics.json"
    if not topics_path.exists() or force:
        for topic in TOPICS_TEMPLATE.values():
            topic["created"] = now
            topic["updated"] = now
        topics_path.parent.mkdir(parents=True, exist_ok=True)
        topics_path.write_text(json.dumps(TOPICS_TEMPLATE, ensure_ascii=False, indent=2))
        print("  ✅ flux/topics.json 已创建（5 个预设主题）")
    else:
        print("  ⏭️  flux/topics.json 已存在，跳过")

    # 3. 创建 ai-context/profile.md
    profile_path = vault_path / "ai-context" / "profile.md"
    if not profile_path.exists() or force:
        profile_path.write_text(PROFILE_TEMPLATE.format(now=now))
        print("  ✅ ai-context/profile.md 已创建")
    else:
        print("  ⏭️  ai-context/profile.md 已存在，跳过")

    # 4. 创建 ai-context/vault-map.md
    map_path = vault_path / "ai-context" / "vault-map.md"
    if not map_path.exists() or force:
        map_path.write_text(VAULT_MAP_TEMPLATE.format(now=now))
        print("  ✅ ai-context/vault-map.md 已创建")
    else:
        print("  ⏭️  ai-context/vault-map.md 已存在，跳过")

    # 5. 创建 .gitignore
    gi_path = vault_path / ".gitignore"
    if not gi_path.exists() or force:
        gi_path.write_text(GITIGNORE)
        print("  ✅ .gitignore 已创建")
    else:
        print("  ⏭️  .gitignore 已存在，跳过")

    # 6. 创建 README.md
    readme_path = vault_path / "README.md"
    if not readme_path.exists() or force:
        readme_path.write_text(f"""# My ThirdSpace Vault

> 使用 [ThirdSpace MCP](https://github.com/zzyong24/thirdspace-pub) 管理的个人知识库。

## 目录结构

| 路径 | 说明 |
|------|------|
| `flux/topics.json` | 主题注册表 |
| `flux/intake/` | 网页抓取原文（不进 Git） |
| `space/crafted/` | 原创内容（笔记、文章、日志等） |
| `space/found/` | 收集内容（知识卡片） |
| `ai-context/` | AI 上下文索引 |

初始化时间：{now}
""")
        print("  ✅ README.md 已创建")

    print(f"\n🎉 Vault 初始化完成！")
    print(f"\n下一步：")
    print(f"  1. 编辑 ai-context/profile.md，填写你的个人信息")
    print(f"  2. 在 config.yaml 中配置 vault_path 为: {vault_path}")
    print(f"  3. 启动 ThirdSpace MCP Server，运行 list_topics 验证")


if __name__ == "__main__":
    args = sys.argv[1:]
    force = "--force" in args
    args = [a for a in args if a != "--force"]

    if args:
        vault_path = Path(args[0]).expanduser().resolve()
    else:
        vault_path = Path.cwd() / "vault"

    if vault_path.exists() and any(vault_path.iterdir()) and not force:
        print(f"⚠️  目录已存在且非空: {vault_path}")
        print("   使用 --force 覆盖已有文件，或指定一个新目录")
        sys.exit(1)

    init_vault(vault_path, force=force)
