"""互联网趋势研究工具."""
from __future__ import annotations
import json

def register(mcp, get_config, get_manager):
    from ts.tools._helpers import _get_role_engine

    def _engine():
        return _get_role_engine(get_config)

    @mcp.tool()
    async def research_trend(
        topic: str,
        days: int = 30,
    ) -> str:
        """研究互联网趋势（调用 last30days-skill 多源并行搜索）.

        跨 Reddit、X、YouTube、HackerNews 等多个来源搜索最近的讨论和趋势。
        适用于：营销找热点、产品做竞品调研、商业看市场趋势。

        Args:
            topic: 研究主题（如 "AI agent framework"、"Obsidian 插件"）
            days: 回溯天数（默认 30，最大 90）
        """
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            result = engine.research_trend(topic, min(days, 90))
            if "error" in result:
                return f"❌ {result['error']}"

            lines = [result["message"], ""]
            lines.append(f"🔍 主题: {result['topic']}")
            lines.append(f"📅 回溯: {result['days']} 天")
            lines.append("")

            if "result" in result:
                # JSON 结构化结果
                import json
                lines.append("## 研究结果")
                lines.append("")
                lines.append("```json")
                lines.append(json.dumps(result["result"], ensure_ascii=False, indent=2)[:8000])
                lines.append("```")
            elif "result_text" in result:
                # 纯文本结果
                lines.append("## 研究结果")
                lines.append("")
                lines.append(result["result_text"][:8000])

            return "\n".join(lines)
        except Exception as e:
            return f"❌ 趋势研究失败: {type(e).__name__}: {e}"