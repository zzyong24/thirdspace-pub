"""Prompt loader for ThirdSpace.

查找顺序:
1. skills/{skill}/prompts/{name}.md
2. vault prompts 目录 (可选 fallback)

支持:
- {{variable}} 模板变量替换
- LRU 缓存 + .prompt-invalidate 信号文件清除缓存
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Optional

SKILLS_BASE = Path(__file__).parent.parent.parent / "skills"
_INVALIDATE_FILE = SKILLS_BASE / ".prompt-invalidate"
_last_invalidate_mtime: float = 0.0


def _check_cache_invalidation() -> bool:
    """Check if .prompt-invalidate file has been touched since last check."""
    global _last_invalidate_mtime
    if _INVALIDATE_FILE.exists():
        mtime = _INVALIDATE_FILE.stat().st_mtime
        if mtime > _last_invalidate_mtime:
            _last_invalidate_mtime = mtime
            return True
    return False


@lru_cache(maxsize=128)
def _load_raw(file_path: str) -> str:
    """Load raw prompt content from file (cached)."""
    return Path(file_path).read_text(encoding="utf-8")


def load_prompt(
    name: str,
    skill: str = "",
    vault_prompts_dir: Optional[str] = None,
    variables: Optional[dict[str, str]] = None,
) -> str:
    """Load a prompt template by name.

    Args:
        name: Prompt file name (without .md extension)
        skill: Skill directory name (e.g. "knowledge", "article")
        vault_prompts_dir: Optional vault prompts directory as fallback
        variables: Template variables to replace {{key}} patterns

    Returns:
        Rendered prompt string

    Raises:
        FileNotFoundError: If prompt file not found in any location
    """
    # Invalidate cache if signal file was touched
    if _check_cache_invalidation():
        _load_raw.cache_clear()

    # Search order: skill prompts dir → vault prompts dir
    candidates: list[Path] = []

    if skill:
        candidates.append(SKILLS_BASE / skill / "prompts" / f"{name}.md")

    if vault_prompts_dir:
        candidates.append(Path(vault_prompts_dir) / f"{name}.md")

    # Also try without .md for exact filename match
    if skill:
        candidates.append(SKILLS_BASE / skill / "prompts" / name)

    for candidate in candidates:
        if candidate.exists():
            content = _load_raw(str(candidate))
            # Apply template variables
            if variables:
                for key, value in variables.items():
                    content = content.replace(f"{{{{{key}}}}}", str(value))
            return content

    searched = [str(c) for c in candidates]
    raise FileNotFoundError(
        f"Prompt '{name}' not found. Searched:\n" + "\n".join(f"  - {s}" for s in searched)
    )


def invalidate_cache() -> None:
    """Touch the invalidation file to clear all prompt caches."""
    _INVALIDATE_FILE.touch()
    _load_raw.cache_clear()


def list_prompts(skill: str) -> list[str]:
    """List all available prompt names for a skill."""
    prompts_dir = SKILLS_BASE / skill / "prompts"
    if not prompts_dir.exists():
        return []
    return [f.stem for f in prompts_dir.glob("*.md")]
