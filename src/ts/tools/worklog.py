"""工作日志."""
from __future__ import annotations
from pathlib import Path

def register(mcp, get_config, get_manager):
    from ts.tools._helpers import WORKLOG_SKILL_DIR

    def _get_worklog_manager():
        try:
            from worklog_manager import WorklogManager
        except ImportError:
            import importlib.util
            path = WORKLOG_SKILL_DIR / "worklog_manager.py"
            if not path.exists():
                raise ImportError("无法加载 worklog_manager 模块")
            spec = importlib.util.spec_from_file_location("worklog_manager", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            WorklogManager = module.WorklogManager
        config = get_config()
        worklog_dir = Path(config.sync.context_dir) / "crafted" / "work" / "worklog"
        return WorklogManager(worklog_dir)

    @mcp.tool()
    async def create_worklog(content: str = "") -> str:
        """生成今日工作日志.

        Args:
            content: 可选的初始内容
        """
        try:
            manager = _get_worklog_manager()
            msg, filepath = manager.create_worklog(content)
            return f"{msg}\n💾 文件: {filepath}"
        except Exception as e:
            return f"创建失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def append_worklog(content: str, section: str | None = None) -> str:
        """追加内容到今日工作日志.

        Args:
            content: 已格式化的内容
            section: 目标章节名
        """
        try:
            manager = _get_worklog_manager()
            if section:
                msg, filepath = manager.append_to_section(content, section)
            else:
                msg, filepath = manager.append_worklog(content)
            return f"{msg}\n💾 文件: {filepath}" if filepath else msg
        except Exception as e:
            return f"追加失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def rebuild_worklog_index() -> str:
        """重建工作日志索引."""
        try:
            manager = _get_worklog_manager()
            msg, filepath = manager.rebuild_index()
            return f"{msg}\n💾 索引: {filepath}"
        except Exception as e:
            return f"重建失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def auto_worklog(summary: str) -> str:
        """自动记录工作日志（供 Claude Code Stop Hook 等自动化场景调用）.

        接收一段自由文本摘要，自动创建当日日志（如不存在）并智能分类写入。
        与 append_worklog 的区别：本工具面向自动化场景，会自动处理日志不存在的情况，
        并在摘要前添加时间戳标记。

        Args:
            summary: 本次工作的自由文本摘要，可包含多段内容。
                     工具会自动按关键词分类到对应章节。
        """
        try:
            import subprocess as _sp
            from datetime import datetime as _dt

            manager = _get_worklog_manager()

            # 确保今日日志存在
            date_str, weekday = manager.get_real_date()
            year, month, _ = date_str.split("-")
            filename = f"{date_str}-{weekday}.md"
            filepath = manager.worklog_dir / year / month / filename
            if not filepath.exists():
                manager.create_worklog()

            # 添加时间戳标记
            try:
                result = _sp.run(
                    ["date", "+%H:%M"], capture_output=True, text=True, timeout=5,
                )
                time_str = result.stdout.strip() if result.returncode == 0 else _dt.now().strftime("%H:%M")
            except Exception:
                time_str = _dt.now().strftime("%H:%M")

            timestamped = f"**[{time_str} 自动记录]**\n{summary}"

            # 智能追加
            msg, fpath = manager.append_worklog(timestamped)
            return f"{msg}\n💾 文件: {fpath}"
        except Exception as e:
            return f"自动记录失败: {type(e).__name__}: {e}"
