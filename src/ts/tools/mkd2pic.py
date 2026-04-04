"""mkd2pic — Markdown 转图片."""
from __future__ import annotations
import json

def register(mcp, get_config, get_manager):

    @mcp.tool()
    async def md2img_export(content: str | None = None, file_path: str | None = None, mode: str | None = None, cover_title: str | None = None, cover_subtitle: str | None = None, export_format: str | None = None, output_dir: str | None = None) -> str:
        """将 Markdown 转换为精美图片并保存到本地（需 Playwright 环境）.

        支持多图（ZIP）、单图（PNG）、PDF 三种导出模式。
        样式预设（页眉/页脚/背景/字号/边距）从 mkd2pic/mcp/madopic_config.json 读取，
        封面标题/副标题等内容参数通过本工具参数传入。

        Args:
            content:        Markdown 字符串（与 file_path 二选一，都传时以 content 优先）
            file_path:      Markdown 文件的绝对路径（支持 ~ 展开）
            mode:           导出模式 — multi（多图 ZIP，默认）| single（单图 PNG）| pdf
            cover_title:    封面主标题（multi 模式可选，不传则不启用封面）
            cover_subtitle: 封面副标题（可选）
            export_format:  导出比例 — xhs（小红书 3:4，默认）| pyq（朋友圈 9:16）| free
            output_dir:     覆盖默认输出目录（不传则用 madopic_config.json 中的配置）
        """
        try:
            from exporter import Mkd2picExporter
            mkd2pic_root = get_config().tools.mkd2pic_root or None
            exporter = Mkd2picExporter(mkd2pic_root=mkd2pic_root)
            files = await exporter.export(content=content, file_path=file_path, mode=mode, cover_title=cover_title, cover_subtitle=cover_subtitle, export_format=export_format, output_dir=output_dir)
            if not files: return "⚠️ 导出完成，但未找到输出文件"
            file_list = "\n".join(f"  📄 {f}" for f in files)
            return f"✅ 导出成功！共 {len(files)} 个文件\n\n{file_list}\n\n💡 提示：如需调整样式预设，使用 md2img_update_config 工具"
        except ImportError as e: return f"❌ 环境未就绪: {e}\n\n请先安装依赖：\n  pip install playwright\n  playwright install chromium"
        except FileNotFoundError as e: return f"❌ 文件未找到: {e}"
        except ValueError as e: return f"❌ 参数错误: {e}"
        except Exception as e: return f"❌ 导出失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def md2img_get_config() -> str:
        """查看 mkd2pic 当前的样式预设配置（页眉/页脚/背景/输出目录等）.

        返回 mkd2pic/mcp/madopic_config.json 的内容，格式化展示。
        """
        try:
            from exporter import load_mcp_config, _config_file, _resolve_mkd2pic_root
            mkd2pic_root = get_config().tools.mkd2pic_root or None
            root = _resolve_mkd2pic_root(mkd2pic_root)
            config_file = _config_file(root)
            cfg = load_mcp_config(mkd2pic_root)
            if not cfg: return f"⚠️ 配置文件不存在或为空: {config_file}"
            lines = [f"## mkd2pic 样式预设配置", f"", f"📄 配置文件: `{config_file}`", ""]
            section_names = {"output": "📁 输出目录", "export": "📤 导出默认值", "cover": "🎨 封面样式", "header": "📌 页眉", "footer": "📝 页脚", "background": "🖼️ 背景", "layout": "📐 布局"}
            for key, label in section_names.items():
                if key not in cfg: continue
                lines.append(f"### {label}")
                section = cfg[key]
                for k, v in section.items():
                    if not k.startswith("_"): lines.append(f"- **{k}**: `{v}`")
                lines.append("")
            lines.append("💡 使用 `md2img_update_config` 修改配置，重启 MCP 服务后生效。")
            return "\n".join(lines)
        except Exception as e: return f"❌ 读取配置失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def md2img_update_config(updates_json: str) -> str:
        """修改 mkd2pic 样式预设配置并保存（重启 MCP 服务后生效）.

        将 updates_json 中的字段深度合并到 mkd2pic/mcp/madopic_config.json 中。
        只需传入需要修改的字段，不影响其他配置项。

        Args:
            updates_json: JSON 字符串，结构与 madopic_config.json 一致，只传要改的字段。

        示例（修改输出目录和页脚文字）：
            {
              "output": {"default_dir": "~/Desktop/pics"},
              "footer": {"text": "新的页脚文字", "textColor": "#333333"}
            }

        示例（修改背景为纯色）：
            {
              "background": {"type": "solid", "solidColor": "#f0f4f8"}
            }
        """
        try:
            from exporter import save_mcp_config, _config_file, _resolve_mkd2pic_root
            mkd2pic_root = get_config().tools.mkd2pic_root or None
            root = _resolve_mkd2pic_root(mkd2pic_root)
            config_file = _config_file(root)
            updates = json.loads(updates_json)
            if not isinstance(updates, dict): return "❌ updates_json 必须是 JSON 对象（字典）"
            save_mcp_config(updates, mkd2pic_root)
            changed = []
            for section, values in updates.items():
                if isinstance(values, dict):
                    for k, v in values.items():
                        if not k.startswith("_"): changed.append(f"  - `{section}.{k}` → `{v}`")
                else: changed.append(f"  - `{section}` → `{values}`")
            changed_str = "\n".join(changed) if changed else "  （无有效修改）"
            return f"✅ 配置已保存\n\n📄 文件: `{config_file}`\n\n**修改内容：**\n{changed_str}\n\n⚠️ 请重启 MCP 服务使配置生效（在 Claude Code 中执行 /restart 或重启应用）"
        except json.JSONDecodeError as e: return f"❌ JSON 解析失败: {e}\n请确保传入有效的 JSON 字符串"
        except Exception as e: return f"❌ 保存配置失败: {type(e).__name__}: {e}"
