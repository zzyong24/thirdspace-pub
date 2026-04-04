#!/usr/bin/env python3
"""mkd2pic CLI — Markdown → 精美图片.

Usage:
  python3 scripts/mkd2pic_cli.py export --file article.md --format xhs
  python3 scripts/mkd2pic_cli.py export --content "# Title\\n\\nContent..." --format pyq
  python3 scripts/mkd2pic_cli.py export --file article.md --cover-title "标题" --mode multi
  python3 scripts/mkd2pic_cli.py config                    # 查看当前配置
  python3 scripts/mkd2pic_cli.py config --set '{"output":{"default_dir":"~/Desktop"}}'
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

# 将 mkd2pic exporter 所在目录加入 sys.path
_SCRIPT_DIR = Path(__file__).resolve().parent
_EXPORTER_DIR = _SCRIPT_DIR.parent / "skills" / "mkd2pic" / "scripts"
if str(_EXPORTER_DIR) not in sys.path:
    sys.path.insert(0, str(_EXPORTER_DIR))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mkd2pic_cli",
        description="mkd2pic CLI — Markdown → 精美图片",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # ── export ──────────────────────────────────────────────
    p_export = sub.add_parser("export", help="将 Markdown 导出为图片")
    source = p_export.add_mutually_exclusive_group(required=True)
    source.add_argument("--file", "-f", dest="file", metavar="PATH", help="Markdown 文件路径")
    source.add_argument("--content", "-c", dest="content", metavar="TEXT", help="Markdown 文本内容")
    p_export.add_argument(
        "--format",
        dest="export_format",
        choices=["xhs", "pyq", "free"],
        default="xhs",
        help="导出比例 (default: xhs)",
    )
    p_export.add_argument(
        "--mode",
        choices=["multi", "single", "pdf"],
        default="multi",
        help="导出模式 (default: multi)",
    )
    p_export.add_argument("--cover-title", dest="cover_title", metavar="TEXT", help="封面主标题")
    p_export.add_argument("--cover-subtitle", dest="cover_subtitle", metavar="TEXT", help="封面副标题")
    p_export.add_argument("--output-dir", "-o", dest="output_dir", metavar="PATH", help="输出目录")

    # ── config ──────────────────────────────────────────────
    p_config = sub.add_parser("config", help="查看或更新 mkd2pic 样式配置")
    p_config.add_argument(
        "--set",
        dest="set_json",
        metavar="JSON",
        help="JSON 字符串，深度合并到配置文件",
    )

    return parser


async def cmd_export(args: argparse.Namespace) -> None:
    from exporter import Mkd2picExporter

    exporter = Mkd2picExporter()
    files = await exporter.export(
        content=args.content,
        file_path=args.file,
        mode=args.mode,
        cover_title=args.cover_title,
        cover_subtitle=args.cover_subtitle,
        export_format=args.export_format,
        output_dir=args.output_dir,
    )
    if not files:
        print("⚠️  导出完成，但未找到输出文件", file=sys.stderr)
        sys.exit(1)
    print(f"✅ 导出成功！共 {len(files)} 个文件\n")
    for f in files:
        print(f)


def cmd_config(args: argparse.Namespace) -> None:
    from exporter import load_mcp_config, save_mcp_config, _config_file, _resolve_mkd2pic_root

    root = _resolve_mkd2pic_root()
    config_path = _config_file(root)

    if args.set_json:
        try:
            updates = json.loads(args.set_json)
        except json.JSONDecodeError as e:
            print(f"❌ JSON 解析失败: {e}", file=sys.stderr)
            sys.exit(1)
        if not isinstance(updates, dict):
            print("❌ --set 必须是 JSON 对象", file=sys.stderr)
            sys.exit(1)
        save_mcp_config(updates)
        print(f"✅ 配置已保存 → {config_path}")
        return

    # 展示当前配置
    cfg = load_mcp_config()
    if not cfg:
        print(f"⚠️  配置文件不存在或为空: {config_path}")
        return
    print(f"📄 配置文件: {config_path}\n")
    print(json.dumps(cfg, ensure_ascii=False, indent=2))


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "export":
        asyncio.run(cmd_export(args))
    elif args.command == "config":
        cmd_config(args)


if __name__ == "__main__":
    main()
