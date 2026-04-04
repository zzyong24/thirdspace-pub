"""视频截帧分析器.

用 ffmpeg 从视频中按时间间隔截取关键帧，提取元数据，
为 AI 视觉分析提供素材。
"""

from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any


class VideoAnalyzer:
    """视频截帧分析器.

    职责：
    - 用 ffprobe 提取视频元数据（时长、分辨率、帧率等）
    - 用 ffmpeg 按固定时间间隔截取关键帧
    - 返回截图路径列表和元数据，供 AI 查看分析

    设计决策：
    - 截帧间隔根据视频时长自适应，短视频密、长视频疏
    - 截图输出到视频同级的 frames_{video_name}/ 目录
    - 最大帧数限制防止过多图片占用 AI 上下文
    - 截图质量 q=2（ffmpeg -q:v 2），清晰度与文件大小的平衡点
    """

    # 截帧间隔策略：(时长上限秒, 默认间隔秒)
    # 设计决策：短视频（抖音/小红书）画面切换快，1-2秒就有转场，
    # 所以短视频需要更密的截帧间隔才能捕捉到所有关键画面。
    INTERVAL_STRATEGY: list[tuple[float, float]] = [
        (15, 1),        # < 15s: 每 1s（超短视频，几乎逐秒截）
        (60, 1.5),      # 15s ~ 60s: 每 1.5s（短视频，保证不漏转场）
        (180, 3),       # 1min ~ 3min: 每 3s（中等视频）
        (600, 8),       # 3min ~ 10min: 每 8s
        (float("inf"), 20),  # > 10min: 每 20s
    ]

    DEFAULT_MAX_FRAMES = 30  # 默认最大帧数（短视频分析需要更多帧）
    JPEG_QUALITY = 2  # ffmpeg -q:v 值，1-31，越小越清晰

    def __init__(self) -> None:
        self._ffmpeg = self._find_ffmpeg()
        self._ffprobe = self._find_ffprobe()

    def _find_ffmpeg(self) -> str:
        """查找 ffmpeg 可执行文件路径."""
        path = shutil.which("ffmpeg")
        if path:
            return path
        # macOS Homebrew 常见路径
        for candidate in ["/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg"]:
            if Path(candidate).exists():
                return candidate
        raise FileNotFoundError(
            "未找到 ffmpeg，请安装: brew install ffmpeg (macOS) "
            "或 apt install ffmpeg (Linux)"
        )

    def _find_ffprobe(self) -> str:
        """查找 ffprobe 可执行文件路径."""
        path = shutil.which("ffprobe")
        if path:
            return path
        # 尝试和 ffmpeg 同目录
        ffmpeg_dir = str(Path(self._ffmpeg).parent)
        candidate = Path(ffmpeg_dir) / "ffprobe"
        if candidate.exists():
            return str(candidate)
        raise FileNotFoundError("未找到 ffprobe")

    def get_video_metadata(self, video_path: str | Path) -> dict[str, Any]:
        """用 ffprobe 提取视频元数据.

        参数:
            video_path: 视频文件路径

        返回:
            包含 duration, width, height, fps, codec, has_audio,
            file_size, file_size_human 的字典

        异常:
            FileNotFoundError: 视频文件不存在
            RuntimeError: ffprobe 执行失败
        """
        video_path = Path(video_path)
        if not video_path.exists():
            raise FileNotFoundError(f"视频文件不存在: {video_path}")

        cmd = [
            self._ffprobe,
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            "-show_streams",
            str(video_path),
        ]

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if result.returncode != 0:
            raise RuntimeError(f"ffprobe 失败: {result.stderr}")

        probe_data = json.loads(result.stdout)

        # 提取视频流信息
        video_stream = None
        has_audio = False
        for stream in probe_data.get("streams", []):
            if stream.get("codec_type") == "video" and video_stream is None:
                video_stream = stream
            elif stream.get("codec_type") == "audio":
                has_audio = True

        if not video_stream:
            raise RuntimeError("未找到视频流")

        # 解析帧率（如 "30/1" 或 "29.97"）
        fps_str = video_stream.get("r_frame_rate", "0/1")
        if "/" in fps_str:
            num, den = fps_str.split("/")
            fps = float(num) / float(den) if float(den) > 0 else 0
        else:
            fps = float(fps_str)

        # 时长：优先用 format.duration，兜底用 stream.duration
        duration = float(
            probe_data.get("format", {}).get("duration")
            or video_stream.get("duration")
            or 0
        )

        file_size = video_path.stat().st_size

        return {
            "duration": duration,
            "duration_human": self._format_duration(duration),
            "width": int(video_stream.get("width", 0)),
            "height": int(video_stream.get("height", 0)),
            "fps": round(fps, 2),
            "codec": video_stream.get("codec_name", "unknown"),
            "has_audio": has_audio,
            "file_size": file_size,
            "file_size_human": self._format_size(file_size),
        }

    def _auto_interval(self, duration: float) -> float:
        """根据视频时长自动选择截帧间隔.

        参数:
            duration: 视频时长（秒）

        返回:
            推荐的截帧间隔（秒）
        """
        for max_dur, interval in self.INTERVAL_STRATEGY:
            if duration <= max_dur:
                return interval
        return 30  # fallback

    def extract_frames(
        self,
        video_path: str | Path,
        interval: float | None = None,
        max_frames: int | None = None,
        output_dir: str | Path | None = None,
    ) -> dict[str, Any]:
        """从视频中按时间间隔截取关键帧.

        参数:
            video_path: 视频文件路径
            interval: 截帧间隔（秒），None 则自适应
            max_frames: 最大帧数限制，None 则使用默认值 20
            output_dir: 截图输出目录，None 则在视频同级目录创建

        返回:
            包含 frames(截图路径列表), metadata(视频元数据),
            interval(实际间隔), frame_count(帧数) 的字典
        """
        video_path = Path(video_path).resolve()
        if not video_path.exists():
            raise FileNotFoundError(f"视频文件不存在: {video_path}")

        max_frames = max_frames or self.DEFAULT_MAX_FRAMES

        # 获取元数据
        metadata = self.get_video_metadata(video_path)
        duration = metadata["duration"]

        if duration <= 0:
            raise RuntimeError(f"视频时长异常: {duration}s")

        # 确定截帧间隔
        if interval is None:
            interval = self._auto_interval(duration)

        # 计算预计帧数，如果超过 max_frames 则调大间隔
        estimated_frames = math.floor(duration / interval)
        if estimated_frames > max_frames:
            interval = duration / max_frames
            estimated_frames = max_frames

        # 准备输出目录
        if output_dir is None:
            video_stem = re.sub(r'[^\w\u4e00-\u9fff-]', '_', video_path.stem)
            output_dir = video_path.parent / f"frames_{video_stem}"
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        # 用 ffmpeg 截帧
        # 方式：fps=1/interval 过滤器，输出为 frame_%04d.jpg
        output_pattern = str(output_dir / "frame_%04d.jpg")

        cmd = [
            self._ffmpeg,
            "-y",               # 覆盖已有文件
            "-i", str(video_path),
            "-vf", f"fps=1/{interval}",
            "-q:v", str(self.JPEG_QUALITY),
            "-frames:v", str(max_frames),
            output_pattern,
        ]

        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=300
        )
        if result.returncode != 0:
            raise RuntimeError(f"ffmpeg 截帧失败: {result.stderr[:500]}")

        # 收集生成的截图文件
        frames = sorted(output_dir.glob("frame_*.jpg"))

        # 给每帧附加时间戳信息
        frame_info = []
        for i, frame_path in enumerate(frames):
            timestamp = i * interval
            frame_info.append({
                "path": str(frame_path),
                "timestamp": timestamp,
                "timestamp_human": self._format_duration(timestamp),
                "index": i + 1,
            })

        return {
            "frames": frame_info,
            "frame_count": len(frame_info),
            "interval": round(interval, 2),
            "metadata": metadata,
            "output_dir": str(output_dir),
            "video_path": str(video_path),
        }

    @staticmethod
    def _format_duration(seconds: float) -> str:
        """将秒数格式化为 MM:SS 或 HH:MM:SS."""
        total = int(seconds)
        h, remainder = divmod(total, 3600)
        m, s = divmod(remainder, 60)
        if h > 0:
            return f"{h:02d}:{m:02d}:{s:02d}"
        return f"{m:02d}:{s:02d}"

    @staticmethod
    def _format_size(bytes_size: int) -> str:
        """将字节数格式化为人类可读的大小."""
        for unit in ["B", "KB", "MB", "GB"]:
            if bytes_size < 1024:
                return f"{bytes_size:.1f} {unit}"
            bytes_size /= 1024
        return f"{bytes_size:.1f} TB"
