"""创作追踪管理器 - 解析媒体后台数据、生成日期追踪文件.

设计原则：
1. 工具只做 IO，深度分析交给 AI
2. 每次追踪生成独立文件 tracker_YYYYMMDD.md
3. 不存储原始 JSON 数据
4. 支持读取历史 tracker 文件做横向对比（A/B 测试）
5. 支持 Excel 导入（抖音/小红书后台导出）和原始文本两种输入
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any

try:
    import openpyxl
except ImportError:
    openpyxl = None  # type: ignore[assignment]

# 健康值参考标准
HEALTH_BENCHMARKS = {
    "5s_completion": {"good": 40, "warning": 30, "unit": "%", "direction": "higher_better"},
    "2s_bounce": {"good": 40, "warning": 50, "unit": "%", "direction": "lower_better"},
    "completion_rate_short": {"good": 20, "warning": 10, "unit": "%", "direction": "higher_better"},  # < 3min
    "completion_rate_long": {"good": 5, "warning": 2, "unit": "%", "direction": "higher_better"},  # >= 3min
    "interaction_rate": {"good": 3, "warning": 1, "unit": "%", "direction": "higher_better"},
}

# 视频形式映射
FORMAT_MAP = {
    "5min+视频": "long_video",
    "3-5min视频": "long_video",
    "1-3min视频": "short_video",
    "短视频": "short_video",
    "图文": "image_text",
    "长图文": "long_image_text",
}


class CreationTracker:
    """创作追踪管理器."""

    def __init__(self, tracking_dir: Path):
        """初始化.
        
        Args:
            tracking_dir: 追踪文件存放目录（应为 tracker/）
        """
        self.tracking_dir = Path(tracking_dir)
        self.tracking_dir.mkdir(parents=True, exist_ok=True)

    def parse_raw_data(self, raw_text: str) -> list[dict[str, Any]]:
        """解析从媒体后台复制的原始数据.
        
        Args:
            raw_text: 从抖音创作者后台复制的表格数据
            
        Returns:
            解析后的作品数据列表
        """
        lines = [line.strip() for line in raw_text.strip().split("\n") if line.strip()]
        
        # 表头行（完全匹配）
        header_lines = {
            "作品名称", "发布时间", "审核状态", "播放量", "完播率", 
            "封面点击率", "平均播放时长", "点赞量", "分享量", "评论量",
            "收藏量", "主页访问量", "粉丝增量", "操作", "5s完播率", "2s跳出率",
            "作品名称 | 发布时间",  # 表头组合
        }
        
        works = []
        i = 0
        
        while i < len(lines):
            line = lines[i]
            
            # 跳过表头和操作按钮（完全匹配）
            if line in header_lines or line in ["分析详情", "删除", "编辑", "|"]:
                i += 1
                continue
            
            # 检测是否是新作品的标题（不以数字开头，不是状态词，不是格式词）
            is_title = (
                line not in ["通过", "审核中", "未通过"] and
                not any(fmt == line for fmt in ["5min+视频", "3-5min视频", "1-3min视频", "短视频", "图文", "长图文"]) and
                not re.match(r"^\d{4}-\d{2}-\d{2}", line) and
                not re.match(r"^\d+\t", line) and  # 不是数据行
                len(line) > 3  # 标题通常较长
            )
            
            if is_title:
                # 开始一个新作品
                work: dict[str, Any] = {"title": line}
                i += 1
                
                # 继续解析后续行直到遇到下一个标题或 "分析详情"
                while i < len(lines):
                    next_line = lines[i]
                    
                    # 遇到 "分析详情" 表示这个作品结束
                    if next_line == "分析详情":
                        i += 1
                        break
                    
                    # 跳过表头词（完全匹配）
                    if next_line in header_lines:
                        i += 1
                        continue
                    
                    # 解析发布时间
                    time_match = re.match(r"(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2})", next_line)
                    if time_match:
                        work["publish_time"] = time_match.group(1)
                        i += 1
                        continue
                    
                    # 解析视频格式
                    if next_line in ["5min+视频", "3-5min视频", "1-3min视频", "短视频", "图文", "长图文"] or \
                       any(fmt in next_line and len(next_line) < 15 for fmt in ["视频", "图文"]):
                        work["format"] = next_line
                        i += 1
                        continue
                    
                    # 解析审核状态
                    if next_line in ["通过", "审核中", "未通过"]:
                        work["status"] = next_line
                        i += 1
                        continue
                    
                    # 解析数据行（包含 tab 分隔的数值）
                    if "\t" in next_line or re.match(r"^\d+[\t\s]", next_line):
                        self._parse_metrics_line(work, next_line)
                        i += 1
                        continue
                    
                    # 检测是否是下一个作品的标题
                    next_is_title = (
                        next_line not in ["通过", "审核中", "未通过"] and
                        not any(fmt == next_line for fmt in ["5min+视频", "3-5min视频", "1-3min视频", "短视频", "图文", "长图文"]) and
                        not re.match(r"^\d{4}-\d{2}-\d{2}", next_line) and
                        not re.match(r"^\d+\t", next_line) and
                        len(next_line) > 5
                    )
                    if next_is_title:
                        break
                    
                    i += 1
                
                # 保存作品
                if work.get("title") and (work.get("views") is not None or work.get("publish_time")):
                    works.append(work)
            else:
                i += 1
        
        return works

    # ── Excel 解析 ──────────────────────────────────────────────

    def discover_excel_files(self, export_dir: Path | None = None) -> list[tuple[Path, str]]:
        """扫描 export_tracker/ 目录，按文件名识别平台.

        Args:
            export_dir: Excel 所在目录，默认为 tracking_dir/export_tracker

        Returns:
            [(filepath, platform), ...]
        """
        if export_dir is None:
            export_dir = self.tracking_dir / "export_tracker"

        if not export_dir.exists():
            return []

        results: list[tuple[Path, str]] = []
        for f in export_dir.glob("*.xlsx"):
            name = f.stem
            if "作品列表" in name:
                results.append((f, "douyin"))
            elif "笔记列表" in name:
                results.append((f, "xiaohongshu"))
            else:
                # 尝试按表头猜平台
                platform = self._guess_platform_from_header(f)
                if platform:
                    results.append((f, platform))
        return results

    def _guess_platform_from_header(self, filepath: Path) -> str | None:
        """通过表头列名猜测平台."""
        if openpyxl is None:
            return None
        try:
            wb = openpyxl.load_workbook(filepath, read_only=True)
            ws = wb.active
            for row in ws.iter_rows(min_row=1, max_row=3, values_only=True):
                cells = [str(c) for c in row if c is not None]
                joined = " ".join(cells)
                if "5s完播率" in joined or "2s跳出率" in joined:
                    wb.close()
                    return "douyin"
                if "曝光" in joined and "弹幕" in joined:
                    wb.close()
                    return "xiaohongshu"
            wb.close()
        except Exception:
            pass
        return None

    def parse_excel_file(self, filepath: Path, platform: str | None = None) -> list[dict[str, Any]]:
        """解析 Excel 文件为统一的 work 字典列表.

        Args:
            filepath: xlsx 文件路径
            platform: 平台名（douyin/xiaohongshu），不传则自动检测

        Returns:
            解析后的作品数据列表，每个 work 带有 platform 字段
        """
        if openpyxl is None:
            raise ImportError("需要 openpyxl 库来读取 Excel，请运行: pip install openpyxl")

        if platform is None:
            name = filepath.stem
            if "作品列表" in name:
                platform = "douyin"
            elif "笔记列表" in name:
                platform = "xiaohongshu"
            else:
                platform = self._guess_platform_from_header(filepath) or "unknown"

        if platform == "douyin":
            return self._parse_douyin_excel(filepath)
        elif platform == "xiaohongshu":
            return self._parse_xiaohongshu_excel(filepath)
        else:
            return []

    def _parse_douyin_excel(self, filepath: Path) -> list[dict[str, Any]]:
        """解析抖音「作品列表.xlsx」.

        列顺序（16列）：
        作品名称 | 发布时间 | 体裁 | 审核状态 | 播放量 | 完播率 | 5s完播率 |
        封面点击率 | 2s跳出率 | 平均播放时长 | 点赞量 | 分享量 | 评论量 | 收藏量 | 主页访问量 | 粉丝增量

        注意：百分比在 Excel 中是小数（0.285714 表示 28.57%），需要乘 100。
        """
        wb = openpyxl.load_workbook(filepath, read_only=True)
        ws = wb.active
        works: list[dict[str, Any]] = []

        # 第 1 行是表头，从第 2 行开始是数据
        header_row = None
        for row in ws.iter_rows(min_row=1, max_row=1, values_only=True):
            header_row = [str(c) if c else "" for c in row]

        if not header_row or "作品名称" not in header_row:
            wb.close()
            return []

        # 建立列名→索引映射
        col_map = {name: idx for idx, name in enumerate(header_row)}

        for row in ws.iter_rows(min_row=2, values_only=True):
            cells = list(row)
            if not cells or not cells[0]:
                continue

            title = str(cells[col_map.get("作品名称", 0)] or "").strip()
            if not title:
                continue

            # 发布时间：格式 "2026-03-30 12:29:48" → 取前 16 字符
            raw_time = str(cells[col_map.get("发布时间", 1)] or "")
            publish_time = raw_time[:16] if raw_time else ""

            # 体裁
            fmt = str(cells[col_map.get("体裁", 2)] or "")

            # 审核状态
            status = str(cells[col_map.get("审核状态", 3)] or "")

            work: dict[str, Any] = {
                "title": title,
                "publish_time": publish_time,
                "format": fmt,
                "status": status,
                "platform": "douyin",
            }

            # 数值字段 — 百分比字段是小数，需要 ×100
            pct_fields = {
                "完播率": "completion_rate",
                "5s完播率": "5s_completion",
                "封面点击率": "cover_click_rate",
                "2s跳出率": "2s_bounce",
            }
            for cn, key in pct_fields.items():
                idx = col_map.get(cn)
                if idx is not None:
                    val = cells[idx]
                    if val is not None and val != "-" and val != "":
                        try:
                            work[key] = round(float(val) * 100, 2)
                        except (ValueError, TypeError):
                            pass

            # 平均播放时长（秒）
            idx = col_map.get("平均播放时长")
            if idx is not None:
                val = cells[idx]
                if val is not None and val != "-":
                    try:
                        work["avg_duration"] = round(float(val), 1)
                    except (ValueError, TypeError):
                        pass

            # 整数字段
            int_fields = {
                "播放量": "views",
                "点赞量": "likes",
                "分享量": "shares",
                "评论量": "comments",
                "收藏量": "favorites",
                "主页访问量": "profile_visits",
                "粉丝增量": "follower_gain",
            }
            for cn, key in int_fields.items():
                idx = col_map.get(cn)
                if idx is not None:
                    val = cells[idx]
                    if val is not None and val != "-" and val != "":
                        try:
                            work[key] = int(float(val))
                        except (ValueError, TypeError):
                            pass

            works.append(work)

        wb.close()
        return works

    def _parse_xiaohongshu_excel(self, filepath: Path) -> list[dict[str, Any]]:
        """解析小红书「笔记列表明细表.xlsx」.

        第 1 行是提示信息（"最多导出排序后前1000条笔记"），第 2 行是表头。
        列顺序（13列）：
        笔记标题 | 首次发布时间 | 体裁 | 曝光 | 观看量 | 封面点击率 |
        点赞 | 评论 | 收藏 | 涨粉 | 分享 | 人均观看时长 | 弹幕

        注意：时间格式为 "2026年03月30日12时26分54秒"
        封面点击率是小数（0.153 表示 15.3%）
        """
        wb = openpyxl.load_workbook(filepath, read_only=True)
        ws = wb.active
        works: list[dict[str, Any]] = []

        # 第 1 行是提示，第 2 行是表头
        header_row = None
        for idx, row in enumerate(ws.iter_rows(min_row=1, max_row=3, values_only=True), 1):
            cells = [str(c) if c else "" for c in row]
            if "笔记标题" in cells:
                header_row = cells
                data_start = idx + 1
                break

        if not header_row:
            wb.close()
            return []

        col_map = {name: i for i, name in enumerate(header_row)}

        for row in ws.iter_rows(min_row=data_start, values_only=True):
            cells = list(row)
            if not cells or not cells[0]:
                continue

            title = str(cells[col_map.get("笔记标题", 0)] or "").strip()
            if not title:
                continue

            # 解析中文时间格式
            raw_time = str(cells[col_map.get("首次发布时间", 1)] or "")
            publish_time = self._parse_chinese_datetime(raw_time)

            fmt = str(cells[col_map.get("体裁", 2)] or "")

            work: dict[str, Any] = {
                "title": title,
                "publish_time": publish_time,
                "format": fmt,
                "platform": "xiaohongshu",
            }

            # 曝光（小红书独有）
            idx_col = col_map.get("曝光")
            if idx_col is not None:
                val = cells[idx_col]
                if val is not None:
                    try:
                        work["impressions"] = int(float(val))
                    except (ValueError, TypeError):
                        pass

            # 观看量 → views
            idx_col = col_map.get("观看量")
            if idx_col is not None:
                val = cells[idx_col]
                if val is not None:
                    try:
                        work["views"] = int(float(val))
                    except (ValueError, TypeError):
                        pass

            # 封面点击率（小数 → 百分比）
            idx_col = col_map.get("封面点击率")
            if idx_col is not None:
                val = cells[idx_col]
                if val is not None:
                    try:
                        work["cover_click_rate"] = round(float(val) * 100, 2)
                    except (ValueError, TypeError):
                        pass

            # 整数字段
            xhs_int_fields = {
                "点赞": "likes",
                "评论": "comments",
                "收藏": "favorites",
                "涨粉": "follower_gain",
                "分享": "shares",
                "弹幕": "danmaku",
            }
            for cn, key in xhs_int_fields.items():
                idx_col = col_map.get(cn)
                if idx_col is not None:
                    val = cells[idx_col]
                    if val is not None:
                        try:
                            work[key] = int(float(val))
                        except (ValueError, TypeError):
                            pass

            # 人均观看时长（秒）
            idx_col = col_map.get("人均观看时长")
            if idx_col is not None:
                val = cells[idx_col]
                if val is not None:
                    try:
                        work["avg_duration"] = round(float(val), 1)
                    except (ValueError, TypeError):
                        pass

            # 小红书缺失的字段
            # completion_rate, 5s_completion, 2s_bounce → None（不设置）

            works.append(work)

        wb.close()
        return works

    @staticmethod
    def _parse_chinese_datetime(text: str) -> str:
        """将中文时间格式转换为标准格式.

        "2026年03月30日12时26分54秒" → "2026-03-30 12:26"
        """
        m = re.match(r"(\d{4})年(\d{2})月(\d{2})日(\d{2})时(\d{2})分", text)
        if m:
            return f"{m.group(1)}-{m.group(2)}-{m.group(3)} {m.group(4)}:{m.group(5)}"
        return text

    # ── 原有文本解析 ─────────────────────────────────────────

    def _parse_metrics_line(self, work: dict[str, Any], line: str) -> None:
        """解析指标数据行.
        
        Args:
            work: 作品数据字典
            line: 数据行（tab 分隔）
        """
        # 按 tab 分割
        parts = [p.strip() for p in line.split("\t") if p.strip()]
        
        # 预期顺序：播放量、完播率、5s完播率、封面点击率、2s跳出率、平均播放时长、
        #          点赞量、分享量、评论量、收藏量、主页访问量、粉丝增量
        metric_keys = [
            "views", "completion_rate", "5s_completion", "cover_click_rate",
            "2s_bounce", "avg_duration", "likes", "shares", "comments",
            "favorites", "profile_visits", "follower_gain"
        ]
        
        for idx, part in enumerate(parts):
            if idx >= len(metric_keys):
                break
            key = metric_keys[idx]
            value = self._parse_value(part)
            if value is not None:
                work[key] = value

    def _parse_value(self, text: str) -> Any:
        """解析单个值.
        
        Args:
            text: 原始文本
            
        Returns:
            解析后的值
        """
        text = text.strip()
        if text in ["-", "", "—"]:
            return None
        
        # 百分比
        if text.endswith("%"):
            try:
                return float(text.rstrip("%"))
            except ValueError:
                return None
        
        # 时长（如 16秒、1分30秒）
        duration_match = re.match(r"(\d+)分?(\d*)秒?", text)
        if duration_match and "秒" in text:
            minutes = int(duration_match.group(1)) if "分" in text else 0
            seconds = int(duration_match.group(2)) if duration_match.group(2) else int(duration_match.group(1))
            if "分" not in text:
                minutes = 0
            return minutes * 60 + seconds
        
        # 纯数字
        try:
            if "." in text:
                return float(text)
            return int(text)
        except ValueError:
            return text

    def calculate_metrics(self, work: dict[str, Any]) -> dict[str, Any]:
        """计算衍生指标.
        
        Args:
            work: 作品数据
            
        Returns:
            补充了衍生指标的数据
        """
        views = work.get("views", 0)
        if views and views > 0:
            # 互动率 = (点赞+评论+分享+收藏) / 播放量
            interactions = (
                (work.get("likes") or 0) +
                (work.get("comments") or 0) +
                (work.get("shares") or 0) +
                (work.get("favorites") or 0)
            )
            work["interaction_rate"] = round(interactions / views * 100, 2)
            work["total_interactions"] = interactions
        
        return work

    def evaluate_health(self, work: dict[str, Any]) -> dict[str, str]:
        """评估各指标健康度.
        
        Args:
            work: 作品数据
            
        Returns:
            各指标的健康状态 (good/warning/bad)
        """
        health = {}
        format_type = FORMAT_MAP.get(work.get("format", ""), "short_video")
        
        # 5s 完播率
        val = work.get("5s_completion")
        if val is not None:
            bench = HEALTH_BENCHMARKS["5s_completion"]
            if val >= bench["good"]:
                health["5s_completion"] = "good"
            elif val >= bench["warning"]:
                health["5s_completion"] = "warning"
            else:
                health["5s_completion"] = "bad"
        
        # 2s 跳出率（越低越好）
        val = work.get("2s_bounce")
        if val is not None:
            bench = HEALTH_BENCHMARKS["2s_bounce"]
            if val <= bench["good"]:
                health["2s_bounce"] = "good"
            elif val <= bench["warning"]:
                health["2s_bounce"] = "warning"
            else:
                health["2s_bounce"] = "bad"
        
        # 完播率（根据视频长度选择基准）
        val = work.get("completion_rate")
        if val is not None:
            bench_key = "completion_rate_long" if format_type == "long_video" else "completion_rate_short"
            bench = HEALTH_BENCHMARKS[bench_key]
            if val >= bench["good"]:
                health["completion_rate"] = "good"
            elif val >= bench["warning"]:
                health["completion_rate"] = "warning"
            else:
                health["completion_rate"] = "bad"
        
        # 互动率
        val = work.get("interaction_rate")
        if val is not None:
            bench = HEALTH_BENCHMARKS["interaction_rate"]
            if val >= bench["good"]:
                health["interaction_rate"] = "good"
            elif val >= bench["warning"]:
                health["interaction_rate"] = "warning"
            else:
                health["interaction_rate"] = "bad"
        
        return health

    def assess_potential(self, work: dict[str, Any], health: dict[str, str]) -> dict[str, Any]:
        """评估作品潜力，判断是否值得重做.
        
        Args:
            work: 作品数据
            health: 健康度评估
            
        Returns:
            潜力评估结果
        """
        potential = {
            "has_potential": False,
            "reasons": [],
            "suggested_actions": [],
        }
        
        views = work.get("views", 0)
        interaction_rate = work.get("interaction_rate", 0)
        five_s = work.get("5s_completion")
        two_s = work.get("2s_bounce")
        
        # 场景1：互动率高但播放量低 → 内容好但入口差
        if interaction_rate and interaction_rate >= 5 and views < 100:
            potential["has_potential"] = True
            potential["reasons"].append(f"互动率 {interaction_rate}% 优秀，但播放量仅 {views}")
            potential["suggested_actions"].append("重做标题/封面，测试问题式钩子")
        
        # 场景2：2s 跳出高但 5s 完播还行 → 封面问题
        if two_s and two_s > 50 and five_s and five_s > 30:
            potential["has_potential"] = True
            potential["reasons"].append(f"2s 跳出 {two_s}% 但 5s 完播 {five_s}%，说明内容开头还行")
            potential["suggested_actions"].append("优化封面设计，测试不同封面风格")
        
        # 场景3：播放量高但完播率极低 → 钩子失效
        completion = work.get("completion_rate")
        if views > 500 and completion and completion < 2:
            potential["has_potential"] = True
            potential["reasons"].append(f"播放量 {views} 不错，但完播率仅 {completion}%")
            potential["suggested_actions"].append("重新设计钩子结构，加强前 20s 节奏")
        
        return potential

    def get_tracker_filename(self, date: datetime | None = None) -> str:
        """生成 tracker 文件名.
        
        Args:
            date: 日期，默认今天
            
        Returns:
            文件名 tracker_YYYYMMDD.md
        """
        d = date or datetime.now()
        return f"tracker_{d.strftime('%Y%m%d')}.md"

    def get_tracker_filepath(self, date: datetime | None = None) -> Path:
        """获取 tracker 文件完整路径."""
        return self.tracking_dir / self.get_tracker_filename(date)

    def list_tracker_files(self) -> list[Path]:
        """列出所有历史 tracker 文件，按日期倒序.
        
        Returns:
            tracker 文件路径列表
        """
        files = list(self.tracking_dir.glob("tracker_*.md"))
        return sorted(files, key=lambda f: f.stem, reverse=True)

    def load_tracker_summary(self, filepath: Path) -> dict[str, Any] | None:
        """从 tracker 文件中解析摘要数据（用于横向对比）.
        
        Args:
            filepath: tracker 文件路径
            
        Returns:
            解析出的摘要数据
        """
        if not filepath.exists():
            return None
        
        try:
            content = filepath.read_text(encoding="utf-8")
            result: dict[str, Any] = {
                "file": filepath.name,
                "date": filepath.stem.replace("tracker_", ""),
                "works": [],
            }
            
            # 解析 frontmatter
            fm_match = re.search(r"^---\n(.*?)\n---", content, re.DOTALL)
            if fm_match:
                for line in fm_match.group(1).split("\n"):
                    if ":" in line:
                        key, val = line.split(":", 1)
                        key = key.strip()
                        val = val.strip().strip('"')
                        if key == "total_works":
                            result["total_works"] = int(val)
                        elif key == "total_views":
                            result["total_views"] = int(val)
                        elif key == "avg_interaction":
                            result["avg_interaction"] = float(val)
            
            # 解析作品明细表格
            table_match = re.search(r"## 作品明细\n\n.*?\n\|[-|]+\|\n(.*?)(?=\n## |\n---|\Z)", content, re.DOTALL)
            if table_match:
                for line in table_match.group(1).strip().split("\n"):
                    if line.startswith("|") and "发布时间" not in line and "---" not in line:
                        parts = [p.strip() for p in line.split("|")[1:-1]]
                        if len(parts) >= 8:
                            result["works"].append({
                                "publish_time": parts[0],
                                "title": parts[1],
                                "format": parts[2],
                                "views": self._parse_value(parts[3]),
                                "completion_rate": self._parse_value(parts[4].rstrip("%")),
                                "5s_completion": self._parse_value(parts[5].rstrip("%")),
                                "2s_bounce": self._parse_value(parts[6].rstrip("%")),
                                "interaction_rate": self._parse_value(parts[7].rstrip("%")),
                            })
            
            return result
        except Exception:
            return None

    def get_historical_comparison(self, current_works: list[dict], limit: int = 5) -> dict[str, Any]:
        """获取历史数据用于横向对比（支持 A/B 测试分析）.
        
        Args:
            current_works: 当前批次的作品数据
            limit: 最多读取几个历史文件
            
        Returns:
            横向对比数据
        """
        history_files = self.list_tracker_files()
        today_file = self.get_tracker_filename()
        
        # 排除今天的文件
        history_files = [f for f in history_files if f.name != today_file][:limit]
        
        comparison: dict[str, Any] = {
            "has_history": len(history_files) > 0,
            "history_summaries": [],
            "work_comparisons": [],
        }
        
        if not history_files:
            return comparison
        
        # 加载历史摘要
        for hf in history_files:
            summary = self.load_tracker_summary(hf)
            if summary:
                comparison["history_summaries"].append({
                    "date": summary["date"],
                    "total_works": summary.get("total_works", 0),
                    "total_views": summary.get("total_views", 0),
                    "avg_interaction": summary.get("avg_interaction", 0),
                })
        
        # 查找同名/相似作品做对比（用于 A/B 测试）
        current_titles = {w.get("title", ""): w for w in current_works}
        
        for hf in history_files[:3]:  # 只对比最近 3 个文件
            summary = self.load_tracker_summary(hf)
            if not summary or not summary.get("works"):
                continue
            
            for hw in summary["works"]:
                h_title = hw.get("title", "")
                # 检查是否有相似标题（可能是 A/B 测试的不同版本）
                for c_title, c_work in current_titles.items():
                    # 标题相似度：共享超过 50% 的字符
                    if h_title and c_title:
                        common_chars = set(h_title) & set(c_title)
                        similarity = len(common_chars) / max(len(set(h_title)), len(set(c_title)))
                        if similarity > 0.5 and h_title != c_title:
                            comparison["work_comparisons"].append({
                                "current": {
                                    "title": c_title,
                                    "views": c_work.get("views"),
                                    "completion_rate": c_work.get("completion_rate"),
                                    "5s_completion": c_work.get("5s_completion"),
                                    "interaction_rate": c_work.get("interaction_rate"),
                                },
                                "historical": {
                                    "title": h_title,
                                    "date": summary["date"],
                                    "views": hw.get("views"),
                                    "completion_rate": hw.get("completion_rate"),
                                    "5s_completion": hw.get("5s_completion"),
                                    "interaction_rate": hw.get("interaction_rate"),
                                },
                            })
        
        return comparison

    def create_tracker_file(self, works: list[dict[str, Any]], summary: dict[str, Any]) -> Path:
        """生成 tracker_日期.md 文件，支持多平台数据合并展示.

        Args:
            works: 作品数据列表（可能来自多个平台）
            summary: 处理摘要

        Returns:
            生成的文件路径
        """
        now = datetime.now()
        filepath = self.get_tracker_filepath(now)

        # 按发布时间倒序排列
        works_list = sorted(works, key=lambda x: x.get("publish_time", ""), reverse=True)

        # 识别有哪些平台
        platforms = sorted(set(w.get("platform", "unknown") for w in works_list))
        platform_labels = {"douyin": "抖音", "xiaohongshu": "小红书", "unknown": "未知"}
        multi_platform = len(platforms) > 1

        # 计算整体统计
        total_views = sum(w.get("views", 0) or 0 for w in works_list)
        total_interactions = sum(w.get("total_interactions", 0) or 0 for w in works_list)

        valid_5s = [w.get("5s_completion", 0) for w in works_list if w.get("5s_completion")]
        valid_2s = [w.get("2s_bounce", 0) for w in works_list if w.get("2s_bounce")]
        valid_interaction = [w.get("interaction_rate", 0) for w in works_list if w.get("interaction_rate")]

        avg_5s = sum(valid_5s) / len(valid_5s) if valid_5s else 0
        avg_2s = sum(valid_2s) / len(valid_2s) if valid_2s else 0
        avg_interaction = sum(valid_interaction) / len(valid_interaction) if valid_interaction else 0

        # 分形式统计
        format_stats: dict[str, dict] = {}
        for w in works_list:
            fmt = w.get("format", "未知")
            if fmt not in format_stats:
                format_stats[fmt] = {"count": 0, "views": 0, "interactions": 0}
            format_stats[fmt]["count"] += 1
            format_stats[fmt]["views"] += w.get("views", 0) or 0
            format_stats[fmt]["interactions"] += w.get("total_interactions", 0) or 0

        # 平台标签
        platform_tag = " + ".join(platform_labels.get(p, p) for p in platforms)

        # 构建 Markdown 内容（遵循 vault/README.md 的 Frontmatter 规范）
        timestamp = now.strftime("%Y-%m-%d %H:%M:%S")
        lines = [
            "---",
            'type: "tracker"',
            'topic: "creation"',
            f'created: "{timestamp}"',
            f'modified: "{timestamp}"',
            'tags: ["tracker", "creation", "crafted"]',
            'origin: "crafted"',
            'source: "mcp"',
            'status: "active"',
            f'platforms: {platforms}',
            f"total_works: {len(works_list)}",
            f"total_views: {total_views}",
            f"avg_interaction: {avg_interaction:.2f}",
            "---",
            "",
            f"# 创作追踪 {now.strftime('%Y-%m-%d')}（{platform_tag}）",
            "",
            f"> 追踪时间: {now.strftime('%Y-%m-%d %H:%M')}",
            f"> 平台: {platform_tag}",
            "",
            "## 整体统计",
            "",
            "| 指标 | 数值 |",
            "|------|------|",
            f"| 作品总数 | {len(works_list)} |",
            f"| 总播放量 | {total_views} |",
            f"| 总互动数 | {total_interactions} |",
            f"| 平均 5s 完播率 | {avg_5s:.1f}% |" if valid_5s else "",
            f"| 平均 2s 跳出率 | {avg_2s:.1f}% |" if valid_2s else "",
            f"| 平均互动率 | {avg_interaction:.1f}% |",
        ]
        # 过滤空行
        lines = [l for l in lines if l is not None]

        # 分平台统计（仅多平台时显示）
        if multi_platform:
            lines.extend(["", "## 分平台统计", ""])
            lines.extend([
                "| 平台 | 作品数 | 总播放 | 总互动 | 平均互动率 |",
                "|------|--------|--------|--------|------------|",
            ])
            for plat in platforms:
                p_works = [w for w in works_list if w.get("platform") == plat]
                p_views = sum(w.get("views", 0) or 0 for w in p_works)
                p_interactions = sum(w.get("total_interactions", 0) or 0 for w in p_works)
                p_ir = [w.get("interaction_rate", 0) for w in p_works if w.get("interaction_rate")]
                p_avg_ir = sum(p_ir) / len(p_ir) if p_ir else 0
                lines.append(
                    f"| {platform_labels.get(plat, plat)} | {len(p_works)} | "
                    f"{p_views} | {p_interactions} | {p_avg_ir:.1f}% |"
                )

        lines.extend([
            "",
            "## 分形式统计",
            "",
            "| 形式 | 作品数 | 总播放 | 总互动 | 平均播放 |",
            "|------|--------|--------|--------|----------|",
        ])

        for fmt, stats in sorted(format_stats.items()):
            avg_views = stats["views"] / stats["count"] if stats["count"] > 0 else 0
            lines.append(f"| {fmt} | {stats['count']} | {stats['views']} | {stats['interactions']} | {avg_views:.0f} |")

        # 按平台分组展示作品明细
        if multi_platform:
            for plat in platforms:
                p_works = [w for w in works_list if w.get("platform") == plat]
                if not p_works:
                    continue
                plat_label = platform_labels.get(plat, plat)
                lines.extend([
                    "",
                    f"## {plat_label}作品明细（{len(p_works)} 条）",
                    "",
                ])
                self._append_works_table(lines, p_works, plat)
        else:
            lines.extend([
                "",
                "## 作品明细",
                "",
            ])
            self._append_works_table(lines, works_list, platforms[0] if platforms else "unknown")

        lines.extend([
            "",
            "## AI 深度分析",
            "",
            "> 以下内容由 AI 生成，调用 `save_tracker_analysis` 后填充。",
            "",
            "---",
            "",
            f"*自动生成于 {now.strftime('%Y-%m-%d %H:%M')}*",
        ])

        filepath.write_text("\n".join(lines), encoding="utf-8")
        return filepath

    def _append_works_table(
        self, lines: list[str], works: list[dict[str, Any]], platform: str
    ) -> None:
        """向 lines 追加作品明细表格.

        根据平台不同，展示不同的列。
        """
        is_douyin = platform == "douyin"
        is_xhs = platform == "xiaohongshu"

        if is_xhs:
            lines.extend([
                "| 发布时间 | 作品 | 形式 | 曝光 | 观看 | 封面点击率 | 互动率 | 健康 | 潜力 |",
                "|----------|------|------|------|------|------------|--------|------|------|",
            ])
        else:
            lines.extend([
                "| 发布时间 | 作品 | 形式 | 播放 | 完播率 | 5s完播 | 2s跳出 | 互动率 | 健康 | 潜力 |",
                "|----------|------|------|------|--------|--------|--------|--------|------|------|",
            ])

        def fmt_pct(v: Any) -> str:
            """格式化百分比值，None 时不带 % 号."""
            if v is None:
                return "-"
            if isinstance(v, float):
                return f"{v:.1f}%"
            return f"{v}%"

        def fmt_val(v: Any) -> str:
            if v is None:
                return "-"
            if isinstance(v, float):
                return f"{v:.1f}"
            return f"{v}"

        for w in works:
            health_icons = []
            h = w.get("health", {})
            if h.get("5s_completion") == "bad":
                health_icons.append("🔴5s")
            elif h.get("5s_completion") == "warning":
                health_icons.append("🟡5s")
            if h.get("2s_bounce") == "bad":
                health_icons.append("🔴2s")
            if h.get("completion_rate") == "bad":
                health_icons.append("🔴完播")
            if h.get("interaction_rate") == "good":
                health_icons.append("✅互动")

            health_str = " ".join(health_icons) if health_icons else "—"
            potential_str = "🌟" if w.get("potential", {}).get("has_potential") else "—"

            # 标题：去换行、截断
            title = w.get("title", "").replace("\n", " ").replace("\r", "")[:25]
            pub_time = w.get("publish_time", "")[:10]

            if is_xhs:
                lines.append(
                    f"| {pub_time} | {title} | {w.get('format', '-')} | "
                    f"{fmt_val(w.get('impressions'))} | {fmt_val(w.get('views'))} | "
                    f"{fmt_pct(w.get('cover_click_rate'))} | "
                    f"{fmt_pct(w.get('interaction_rate'))} | "
                    f"{health_str} | {potential_str} |"
                )
            else:
                lines.append(
                    f"| {pub_time} | {title} | {w.get('format', '-')} | {fmt_val(w.get('views'))} | "
                    f"{fmt_pct(w.get('completion_rate'))} | {fmt_pct(w.get('5s_completion'))} | "
                    f"{fmt_pct(w.get('2s_bounce'))} | {fmt_pct(w.get('interaction_rate'))} | "
                    f"{health_str} | {potential_str} |"
                )

    def append_analysis(self, filepath: Path, analysis_content: str) -> bool:
        """将 AI 分析内容追加到 tracker 文件.
        
        Args:
            filepath: tracker 文件路径
            analysis_content: AI 生成的分析内容
            
        Returns:
            是否成功
        """
        if not filepath.exists():
            return False
        
        content = filepath.read_text(encoding="utf-8")
        
        # 替换占位符
        placeholder = "> 以下内容由 AI 生成，调用 `save_tracker_analysis` 后填充。"
        if placeholder in content:
            content = content.replace(placeholder, analysis_content)
        else:
            # 如果没有占位符，追加到 AI 深度分析章节后
            analysis_section = "## AI 深度分析\n\n"
            if analysis_section in content:
                idx = content.find(analysis_section) + len(analysis_section)
                content = content[:idx] + analysis_content + "\n\n" + content[idx:]
            else:
                # 追加到文件末尾
                content = content.rstrip() + "\n\n## AI 深度分析\n\n" + analysis_content + "\n"
        
        filepath.write_text(content, encoding="utf-8")
        return True

    def _find_cross_platform_pairs(self, works: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """查找跨平台发布的同名/相似内容对比."""
        platforms: dict[str, list[dict[str, Any]]] = {}
        for w in works:
            plat = w.get("platform", "unknown")
            platforms.setdefault(plat, []).append(w)

        if len(platforms) < 2:
            return []

        pairs: list[dict[str, Any]] = []
        plat_keys = list(platforms.keys())

        for i, p1 in enumerate(plat_keys):
            for p2 in plat_keys[i + 1:]:
                for w1 in platforms[p1]:
                    t1 = w1.get("title", "")[:15]
                    for w2 in platforms[p2]:
                        t2 = w2.get("title", "")[:15]
                        if not t1 or not t2:
                            continue
                        common = set(t1) & set(t2)
                        sim = len(common) / max(len(set(t1)), len(set(t2)))
                        if sim > 0.6:
                            pairs.append({
                                "title_hint": t1,
                                p1: {
                                    "title": w1.get("title", "")[:30],
                                    "views": w1.get("views"),
                                    "interaction_rate": w1.get("interaction_rate"),
                                    "platform": p1,
                                },
                                p2: {
                                    "title": w2.get("title", "")[:30],
                                    "views": w2.get("views"),
                                    "interaction_rate": w2.get("interaction_rate"),
                                    "platform": p2,
                                },
                            })
        return pairs

    def _compute_platform_stats(self, works: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
        """分平台汇总统计."""
        stats: dict[str, dict[str, Any]] = {}
        for w in works:
            plat = w.get("platform", "unknown")
            if plat not in stats:
                stats[plat] = {
                    "count": 0, "views": 0, "interactions": 0,
                    "5s_completions": [], "2s_bounces": [], "interaction_rates": [],
                    "format_counts": {},
                }
            s = stats[plat]
            s["count"] += 1
            s["views"] += w.get("views", 0) or 0
            s["interactions"] += w.get("total_interactions", 0) or 0
            if w.get("5s_completion") is not None:
                s["5s_completions"].append(w["5s_completion"])
            if w.get("2s_bounce") is not None:
                s["2s_bounces"].append(w["2s_bounce"])
            if w.get("interaction_rate") is not None:
                s["interaction_rates"].append(w["interaction_rate"])
            fmt = w.get("format", "未知")
            s["format_counts"][fmt] = s["format_counts"].get(fmt, 0) + 1

        # 计算均值
        for s in stats.values():
            s["avg_views"] = round(s["views"] / s["count"], 1) if s["count"] else 0
            s["avg_5s"] = round(sum(s["5s_completions"]) / len(s["5s_completions"]), 1) if s["5s_completions"] else None
            s["avg_2s"] = round(sum(s["2s_bounces"]) / len(s["2s_bounces"]), 1) if s["2s_bounces"] else None
            s["avg_ir"] = round(sum(s["interaction_rates"]) / len(s["interaction_rates"]), 1) if s["interaction_rates"] else 0
            # 清理掉列表，只保留汇总
            del s["5s_completions"]
            del s["2s_bounces"]
            del s["interaction_rates"]

        return stats

    def process_raw_data(self, raw_text: str) -> dict[str, Any]:
        """处理原始文本数据（向后兼容，内部调用 process_data）."""
        return self.process_data(raw_text=raw_text)

    def process_data(
        self,
        raw_text: str | None = None,
        excel_dir: Path | None = None,
        recent_days: int = 14,
    ) -> dict[str, Any]:
        """处理创作数据，返回结构化结果供 AI 分析.

        支持两种输入方式：
        1. raw_text: 从媒体后台复制的原始文本（向后兼容）
        2. excel_dir: Excel 文件所在目录（优先）

        自动将作品分为「近期」和「早期」两组：
        - 近期（recent_days 天内）：完整展示、重点分析
        - 早期：只出现在汇总统计中，不逐条展示

        Args:
            raw_text: 从媒体后台复制的原始数据
            excel_dir: Excel 文件所在目录路径
            recent_days: 近期天数阈值，默认 14 天

        Returns:
            处理结果，包含解析后的数据、文件路径、横向对比数据
        """
        all_works: list[dict[str, Any]] = []
        platform_counts: dict[str, int] = {}

        # Excel 路径优先
        if excel_dir is not None:
            excel_dir = Path(excel_dir)
            excel_files = self.discover_excel_files(excel_dir)
            if not excel_files:
                return {
                    "success": False,
                    "error": f"在 {excel_dir} 下未发现可识别的 xlsx 文件",
                }
            for filepath, platform in excel_files:
                works = self.parse_excel_file(filepath, platform)
                platform_counts[platform] = len(works)
                all_works.extend(works)
        elif raw_text:
            # 原有文本解析路径
            works = self.parse_raw_data(raw_text)
            all_works.extend(works)
        else:
            # 默认扫描 export_tracker/ 目录
            default_dir = self.tracking_dir / "export_tracker"
            if default_dir.exists():
                excel_files = self.discover_excel_files(default_dir)
                if excel_files:
                    for filepath, platform in excel_files:
                        works = self.parse_excel_file(filepath, platform)
                        platform_counts[platform] = len(works)
                        all_works.extend(works)

            if not all_works:
                return {
                    "success": False,
                    "error": "未提供数据。请传入 raw_text 或将 Excel 放到 export_tracker/ 目录",
                }

        if not all_works:
            return {
                "success": False,
                "error": "未能解析出任何作品数据，请检查输入格式",
                "raw_preview": (raw_text or "")[:500],
            }

        results = []
        potential_works = []

        for work in all_works:
            # 计算衍生指标
            work = self.calculate_metrics(work)

            # 评估健康度
            health = self.evaluate_health(work)
            work["health"] = health

            # 评估潜力
            potential = self.assess_potential(work, health)
            work["potential"] = potential

            results.append(work)

            if potential.get("has_potential"):
                potential_works.append({
                    "title": work.get("title"),
                    "platform": work.get("platform", "unknown"),
                    "reasons": potential.get("reasons"),
                    "suggested_actions": potential.get("suggested_actions"),
                })

        # 获取历史数据做横向对比
        comparison = self.get_historical_comparison(results)

        # 按近期/早期分组
        cutoff = datetime.now()
        try:
            from datetime import timedelta
            cutoff = cutoff - timedelta(days=recent_days)
        except Exception:
            pass

        cutoff_str = cutoff.strftime("%Y-%m-%d")
        recent_works = []
        older_works = []
        for w in results:
            pub = w.get("publish_time", "")[:10]
            if pub >= cutoff_str:
                recent_works.append(w)
            else:
                older_works.append(w)

        # 跨平台同内容对比
        cross_platform = self._find_cross_platform_pairs(recent_works)

        # 分平台汇总统计（供 AI 分析用）
        platform_stats = self._compute_platform_stats(results)

        # 生成 tracker 文件
        summary = {
            "total": len(all_works),
            "recent_count": len(recent_works),
            "older_count": len(older_works),
            "potential_count": len(potential_works),
            "platform_counts": platform_counts,
            "recent_days": recent_days,
        }

        tracker_filepath = self.create_tracker_file(results, summary)

        return {
            "success": True,
            "summary": summary,
            "works": results,
            "recent_works": recent_works,
            "older_works": older_works,
            "potential_works": potential_works,
            "benchmarks": HEALTH_BENCHMARKS,
            "tracker_file": str(tracker_filepath),
            "comparison": comparison,
            "cross_platform": cross_platform,
            "platform_stats": platform_stats,
        }
