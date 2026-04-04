"""ThirdSpace MCP 工具模块注册."""

from __future__ import annotations

import json
from datetime import datetime
from functools import wraps
from pathlib import Path

USAGE_FILE = Path.home() / ".local/share/thirdspace/tool_usage.json"


def _record_usage(tool_name: str) -> None:
    """Record a tool invocation to usage file."""
    USAGE_FILE.parent.mkdir(parents=True, exist_ok=True)
    today = datetime.now().strftime("%Y-%m-%d")

    data: dict = {}
    if USAGE_FILE.exists():
        try:
            data = json.loads(USAGE_FILE.read_text())
        except Exception:
            pass

    if today not in data:
        data[today] = {}
    data[today][tool_name] = data[today].get(tool_name, 0) + 1

    USAGE_FILE.write_text(json.dumps(data, indent=2))


def _wrap_tools_with_counter(mcp) -> None:
    """Wrap all registered tool handlers with usage counter.

    FastMCP stores tools in mcp._tool_manager._tools as a dict[str, Tool].
    Each Tool has an `fn` attribute (the original callable) and a `run` method.
    We monkey-patch the `fn` to record usage before calling the original.
    """
    tools = mcp._tool_manager._tools
    for tool_name, tool in tools.items():
        original_fn = tool.fn

        if getattr(original_fn, "_usage_wrapped", False):
            continue

        @wraps(original_fn)
        async def _wrapped(*args, _orig=original_fn, _name=tool_name, **kwargs):
            try:
                _record_usage(_name)
            except Exception:
                pass  # never let counting break actual tool
            return await _orig(*args, **kwargs)

        _wrapped._usage_wrapped = True  # type: ignore[attr-defined]
        tool.fn = _wrapped


def register_all(mcp, get_config, get_manager) -> None:
    """Import and register all tool modules."""
    # Wire up lazy references for helpers that need get_config
    from ts.tools._lazy import set_funcs
    set_funcs(get_config, get_manager)

    from ts.tools import (
        infrastructure,
        knowledge,
        learning,
        ship_learn,
        project,
        worklog,
        prompts_mgmt,
        reflection,
        actions,
        lifeos,
        review,
        article,
        creation,
        voiceover,
        video_analyzer,
        feishu_doc,
        ai_context,
        mkd2pic,
        roles,
        video_gen,
        lark,
        research,
        autopilot,
    )

    for mod in (
        infrastructure,
        knowledge,
        learning,
        ship_learn,
        project,
        worklog,
        prompts_mgmt,
        reflection,
        actions,
        lifeos,
        review,
        article,
        creation,
        voiceover,
        video_analyzer,
        feishu_doc,
        ai_context,
        mkd2pic,
        roles,
        video_gen,
        lark,
        research,
        autopilot,
    ):
        mod.register(mcp, get_config, get_manager)

    # Add usage tracking to all registered tools
    _wrap_tools_with_counter(mcp)
