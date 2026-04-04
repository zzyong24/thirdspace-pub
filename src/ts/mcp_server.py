"""ThirdSpace MCP Server v2 - 统一架构.

核心理念：
- 一切皆 Item，Topic 是唯一分类轴
- ItemManager 是唯一的数据操作入口
- MCP 工具只做 IO，智能部分交给 AI
- 所有内容资产统一 Frontmatter、统一路径、统一检索

工具定义已拆分到 ts/tools/ 目录下的各模块文件中。
"""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from ts.config import Config, load_config
from ts.items.manager import ItemManager

# 创建 MCP Server
mcp = FastMCP("thirdspace")

# 全局缓存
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
        # 将 config 中的核心 topic 同步到 topics.json
        for key, tc in config.context.get_all_topics().items():
            _item_manager.ensure_topic(key, tc.name, tc.description)
    return _item_manager


# Register all tool modules
from ts.tools import register_all
register_all(mcp, get_config, get_manager)


# ══════════════════════════════════════════════════════════════
# 入口
# ══════════════════════════════════════════════════════════════

def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
