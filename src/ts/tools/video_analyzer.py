"""视频截帧分析."""
from __future__ import annotations
import re
from pathlib import Path

def register(mcp, get_config, get_manager):
    from ts.tools._helpers import VIDEO_SKILL_DIR

    def _get_video_analyzer():
        """获取视频分析器实例."""
        try:
            from video_analyzer import VideoAnalyzer
        except ImportError:
            import importlib.util
            path = VIDEO_SKILL_DIR / "video_analyzer.py"
            if not path.exists():
                raise ImportError("无法加载 video_analyzer")
            spec = importlib.util.spec_from_file_location("video_analyzer", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            VideoAnalyzer = module.VideoAnalyzer

        return VideoAnalyzer()


    @mcp.tool()
    async def analyze_video(
        video_path: str,
        interval: float | None = None,
        max_frames: int = 30,
        output_dir: str | None = None,
    ) -> str:
        """截取视频关键帧，返回截图路径和元数据给 AI 分析.

        用 ffmpeg 按时间间隔从视频中截取关键帧图片。
        AI 随后应使用文件查看工具逐张查看截图，理解视频内容。

        Args:
            video_path: 视频文件的绝对路径
            interval: 截帧间隔（秒），不传则根据视频时长自适应
            max_frames: 最大截取帧数（默认 30，防止过多图片）
            output_dir: 截图输出目录（可选，默认在视频同级目录）
        """
        try:
            analyzer = _get_video_analyzer()

            result = analyzer.extract_frames(
                video_path=video_path,
                interval=interval,
                max_frames=max_frames,
                output_dir=output_dir,
            )

            meta = result["metadata"]
            frames = result["frames"]

            lines = [
                "# 🎬 视频截帧完成",
                "",
                "## 视频信息",
                "",
                f"- **文件**: {Path(result['video_path']).name}",
                f"- **时长**: {meta['duration_human']} ({meta['duration']:.1f}s)",
                f"- **分辨率**: {meta['width']}x{meta['height']}",
                f"- **帧率**: {meta['fps']} fps",
                f"- **编码**: {meta['codec']}",
                f"- **音频**: {'✅ 有' if meta['has_audio'] else '❌ 无'}",
                f"- **文件大小**: {meta['file_size_human']}",
                "",
                "## 截帧结果",
                "",
                f"- **截帧间隔**: 每 {result['interval']}s",
                f"- **截取帧数**: {result['frame_count']} 帧",
                f"- **截图目录**: `{result['output_dir']}`",
                "",
                "## 截图列表",
                "",
                "| # | 时间点 | 文件路径 |",
                "|---|--------|----------|",
            ]

            for f in frames:
                lines.append(f"| {f['index']} | {f['timestamp_human']} | `{f['path']}` |")

            lines.extend([
                "",
                "---",
                "",
                "## 🤖 AI 分析指引",
                "",
                "**请按以下步骤分析视频**：",
                "",
                "### 第一步：逐张查看截图",
                "",
                "使用 `read_file` 工具查看上面的截图文件（支持 jpg 图片）。",
                "建议每次并行查看 3-5 张，加快分析速度。",
                "",
                "### 第二步：识别视频类型",
                "",
                "根据画面内容判断视频类型：",
                "- 🎨 **AI生成内容**（纯AI画面/AI配音/AI数字人/AI动画）",
                "- 📱 **图文混剪**（卡片轮播/知识分享/语录类）",
                "- 🎬 **实拍+后期**（真人出镜+特效/字幕/调色）",
                "- 📖 **故事叙事**（AI绘图+配音讲故事）",
                "- 🛒 **带货/种草**（产品展示+AI配音）",
                "",
                "### 第三步：拆解制作手法（核心）",
                "",
                "**A. 画面层**",
                "- 画面来源：AI生成（Midjourney/Stable Diffusion/可灵/即梦等）？实拍？素材库？",
                "- 画面风格：写实/插画/3D/赛博朋克/国风/简约…",
                "- 画面运动：静态图片？Ken Burns（缩放平移）？AI视频生成（Runway/Pika/可灵）？",
                "- 画面比例：竖屏 9:16 / 横屏 16:9 / 方形 1:1",
                "",
                "**B. 文字/字幕层**",
                "- 标题样式：字体、颜色、大小、动画效果",
                "- 正文排版：卡片式/弹幕式/底部字幕",
                "- 字幕工具猜测：剪映/CapCut/Premiere/手动",
                "",
                "**C. 音频层**",
                "- 配音类型：真人/AI配音（豆包/11Labs/Azure TTS）？",
                "- 背景音乐：风格、节奏、是否卡点",
                "- 音效：转场音效、强调音效",
                "",
                "**D. 剪辑/转场层**",
                "- 转场方式：硬切/淡入淡出/滑动/缩放/特效转场",
                "- 剪辑节奏：每个画面持续多久？快切还是慢叙？",
                "- 节奏变化：是否有起承转合的节奏设计",
                "",
                "**E. 整体结构**",
                "- 开头：如何吸引注意力（Hook）？前3秒是什么？",
                "- 中段：内容如何展开？分几个段落/要点？",
                "- 结尾：如何收尾？有没有CTA（引导关注/评论）？",
                "",
                "### 第四步：还原制作流程",
                "",
                "基于以上分析，推测完整的制作流程和使用的工具：",
                "",
                "```",
                "1. 素材准备：用了什么工具生成/获取素材？",
                "2. 文案/脚本：AI写的还是人工写的？",
                "3. 配音：什么工具？什么声线？",
                "4. 剪辑：什么软件？（剪映/CapCut/Premiere/达芬奇）",
                "5. 后期：调色、特效、字幕",
                "6. 预估制作时间和难度",
                "```",
                "",
                "### 第五步：输出分析报告",
                "",
                "最终给出结构化的分析报告，包含：",
                "1. 📋 视频概要（内容主题、目标受众、平台）",
                "2. 🛠️ 制作工具链（推测用了哪些工具）",
                "3. 🎨 视觉风格分析",
                "4. ✂️ 剪辑手法分析",
                "5. 📝 完整复刻教程（如果用户想做类似的，步骤是什么）",
                "",
                "如果需要保存分析结果，调用 `save_video_analysis` 保存。",
                "",
                f"**元数据**: video_path = \"{result['video_path']}\"",
            ])

            return "\n".join(lines)

        except FileNotFoundError as e:
            return f"❌ {e}"
        except Exception as e:
            import traceback
            return f"❌ 截帧失败: {type(e).__name__}: {e}\n\n{traceback.format_exc()}"


    @mcp.tool()
    async def save_video_analysis(
        video_path: str,
        analysis: str,
        topic: str = "creation",
    ) -> str:
        """保存 AI 生成的视频分析报告到知识库.

        Args:
            video_path: 视频文件路径（用于提取标题）
            analysis: AI 生成的分析内容（Markdown 格式）
            topic: 保存到的主题（默认 creation）
        """
        try:
            mgr = get_manager()
            video_name = Path(video_path).stem

            # 清理文件名作为标题
            title = re.sub(r'[_-]+', ' ', video_name).strip()
            if not title:
                title = "视频分析"

            item = Item(
                title=f"视频分析: {title}",
                content=analysis,
                item_type="note",
                topic=topic,
                origin="crafted",
                source="video-analyzer",
                extra={"video_path": video_path},
            )
            filepath = mgr.save_item(item)
            return f"""✅ 视频分析已保存

    📄 标题: 视频分析: {title}
    📍 主题: {topic}
    💾 位置: {filepath}
    🎬 视频: {Path(video_path).name}
    """
        except Exception as e:
            return f"❌ 保存失败: {type(e).__name__}: {e}"