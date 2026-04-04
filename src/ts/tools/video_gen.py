"""视频生成工具（my-artifacts）."""
from __future__ import annotations

def register(mcp, get_config, get_manager):
    from ts.tools._helpers import _get_role_engine

    def _engine():
        return _get_role_engine(get_config)

    @mcp.tool()
    async def generate_video_script(
        content: str,
        topic: str = "",
        style: str = "teach",
    ) -> str:
        """准备视频脚本生成素材（my-artifacts 工具链）.

        读取 my-artifacts 配置和 Prompt 模板，连同用户内容一起返回。
        AI 根据模板生成口播稿后，调用 save_video_script 保存。

        Args:
            content: Markdown 原文或主题观点
            topic: 作品目录名（如 "07-new-topic"），空则自动编号
            style: 风格 teach | story
        """
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            result = engine.generate_video_script(content, topic, style)
            if "error" in result:
                return f"❌ {result['error']}"

            lines = [result["message"], ""]
            lines.append(f"📁 作品目录: `{result['work_dir']}`")
            lines.append(f"🎬 风格: {result['style']}")
            lines.append("")

            if result.get("prompt_template"):
                lines.append("## 口播稿 Prompt 模板")
                lines.append("")
                lines.append(result["prompt_template"][:3000])
                lines.append("")

            lines.append("## 用户输入内容")
            lines.append("")
            lines.append(result["content"][:5000])
            lines.append("")

            lines.append("---")
            lines.append("📝 请根据以上模板和内容生成口播稿，然后调用 `save_video_script` 保存。")

            return "\n".join(lines)
        except Exception as e:
            return f"❌ 视频脚本素材准备失败: {type(e).__name__}: {e}"


    @mcp.tool()
    async def save_video_script(
        work_dir: str,
        script_content: str,
        script_full_content: str = "",
    ) -> str:
        """保存 AI 生成的视频脚本到作品目录.

        Args:
            work_dir: 作品目录路径（由 generate_video_script 返回）
            script_content: 简版脚本内容（保存为 script.md）
            script_full_content: 完整脚本内容（保存为 script-full.md，可选）
        """
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            result = engine.save_video_script(work_dir, script_content, script_full_content)
            if "error" in result:
                return f"❌ {result['error']}"

            file_list = "\n".join(f"  📄 {f}" for f in result["saved_files"])
            return f"""{result['message']}

    {file_list}

    💡 下一步：生成竖版幻灯片（vertical.html），然后调用 `render_video` 渲染最终视频。"""
        except Exception as e:
            return f"❌ 视频脚本保存失败: {type(e).__name__}: {e}"


    @mcp.tool()
    async def render_video(
        work_dir: str,
        platform: str = "both",
        tts_voice: str = "",
    ) -> str:
        """渲染最终短视频（Puppeteer 截帧 + TTS + ffmpeg 合成）.

        前提：work_dir 中已有 vertical.html（幻灯片）和 script-full.md（口播稿）。
        输出：douyin.mp4 / xiaohongshu.mp4 + subtitles.srt + narration.mp3

        Args:
            work_dir: 作品目录路径
            platform: 目标平台 douyin | xiaohongshu | both
            tts_voice: TTS 语音名称（空则用配置默认值）
        """
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            result = engine.render_video(work_dir, platform, tts_voice)
            if "error" in result:
                error_msg = f"❌ {result['error']}"
                if result.get("stderr"):
                    error_msg += f"\n\n```\n{result['stderr'][-1000:]}\n```"
                return error_msg

            file_list = "\n".join(f"  🎬 {f}" for f in result.get("output_files", []))
            return f"""{result['message']}

    {file_list}

    📁 作品目录: `{result['work_dir']}`"""
        except Exception as e:
            return f"❌ 视频渲染失败: {type(e).__name__}: {e}"


    # ─── 视频转写工具（NoteClear）────────────────────────────────────


    @mcp.tool()
    async def transcribe_video(
        source: str,
        output_topic: str = "reading",
    ) -> str:
        """视频转结构化 Markdown 笔记（调用 NoteClear 服务）.

        支持 B站/YouTube URL 或本地视频文件。自动转写语音并生成结构化摘要。

        Args:
            source: 视频来源 — B站/YouTube URL 或本地视频文件路径
            output_topic: 输出保存的 topic（默认 reading）
        """
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            result = engine.transcribe_video(source, output_topic)
            if "error" in result:
                return f"❌ {result['error']}"

            lines = [result["message"], ""]
            if result.get("title"):
                lines.append(f"📹 标题: {result['title']}")
            if result.get("author"):
                lines.append(f"👤 作者: {result['author']}")
            if result.get("audio_duration"):
                mins = int(result["audio_duration"] // 60)
                secs = int(result["audio_duration"] % 60)
                lines.append(f"⏱️ 时长: {mins}分{secs}秒")
            lines.append(f"📁 建议保存路径: `{result.get('suggested_path', '')}`")
            lines.append("")

            if result.get("summary"):
                lines.append("## 结构化摘要")
                lines.append("")
                lines.append(result["summary"])
                lines.append("")

            if result.get("transcript"):
                lines.append("## 转写文本（前 5000 字）")
                lines.append("")
                lines.append(result["transcript"])
                if result.get("transcript_full_length", 0) > 5000:
                    lines.append(f"\n... 共 {result['transcript_full_length']} 字，已截断")
                lines.append("")

            lines.append("---")
            lines.append("📝 请基于以上内容生成知识卡片，调用 `save_knowledge_card` 保存。")

            return "\n".join(lines)
        except Exception as e:
            return f"❌ 视频转写失败: {type(e).__name__}: {e}"