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
class FeishuConfig:
    """飞书配置."""

    app_id: str = ""
    app_secret: str = ""
    user_access_token: str = ""
    refresh_token: str = ""
    token_expire_at: int = 0

    @property
    def enabled(self) -> bool:
        return bool(self.app_id and self.app_secret)


@dataclass
class ToolsConfig:
    """外部工具配置."""

    mkd2pic_root: str = ""       # mkd2pic 工程根目录
    artifacts_root: str = ""     # my-artifacts 工程根目录
    noteclear_url: str = ""      # NoteClear API（如 http://localhost:8000）
    ffmpeg_path: str = "ffmpeg"  # ffmpeg 路径
    lark_cli_path: str = "lark-cli"  # lark-cli 可执行文件路径
    lark_user_id: str = ""           # 飞书用户 open_id（推送消息用）
    lark_radar_chat_id: str = ""     # 战略雷达飞书群聊 chat_id
    last30days_root: str = ""        # last30days-skill 工程根目录
    claude_cli_path: str = "claude"  # claude CLI 可执行文件路径

    @property
    def mkd2pic_enabled(self) -> bool:
        return bool(self.mkd2pic_root)

    @property
    def artifacts_enabled(self) -> bool:
        return bool(self.artifacts_root)

    @property
    def noteclear_enabled(self) -> bool:
        return bool(self.noteclear_url)

    @property
    def lark_cli_enabled(self) -> bool:
        return bool(self.lark_user_id)

    @property
    def last30days_enabled(self) -> bool:
        return bool(self.last30days_root)


@dataclass
class Config:
    """主配置类."""

    context: ContextConfig = field(default_factory=ContextConfig)
    sync: SyncConfig = field(default_factory=SyncConfig)
    feishu: FeishuConfig = field(default_factory=FeishuConfig)
    tools: ToolsConfig = field(default_factory=ToolsConfig)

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

        # 解析飞书配置
        feishu_data = data.get("feishu", {})
        feishu = FeishuConfig(
            app_id=feishu_data.get("app_id", ""),
            app_secret=feishu_data.get("app_secret", ""),
            user_access_token=feishu_data.get("user_access_token", ""),
            refresh_token=feishu_data.get("refresh_token", ""),
            token_expire_at=feishu_data.get("token_expire_at", 0),
        )

        # 解析 Tools 配置
        tools_data = data.get("tools", {})
        mkd2pic_root = tools_data.get("mkd2pic_root", "")
        artifacts_root = tools_data.get("artifacts_root", "")
        noteclear_url = tools_data.get("noteclear_url", "")
        ffmpeg_path = tools_data.get("ffmpeg_path", "ffmpeg")
        lark_cli_path = tools_data.get("lark_cli_path", "lark-cli")
        lark_user_id = tools_data.get("lark_user_id", "")
        lark_radar_chat_id = tools_data.get("lark_radar_chat_id", "")
        last30days_root = tools_data.get("last30days_root", "")
        claude_cli_path = tools_data.get("claude_cli_path", "claude")

        # 非空相对路径自动转绝对路径
        if mkd2pic_root and not Path(mkd2pic_root).is_absolute():
            mkd2pic_root = str((project_root / mkd2pic_root).resolve())
        if artifacts_root and not Path(artifacts_root).is_absolute():
            artifacts_root = str((project_root / artifacts_root).resolve())
        if last30days_root and not Path(last30days_root).is_absolute():
            last30days_root = str((project_root / last30days_root).resolve())

        tools = ToolsConfig(
            mkd2pic_root=mkd2pic_root,
            artifacts_root=artifacts_root,
            noteclear_url=noteclear_url,
            ffmpeg_path=ffmpeg_path,
            lark_cli_path=lark_cli_path,
            lark_user_id=lark_user_id,
            lark_radar_chat_id=lark_radar_chat_id,
            last30days_root=last30days_root,
            claude_cli_path=claude_cli_path,
        )

        return cls(context=context, sync=sync, feishu=feishu, tools=tools)



def find_config_file() -> Path | None:
    # 基于源码推算项目根目录（settings.py → config/ → ts/ → src/ → thirdspace/）
    project_root = Path(__file__).resolve().parent.parent.parent.parent
    candidates = [
        Path("config.yaml"),                          # cwd 下
        Path("config.local.yaml"),                    # cwd 下
        project_root / "config.yaml",                 # 项目根目录
        project_root / "config.local.yaml",           # 项目根目录
        Path.home() / ".thirdspace" / "config.yaml",  # 全局
    ]
    # TS_CONFIG 环境变量：仅在非空时加入候选
    ts_config = os.environ.get("TS_CONFIG", "")
    if ts_config:
        candidates.append(Path(ts_config))

    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _deep_merge(base: dict, override: dict) -> dict:
    """递归合并两个 dict，override 的值覆盖 base。"""
    result = dict(base)
    for key, val in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(val, dict):
            result[key] = _deep_merge(result[key], val)
        else:
            result[key] = val
    return result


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
        data = yaml.safe_load(f) or {}

    # 自动合并同目录下的 config.local.yaml（优先级更高）
    local_file = config_file.parent / "config.local.yaml"
    if local_file.exists() and local_file != config_file:
        with open(local_file, "r", encoding="utf-8") as f:
            local_data = yaml.safe_load(f) or {}
        data = _deep_merge(data, local_data)

    return Config.from_dict(data)
