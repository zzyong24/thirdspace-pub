"""AI 上下文索引自维护."""
from __future__ import annotations
from pathlib import Path

def register(mcp, get_config, get_manager):

    @mcp.tool()
    async def update_ai_context(section: str = "all") -> str:
        """更新 AI 上下文索引文件（纯 IO 工具）.

        扫描 vault 文件系统，自动刷新 ai-context/ 下的索引文件。
        只更新统计数据和路径信息，不覆盖手写的智能内容（profile.md 静态区）。

        Args:
            section: 更新范围
                - "profile": 只更新 profile.md 的动态区（内容统计、最近关注方向）
                - "vault-map": 重新扫描目录结构，重新生成 vault-map.md
                - "scenes": 校验场景文件中引用的路径是否仍然存在
                - "all": 执行以上全部操作
        """
        try:
            from ai_context_updater import AIContextUpdater
            config = get_config()
            updater = AIContextUpdater(space_dir=Path(config.sync.context_dir), flux_dir=Path(config.sync.raw_dir))
            if section == "profile": return updater.update_profile_dynamic()
            elif section == "vault-map": return updater.update_vault_map()
            elif section == "scenes":
                invalid = updater.validate_scenes()
                if invalid: return f"⚠️ 发现 {len(invalid)} 个失效路径：\n" + "\n".join(f"  - {p}" for p in invalid)
                return "✅ 场景文件路径全部有效"
            elif section == "all": return updater.update_all()
            else: return f"❌ 未知的 section: {section}，可选值：profile | vault-map | scenes | all"
        except Exception as e:
            return f"❌ 更新失败: {type(e).__name__}: {e}"
