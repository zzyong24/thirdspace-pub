"""配置管理模块（v2 - 移除飞书依赖，精简配置）."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class TopicConfig:
    """主题配置."""

    name: str = ""
    description: str = ""
    keywords: list[str] = field(default_factory=list)


@dataclass
class ContextConfig:
    """Context 配置."""

    core_topics: dict[str, TopicConfig] = field(default_factory=dict)
    custom_topics: dict[str, TopicConfig] = field(default_factory=dict)

    def get_all_topics(self) -> dict[str, TopicConfig]:
        return {**self.core_topics, **self.custom_topics}


@dataclass
class SyncConfig:
    """同步配置."""

    raw_dir: str = "../vault/flux"
    context_dir: str = "../vault/space"


@dataclass
class Config:
    """主配置类."""

    context: ContextConfig = field(default_factory=ContextConfig)
    sync: SyncConfig = field(default_factory=SyncConfig)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Config:
        # 解析 Context 配置
        context_data = data.get("context", {})
        core_topics = {}
        for k, v in context_data.get("core_topics", {}).items():
            if v is None:
                v = {}
            core_topics[k] = TopicConfig(
                name=v.get("name", ""),
                description=v.get("description", ""),
                keywords=v.get("keywords", []),
            )
        custom_topics = {
            k: TopicConfig(
                name=(v or {}).get("name", ""),
                description=(v or {}).get("description", ""),
                keywords=(v or {}).get("keywords", []),
            )
            for k, v in context_data.get("custom_topics", {}).items()
        }
        context = ContextConfig(core_topics=core_topics, custom_topics=custom_topics)

        # 解析同步配置
        sync_data = data.get("sync", {})
        raw_dir = sync_data.get("raw_dir", "../vault/flux")
        context_dir = sync_data.get("context_dir", "../vault/space")

        # 将相对路径转为基于工程根目录的绝对路径
        project_root = Path(__file__).parent.parent.parent.parent
        if not Path(raw_dir).is_absolute():
            raw_dir = str((project_root / raw_dir).resolve())
        if not Path(context_dir).is_absolute():
            context_dir = str((project_root / context_dir).resolve())

        sync = SyncConfig(raw_dir=raw_dir, context_dir=context_dir)
        return cls(context=context, sync=sync)


def find_config_file() -> Path | None:
    candidates = [
        Path("config.yaml"),
        Path("config.local.yaml"),
        Path.home() / ".thirdspace" / "config.yaml",
        Path(os.environ.get("TS_CONFIG", "")),
    ]
    for candidate in candidates:
        if candidate and candidate.exists():
            return candidate
    return None


def load_config(config_path: Path | str | None = None) -> Config:
    if config_path:
        config_file = Path(config_path)
    else:
        config_file = find_config_file()

    if not config_file or not config_file.exists():
        raise FileNotFoundError(
            "未找到配置文件。请复制 config.example.yaml 为 config.yaml 并填入配置。"
        )

    with open(config_file, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    return Config.from_dict(data)
