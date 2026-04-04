"""Lazy reference holder for get_config / get_manager.

Populated by __init__.register_all() to break circular imports between
_helpers.py (which needs get_config for feishu) and the main server.
"""

from __future__ import annotations
from typing import Callable

_get_config: Callable | None = None
_get_manager: Callable | None = None


def set_funcs(get_config: Callable, get_manager: Callable) -> None:
    global _get_config, _get_manager
    _get_config = get_config
    _get_manager = get_manager


def get_config_func() -> Callable:
    assert _get_config is not None, "register_all() not called yet"
    return _get_config
