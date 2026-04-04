"""飞书推送工具（lark-cli）."""
from __future__ import annotations

def register(mcp, get_config, get_manager):
    from ts.tools._helpers import _get_role_engine

    def _engine():
        return _get_role_engine(get_config)

    @mcp.tool()
    async def send_lark_message(
        content: str,
        msg_type: str = "markdown",
    ) -> str:
        """发送飞书消息给自己（通过 lark-cli）.

        用于推送提醒、简报、进度更新等消息到飞书。默认 markdown 格式（支持加粗、列表等富文本）。

        Args:
            content: 消息内容
            msg_type: 消息类型 text | markdown（默认 markdown）
        """
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            result = engine.send_lark_message(content, msg_type)
            if "error" in result:
                return f"❌ {result['error']}"

            return f"""{result['message']}

    📝 内容预览: {result.get('content_preview', '')}"""
        except Exception as e:
            return f"❌ 飞书消息发送失败: {type(e).__name__}: {e}"


    @mcp.tool()
    async def push_daily_briefing() -> str:
        """推送每日简报到飞书.

        自动读取待办任务、习惯清单、昨日焦点，组装 Markdown 卡片推送到飞书。
        适合每天早上 9 点调用。
        """
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            result = engine.push_daily_briefing()
            if "error" in result:
                return f"❌ {result['error']}"

            return f"""{result['message']}

    💡 每日简报已推送到飞书。"""
        except Exception as e:
            return f"❌ 每日简报推送失败: {type(e).__name__}: {e}"


    @mcp.tool()
    async def push_evening_reminder() -> str:
        """推送晚间日记提醒到飞书.

        检查今日日记是否已创建、反思是否已写，推送个性化提醒。
        适合每天晚上 10 点调用。
        """
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            result = engine.push_evening_reminder()
            if "error" in result:
                return f"❌ {result['error']}"

            return f"""{result['message']}

    💡 晚间提醒已推送到飞书。"""
        except Exception as e:
            return f"❌ 晚间提醒推送失败: {type(e).__name__}: {e}"


    @mcp.tool()
    async def create_lark_task(
        title: str,
        due_date: str = "",
        notes: str = "",
    ) -> str:
        """创建飞书任务（带提醒）.

        在飞书任务中心创建新任务，支持设置截止日期和备注。

        Args:
            title: 任务标题
            due_date: 截止日期（YYYY-MM-DD 格式，可选）
            notes: 任务备注（可选）
        """
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            result = engine.create_lark_task(title, due_date, notes)
            if "error" in result:
                return f"❌ {result['error']}"

            lines = [result["message"]]
            if due_date:
                lines.append(f"📅 截止日期: {due_date}")
            if notes:
                lines.append(f"📝 备注: {notes}")
            return "\n".join(lines)
        except Exception as e:
            return f"❌ 飞书任务创建失败: {type(e).__name__}: {e}"