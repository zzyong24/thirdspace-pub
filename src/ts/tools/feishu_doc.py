"""飞书文档."""
from __future__ import annotations

def register(mcp, get_config, get_manager):
    from ts.tools._helpers import _get_feishu_engine

    @mcp.tool()
    async def feishu_read_doc(doc_url: str) -> str:
        """读取飞书文档内容.

        Args:
            doc_url: 飞书文档 URL 或 document_id
        """
        try:
            engine = _get_feishu_engine()
            if engine is None:
                return "❌ 飞书未配置，请在 config.yaml 中填入 app_id 和 app_secret"
            result = engine.get_doc_content(doc_url)
            return f"""📄 标题: {result['title']}
🆔 文档 ID: {result['document_id']}

{result['plain_text']}"""
        except Exception as e:
            return f"❌ 读取失败: {type(e).__name__}: {e}"
