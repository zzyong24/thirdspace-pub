#!/usr/bin/env python3
"""my-artifacts CLI — Markdown → 教学动画短视频.

Usage:
  python3 scripts/artifacts_cli.py script --content "..." --style teach
  python3 scripts/artifacts_cli.py script --file article.md --topic "07-new-topic"
  python3 scripts/artifacts_cli.py save --work-dir /path/to/work --script-file script.md
  python3 scripts/artifacts_cli.py render --work-dir /path/to/work --platform both
  python3 scripts/artifacts_cli.py list                    # 列出所有作品目录
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# --------------------------------------------------------------------------- #
# Paths & Config
# --------------------------------------------------------------------------- #
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from ts.config import load_config  # noqa: E402


def _load_engine():
    """加载 RoleEngine 实例."""
    import importlib.util

    engine_path = PROJECT_ROOT / "skills" / "roles" / "scripts" / "role_engine.py"
    if not engine_path.exists():
        print(f"❌ role_engine.py 不存在: {engine_path}", file=sys.stderr)
        sys.exit(1)

    spec = importlib.util.spec_from_file_location("role_engine", engine_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    config = load_config(PROJECT_ROOT / "config.yaml")
    return module.RoleEngine(Path(config.sync.context_dir), tools_config=config.tools)


# --------------------------------------------------------------------------- #
# Subcommands
# --------------------------------------------------------------------------- #


def cmd_script(args):
    """generate_video_script: 准备脚本素材."""
    # 读取内容
    if args.file:
        file_path = Path(args.file)
        if not file_path.exists():
            print(f"❌ 文件不存在: {file_path}", file=sys.stderr)
            sys.exit(1)
        content = file_path.read_text(encoding="utf-8")
    elif args.content:
        content = args.content
    else:
        print("❌ 必须指定 --content 或 --file", file=sys.stderr)
        sys.exit(1)

    engine = _load_engine()
    result = engine.generate_video_script(content, topic=args.topic or "", style=args.style)

    if "error" in result:
        print(f"❌ {result['error']}", file=sys.stderr)
        sys.exit(1)

    print(f"📁 作品目录: {result['work_dir']}")
    print(f"🎬 风格: {result['style']}")
    print(f"📝 主题: {result['topic']}")
    print()

    if result.get("prompt_template"):
        print("═══ Prompt 模板 ═══")
        print(result["prompt_template"][:3000])
        print()

    print("═══ 用户输入内容 ═══")
    print(result["content"][:5000])
    print()
    print("---")
    print("💡 下一步: 基于模板生成口播稿，然后用 `save` 子命令保存。")


def cmd_save(args):
    """save_video_script: 保存脚本到作品目录."""
    if not args.work_dir:
        print("❌ 必须指定 --work-dir", file=sys.stderr)
        sys.exit(1)

    # 读取简版脚本
    if args.script_file:
        script_path = Path(args.script_file)
        if not script_path.exists():
            print(f"❌ 文件不存在: {script_path}", file=sys.stderr)
            sys.exit(1)
        script_content = script_path.read_text(encoding="utf-8")
    elif args.script:
        script_content = args.script
    else:
        print("❌ 必须指定 --script 或 --script-file", file=sys.stderr)
        sys.exit(1)

    # 读取完整脚本（可选）
    full_content = ""
    if args.full_script_file:
        full_path = Path(args.full_script_file)
        if not full_path.exists():
            print(f"❌ 文件不存在: {full_path}", file=sys.stderr)
            sys.exit(1)
        full_content = full_path.read_text(encoding="utf-8")
    elif args.full_script:
        full_content = args.full_script

    engine = _load_engine()
    result = engine.save_video_script(args.work_dir, script_content, full_content)

    if "error" in result:
        print(f"❌ {result['error']}", file=sys.stderr)
        sys.exit(1)

    print(result["message"])
    for f in result["saved_files"]:
        print(f"  📄 {f}")
    print()
    print("💡 下一步: 生成 vertical.html（幻灯片），然后用 `render` 子命令渲染视频。")


def cmd_render(args):
    """render_video: 渲染最终视频."""
    if not args.work_dir:
        print("❌ 必须指定 --work-dir", file=sys.stderr)
        sys.exit(1)

    work_path = Path(args.work_dir)
    if not work_path.exists():
        print(f"❌ 作品目录不存在: {work_path}", file=sys.stderr)
        sys.exit(1)

    engine = _load_engine()
    print(f"🎬 开始渲染视频... (平台: {args.platform})")
    print(f"📁 作品目录: {work_path}")

    result = engine.render_video(str(work_path), platform=args.platform, tts_voice=args.tts_voice or "")

    if "error" in result:
        print(f"❌ {result['error']}", file=sys.stderr)
        if result.get("stderr"):
            print(f"\n{result['stderr'][-1000:]}", file=sys.stderr)
        sys.exit(1)

    print(result["message"])
    for f in result.get("output_files", []):
        print(f"  🎬 {f}")


def cmd_list(args):
    """list: 列出所有作品目录."""
    engine = _load_engine()
    artifacts_root = engine._get_artifacts_root()

    if not artifacts_root:
        print("❌ my-artifacts 未配置，请在 config.local.yaml 中设置 tools.artifacts_root", file=sys.stderr)
        sys.exit(1)

    if not artifacts_root.exists():
        print(f"❌ my-artifacts 目录不存在: {artifacts_root}", file=sys.stderr)
        sys.exit(1)

    # 读取配置确定 works_dir
    config_file = artifacts_root / ".claude" / "artifacts.config.json"
    works_dir_name = "works"
    if config_file.exists():
        with config_file.open(encoding="utf-8") as f:
            artifacts_config = json.load(f)
            works_dir_name = artifacts_config.get("works_dir", "works")

    works_dir = artifacts_root / works_dir_name
    if not works_dir.exists():
        print(f"📂 作品目录为空: {works_dir}")
        return

    dirs = sorted(d for d in works_dir.iterdir() if d.is_dir())
    if not dirs:
        print(f"📂 作品目录为空: {works_dir}")
        return

    print(f"📂 my-artifacts 作品目录 ({len(dirs)} 个)")
    print(f"   根目录: {artifacts_root}")
    print()

    for d in dirs:
        # 检查关键文件
        has_script = (d / "script.md").exists()
        has_full = (d / "script-full.md").exists()
        has_html = (d / "vertical.html").exists()
        has_video = (d / "video").exists() and any((d / "video").glob("*.mp4"))

        status_parts = []
        if has_script:
            status_parts.append("📝script")
        if has_full:
            status_parts.append("📝full")
        if has_html:
            status_parts.append("🖼slides")
        if has_video:
            status_parts.append("🎬video")

        status = " | ".join(status_parts) if status_parts else "🆕 空目录"
        print(f"  {d.name:30s}  {status}")


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #


def main():
    parser = argparse.ArgumentParser(
        description="my-artifacts CLI — Markdown → 教学动画短视频",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    subparsers = parser.add_subparsers(dest="command", help="子命令")

    # --- script ---
    sp_script = subparsers.add_parser("script", help="准备视频脚本素材")
    sp_script.add_argument("--content", type=str, help="Markdown 内容文本")
    sp_script.add_argument("--file", type=str, help="Markdown 文件路径")
    sp_script.add_argument("--topic", type=str, default="", help="作品目录名（如 07-new-topic）")
    sp_script.add_argument("--style", type=str, default="teach", choices=["teach", "story"], help="风格（默认 teach）")

    # --- save ---
    sp_save = subparsers.add_parser("save", help="保存脚本到作品目录")
    sp_save.add_argument("--work-dir", type=str, required=True, help="作品目录路径")
    sp_save.add_argument("--script", type=str, help="简版脚本文本")
    sp_save.add_argument("--script-file", type=str, help="简版脚本文件路径")
    sp_save.add_argument("--full-script", type=str, help="完整脚本文本")
    sp_save.add_argument("--full-script-file", type=str, help="完整脚本文件路径")

    # --- render ---
    sp_render = subparsers.add_parser("render", help="渲染最终视频")
    sp_render.add_argument("--work-dir", type=str, required=True, help="作品目录路径")
    sp_render.add_argument("--platform", type=str, default="both", choices=["douyin", "xiaohongshu", "both"], help="目标平台（默认 both）")
    sp_render.add_argument("--tts-voice", type=str, default="", help="TTS 语音名称")

    # --- list ---
    subparsers.add_parser("list", help="列出所有作品目录")

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(1)

    handlers = {
        "script": cmd_script,
        "save": cmd_save,
        "render": cmd_render,
        "list": cmd_list,
    }
    handlers[args.command](args)


if __name__ == "__main__":
    main()
