"""多角色 AI 协作系统."""
from __future__ import annotations
import json

def register(mcp, get_config, get_manager):
    from ts.tools._helpers import _get_role_engine

    def _engine():
        return _get_role_engine(get_config)

    @mcp.tool()
    async def activate_role(role_name: str) -> str:
        """切换当前 AI 角色，加载对应的 System Prompt 和知识背景.

        可用角色：marketing（营销）、product（产品）、tech（技术）、business（商业）、operations（运营）、strategist（战略参谋）

        Args:
            role_name: 角色名称 marketing | product | tech | business | operations | strategist
        """
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            result = engine.activate_role(role_name)
            if "error" in result:
                return f"❌ {result['error']}\n可用角色: {', '.join(result.get('available_roles', []))}"

            # 构建知识背景摘要
            knowledge = result.get("knowledge_summary", {})
            knowledge_lines = []
            for dir_name, info in knowledge.items():
                if info.get("exists"):
                    recent = info.get("recent", [])
                    recent_names = ", ".join(f["name"] for f in recent[:3]) if recent else "暂无"
                    knowledge_lines.append(f"  - `{dir_name}/`: {info['count']} 个文件（最近：{recent_names}）")

            knowledge_str = "\n".join(knowledge_lines) if knowledge_lines else "  （无知识目录）"
            tools_str = ", ".join(f"`{t}`" for t in result.get("tools", []))

            return f"""{result['message']}

    ## System Prompt
    {result.get('system_prompt', '（无）')}

    ## 可用工具
    {tools_str}

    ## 知识背景
    {knowledge_str}"""
        except Exception as e:
            return f"❌ 角色切换失败: {type(e).__name__}: {e}"


    @mcp.tool()
    async def list_roles() -> str:
        """列出所有可用的 AI 角色及其状态."""
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            roles = engine.list_roles()
            if not roles:
                return "⚠️ 未找到任何角色定义"

            lines = ["## 可用角色", ""]
            lines.append("| 角色 | 名称 | 描述 | 工具数 | 状态 |")
            lines.append("|------|------|------|--------|------|")
            for r in roles:
                status = "🟢 激活" if r.get("is_active") else "⚪"
                tools_count = len(r.get("tools", []))
                lines.append(f"| `{r['name']}` | {r['display_name']} | {r['description'][:30]} | {tools_count} | {status} |")

            lines.append("")
            lines.append("💡 使用 `activate_role(role_name)` 切换角色")
            return "\n".join(lines)
        except Exception as e:
            return f"❌ 获取角色列表失败: {type(e).__name__}: {e}"


    @mcp.tool()
    async def role_context(role_name: str) -> str:
        """获取角色的完整上下文 — 知识库摘要、最近产出、待办事项.

        Args:
            role_name: 角色名称
        """
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            ctx = engine.get_role_context(role_name)
            if "error" in ctx:
                return f"❌ {ctx['error']}"

            lines = [f"## {ctx.get('display_name', role_name)} — 完整上下文", ""]

            # System Prompt
            lines.append("### System Prompt")
            lines.append(ctx.get("system_prompt", "（无）")[:500])
            lines.append("")

            # 知识背景
            lines.append("### 知识背景")
            for dir_name, info in ctx.get("knowledge", {}).items():
                if info.get("exists"):
                    lines.append(f"- `{dir_name}/`: {info['count']} 个文件")
                else:
                    lines.append(f"- `{dir_name}/`: 📁 目录不存在")
            lines.append("")

            # 最近产出
            outputs = ctx.get("recent_outputs", [])
            lines.append(f"### 最近产出（{len(outputs)} 个）")
            for o in outputs[:5]:
                lines.append(f"- {o.get('title', o['name'])} (`{o['path']}`)")
            lines.append("")

            # 待办
            actions = ctx.get("pending_actions", [])
            lines.append(f"### 待办事项（{len(actions)} 个）")
            for a in actions[:5]:
                lines.append(f"- [ ] {a['title']}")

            return "\n".join(lines)
        except Exception as e:
            return f"❌ 获取角色上下文失败: {type(e).__name__}: {e}"


    # ─── 营销角色工具 ─────────────────────────────────────────────


    @mcp.tool()
    async def draft_content(
        topic: str,
        platform: str = "xiaohongshu",
        style: str = "痛点先行",
    ) -> str:
        """为指定平台生成内容草稿 — 自动从 vault 检索素材，按平台格式要求组织.

        AI 收到素材后生成最终内容，再调用 save_draft_content 保存。

        Args:
            topic: 内容主题（如 "灵犀 Harness 模式"）
            platform: 目标平台 xiaohongshu | douyin | bilibili | jike
            style: 风格 痛点先行 | 故事驱动 | 数据说话 | 教程型
        """
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            result = engine.draft_content(topic, platform, style)
            materials = result.get("materials", {})
            matched = materials.get("matched_files", [])
            spec = result.get("platform_spec", {})

            lines = [f"## 📋 内容草稿准备 — {topic}", ""]
            lines.append(f"**平台**: {spec.get('name', platform)}")
            lines.append(f"**风格**: {style}")
            lines.append(f"**输出路径**: `{result['output_path']}`")
            lines.append("")

            # 平台规范
            lines.append("### 平台格式要求")
            lines.append(f"- 标题上限: {spec.get('title_max', '无限制')} 字")
            lines.append(f"- 正文上限: {spec.get('body_max', '无限制')} 字")
            lines.append(f"- 标签数: {spec.get('tags_count', '不限')}")
            lines.append(f"- 图片数: {spec.get('image_count', '不限')}，比例 {spec.get('image_ratio', '自由')}")
            lines.append(f"- 💡 {spec.get('tips', '')}")
            lines.append("")

            # 素材
            lines.append(f"### 相关素材（{len(matched)} 个匹配 / {materials.get('total_scanned', 0)} 个扫描）")
            for m in matched[:10]:
                lines.append(f"\n#### {m['title']}")
                lines.append(f"📄 `{m['path']}`")
                for excerpt in m.get("relevant_excerpts", [])[:2]:
                    lines.append(f"> {excerpt[:200]}")

            lines.append("")
            lines.append("---")
            lines.append(f"📝 请根据以上素材和平台要求，用 **{style}** 风格生成内容。")
            lines.append(f"生成后请调用 `save_draft_content` 保存到 `{result['output_path']}`")

            return "\n".join(lines)
        except Exception as e:
            return f"❌ 内容草稿准备失败: {type(e).__name__}: {e}"


    @mcp.tool()
    async def save_draft_content(
        output_path: str,
        title: str,
        content: str,
        platform: str,
        tags: str = "",
    ) -> str:
        """保存 AI 生成的内容草稿到文件.

        Args:
            output_path: 输出文件路径（由 draft_content 返回）
            title: 内容标题
            content: 内容正文（Markdown 格式）
            platform: 目标平台
            tags: 标签，逗号分隔（如 "AI工具,效率,个人成长"）
        """
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            tag_list = [t.strip() for t in tags.split(",") if t.strip()] if tags else []
            filepath = engine.save_draft_content(output_path, title, content, platform, tag_list)
            return f"✅ 内容草稿已保存\n📄 文件: `{filepath}`\n\n💡 下一步：\n1. 调用 `diagnose_hook` 检查开头钩子质量\n2. 调用 `generate_role_image` 生成配图\n3. 调用 `publish_reminder` 创建发布提醒"
        except Exception as e:
            return f"❌ 保存失败: {type(e).__name__}: {e}"


    @mcp.tool()
    async def diagnose_hook(content: str) -> str:
        """诊断内容开头的钩子质量 — 基于 dbskill 钩子诊断方法论.

        返回诊断框架（停留力/共鸣感/承诺感），由 AI 完成评分和改进建议。

        Args:
            content: 待诊断的内容文本（传入完整文案或前 3 段）
        """
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            result = engine.diagnose_hook(content)

            lines = ["## 🔍 钩子诊断", ""]
            lines.append(f"### 钩子区域（前 3 行）")
            lines.append(f"```\n{result['hook_text']}\n```")
            lines.append("")

            lines.append("### 诊断维度")
            for criterion in result.get("criteria", []):
                lines.append(f"\n#### {criterion['name']}（{criterion['scoring']}）")
                lines.append(f"*{criterion['description']}*")
                lines.append("")
                for cp in criterion.get("check_points", []):
                    lines.append(f"- [ ] {cp}")

            lines.append("")
            lines.append("### ❌ 反面模式")
            for ap in result.get("anti_patterns", []):
                lines.append(f"- {ap}")

            lines.append("")
            lines.append("### ✅ 好的模式")
            for gp in result.get("good_patterns", []):
                lines.append(f"- {gp}")

            lines.append("")
            lines.append("---")
            lines.append("📝 请根据以上框架，对钩子质量打分（每项 1-10 分），并给出具体的改进建议。")

            return "\n".join(lines)
        except Exception as e:
            return f"❌ 钩子诊断失败: {type(e).__name__}: {e}"


    @mcp.tool()
    async def generate_role_image(
        markdown_content: str,
        export_format: str = "xhs",
        cover_title: str | None = None,
        cover_subtitle: str | None = None,
        output_dir: str | None = None,
    ) -> str:
        """为营销内容生成精美图片 — 调用 mkd2pic 无头浏览器渲染.

        支持 xhs（小红书 3:4）、pyq（朋友圈 9:16）、free 三种格式。
        图片默认保存到 crafted/content-queue/images/。

        Args:
            markdown_content: 要渲染的 Markdown 内容
            export_format: 图片格式 xhs | pyq | free
            cover_title: 封面主标题（可选）
            cover_subtitle: 封面副标题（可选）
            output_dir: 自定义输出目录（可选）
        """
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            result = engine.generate_role_image(
                markdown_content=markdown_content,
                export_format=export_format,
                cover_title=cover_title,
                cover_subtitle=cover_subtitle,
                output_dir=output_dir,
            )

            if "error" in result:
                hint = result.get("hint", "")
                return f"❌ {result['error']}\n{hint}"

            files = result.get("files", [])
            file_list = "\n".join(f"  📄 {f}" for f in files)
            return f"""✅ 图片生成成功！共 {result['count']} 张

    {file_list}

    📁 输出目录: `{result['output_dir']}`
    📐 格式: {result['format']}

    💡 下一步：调用 `publish_reminder` 创建发布提醒"""
        except Exception as e:
            return f"❌ 图片生成失败: {type(e).__name__}: {e}"


    @mcp.tool()
    async def publish_reminder(
        content_path: str,
        platform: str,
        scheduled_time: str = "",
        notes: str = "",
    ) -> str:
        """创建内容发布提醒 — 写入 todos.md 的高优先级待办.

        Args:
            content_path: 待发布内容的文件路径
            platform: 目标平台 xiaohongshu | douyin | bilibili | jike
            scheduled_time: 建议发布时间（如 "2026-03-30 18:00"）
            notes: 备注
        """
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            result = engine.publish_reminder(content_path, platform, scheduled_time, notes)
            return f"""{result['message']}

    📄 待办文件: `{result['file']}`
    📋 内容路径: `{result['content_path']}`
    📱 平台: {result['platform']}
    ⏰ 建议时间: {result['scheduled_time']}

    📣 请在 Obsidian 中查看待办，审核内容后手动发布。"""
        except Exception as e:
            return f"❌ 创建发布提醒失败: {type(e).__name__}: {e}"


    # ─── 产品角色工具 ─────────────────────────────────────────────


    @mcp.tool()
    async def draft_product_spec(
        product_name: str,
        feature_description: str = "",
    ) -> str:
        """收集产品规格文档所需的上下文，提供 PRD 模板和相关素材.

        AI 收到素材后生成产品规格文档，再调用 save_product_spec 保存。

        Args:
            product_name: 产品名称（如 "灵犀"、"ThirdSpace"）
            feature_description: 功能描述（可选）
        """
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            result = engine.draft_product_spec(product_name, feature_description)
            materials = result.get("materials", {})
            matched = materials.get("matched_files", [])
            roadmap = result.get("roadmap_files", [])

            lines = [f"## 📋 产品规格准备 — {product_name}", ""]
            if feature_description:
                lines.append(f"**功能描述**: {feature_description}")
            lines.append(f"**输出路径**: `{result['output_path']}`")
            lines.append("")

            # 相关素材
            lines.append(f"### 相关素材（{len(matched)} 个）")
            for m in matched[:8]:
                lines.append(f"- {m['title']} (`{m['path']}`)")
            lines.append("")

            # Roadmap
            if roadmap:
                lines.append(f"### 现有 Roadmap（{len(roadmap)} 个）")
                for r in roadmap:
                    lines.append(f"- `{r['path']}`")
                    lines.append(f"  ```\n  {r['preview'][:200]}\n  ```")
                lines.append("")

            # PRD 模板
            lines.append("### PRD 模板")
            lines.append("```markdown")
            lines.append(result.get("prd_template", ""))
            lines.append("```")
            lines.append("")
            lines.append("---")
            lines.append("📝 请基于以上素材填充 PRD 模板。完成后调用 `save_product_spec` 保存。")

            return "\n".join(lines)
        except Exception as e:
            return f"❌ 产品规格准备失败: {type(e).__name__}: {e}"


    @mcp.tool()
    async def save_product_spec(output_path: str, content: str) -> str:
        """保存产品规格文档.

        Args:
            output_path: 输出文件路径（由 draft_product_spec 返回）
            content: 完整的产品规格文档内容（Markdown）
        """
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            filepath = engine.save_product_spec(output_path, content)
            return f"✅ 产品规格文档已保存\n📄 文件: `{filepath}`"
        except Exception as e:
            return f"❌ 保存失败: {type(e).__name__}: {e}"


    @mcp.tool()
    async def gather_user_feedback(product_name: str, days: int = 30) -> str:
        """从 vault 中收集指定产品的用户反馈.

        扫描 tracker/、reflections/、market/ 中与产品相关的反馈内容。

        Args:
            product_name: 产品名称
            days: 回溯天数（默认 30）
        """
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            result = engine.gather_user_feedback(product_name, days)
            feedbacks = result.get("feedbacks", [])

            lines = [f"## 📊 用户反馈 — {product_name}（近 {days} 天）", ""]
            lines.append(f"**共找到**: {result['total_found']} 条相关反馈")
            lines.append("")

            for fb in feedbacks[:15]:
                lines.append(f"### {fb['title']}")
                lines.append(f"📄 `{fb['path']}` | {fb['mtime'][:10]}")
                lines.append(f"> {fb['preview'][:200]}")
                lines.append("")

            if not feedbacks:
                lines.append("暂无相关反馈。")

            lines.append("---")
            lines.append("📝 请分析以上反馈，聚类痛点并排序需求优先级。")

            return "\n".join(lines)
        except Exception as e:
            return f"❌ 收集反馈失败: {type(e).__name__}: {e}"


    @mcp.tool()
    async def update_roadmap(
        product_name: str,
        milestone: str,
        status: str,
        notes: str = "",
    ) -> str:
        """更新产品 Roadmap 进度.

        Args:
            product_name: 产品名称
            milestone: 里程碑名称
            status: 状态 planned | in_progress | done | blocked
            notes: 备注
        """
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            result = engine.update_roadmap(product_name, milestone, status, notes)
            return f"""{result['message']}

    📄 文件: `{result['file']}`"""
        except Exception as e:
            return f"❌ 更新 Roadmap 失败: {type(e).__name__}: {e}"


    # ─── 商业角色工具 ─────────────────────────────────────────────


    @mcp.tool()
    async def revenue_report(period: str = "monthly") -> str:
        """收集收入报告数据 — 从 vault 扫描商业和追踪数据.

        AI 收到数据后生成报告，再调用 save_business_doc 保存。

        Args:
            period: 报告周期 weekly | monthly | quarterly
        """
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            result = engine.revenue_report(period)
            data_files = result.get("data_files", [])

            lines = [f"## 📊 收入报告准备 — {period}", ""]
            lines.append(f"**周期**: {result['days']} 天")
            lines.append(f"**数据文件**: {len(data_files)} 个")
            lines.append(f"**输出路径**: `{result['output_path']}`")
            lines.append("")

            for df in data_files[:10]:
                lines.append(f"### {df['title']}")
                lines.append(f"📄 `{df['path']}`")
                lines.append(f"> {df['preview'][:200]}")
                lines.append("")

            lines.append("### 报告模板")
            lines.append("```markdown")
            lines.append(result.get("report_template", ""))
            lines.append("```")
            lines.append("")
            lines.append("---")
            lines.append("📝 请基于数据填充报告模板。完成后调用 `save_business_doc` 保存。")

            return "\n".join(lines)
        except Exception as e:
            return f"❌ 收入报告准备失败: {type(e).__name__}: {e}"


    @mcp.tool()
    async def pricing_analysis(product_name: str) -> str:
        """收集定价分析数据 — 从 vault 搜索竞品和定价相关信息.

        Args:
            product_name: 产品名称
        """
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            result = engine.pricing_analysis(product_name)
            materials = result.get("materials", {})
            matched = materials.get("matched_files", [])
            pricing_files = result.get("pricing_files", [])

            lines = [f"## 💰 定价分析准备 — {product_name}", ""]
            lines.append(f"**输出路径**: `{result['output_path']}`")
            lines.append("")

            if matched:
                lines.append(f"### 产品素材（{len(matched)} 个）")
                for m in matched[:5]:
                    lines.append(f"- {m['title']} (`{m['path']}`)")
                lines.append("")

            if pricing_files:
                lines.append(f"### 定价历史文件（{len(pricing_files)} 个）")
                for pf in pricing_files:
                    lines.append(f"- `{pf['path']}`")
                lines.append("")

            lines.append("### 定价分析模板")
            lines.append("```markdown")
            lines.append(result.get("pricing_template", ""))
            lines.append("```")
            lines.append("")
            lines.append("---")
            lines.append("📝 请基于数据完成定价分析。完成后调用 `save_business_doc` 保存。")

            return "\n".join(lines)
        except Exception as e:
            return f"❌ 定价分析准备失败: {type(e).__name__}: {e}"


    @mcp.tool()
    async def conversion_funnel(product_name: str) -> str:
        """收集转化漏斗分析数据.

        Args:
            product_name: 产品名称
        """
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            result = engine.conversion_funnel(product_name)
            materials = result.get("materials", {})
            matched = materials.get("matched_files", [])

            lines = [f"## 📊 转化漏斗分析 — {product_name}", ""]
            lines.append(f"**输出路径**: `{result['output_path']}`")
            lines.append("")

            if matched:
                lines.append(f"### 相关素材（{len(matched)} 个）")
                for m in matched[:5]:
                    lines.append(f"- {m['title']} (`{m['path']}`)")
                lines.append("")

            lines.append("### 漏斗分析模板")
            lines.append("```markdown")
            lines.append(result.get("funnel_template", ""))
            lines.append("```")
            lines.append("")
            lines.append("---")
            lines.append("📝 请基于数据完成漏斗分析。完成后调用 `save_business_doc` 保存。")

            return "\n".join(lines)
        except Exception as e:
            return f"❌ 漏斗分析准备失败: {type(e).__name__}: {e}"


    @mcp.tool()
    async def save_business_doc(output_path: str, content: str) -> str:
        """保存商业分析文档（收入报告、定价分析、漏斗分析等）.

        Args:
            output_path: 输出文件路径（由 revenue_report/pricing_analysis/conversion_funnel 返回）
            content: 完整的文档内容（Markdown）
        """
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            filepath = engine.save_business_doc(output_path, content)
            return f"✅ 商业文档已保存\n📄 文件: `{filepath}`"
        except Exception as e:
            return f"❌ 保存失败: {type(e).__name__}: {e}"


    # ─── 技术角色工具 ─────────────────────────────────────────────


    @mcp.tool()
    async def tech_spec(feature_name: str, context: str = "") -> str:
        """收集技术方案文档所需的上下文 — 搜索相关技术文档和代码.

        AI 收到上下文后生成技术方案，再调用 save_tech_spec 保存。

        Args:
            feature_name: 功能名称
            context: 额外的上下文信息（如产品规格文档内容）
        """
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            result = engine.tech_spec(feature_name, context)
            materials = result.get("materials", {})
            matched = materials.get("matched_files", [])
            dev_files = result.get("dev_files", [])

            lines = [f"## 🔧 技术方案准备 — {feature_name}", ""]
            lines.append(f"**输出路径**: `{result['output_path']}`")
            if context:
                lines.append(f"**上下文**: {context[:200]}")
            lines.append("")

            if matched:
                lines.append(f"### 相关素材（{len(matched)} 个）")
                for m in matched[:5]:
                    lines.append(f"- {m['title']} (`{m['path']}`)")
                lines.append("")

            if dev_files:
                lines.append(f"### 现有技术文档（{len(dev_files)} 个）")
                for df in dev_files:
                    lines.append(f"- `{df['path']}`")
                lines.append("")

            lines.append("### 技术方案模板")
            lines.append("```markdown")
            lines.append(result.get("tech_template", ""))
            lines.append("```")
            lines.append("")
            lines.append("---")
            lines.append("📝 请基于素材完成技术方案。完成后调用 `save_tech_spec` 保存。")

            return "\n".join(lines)
        except Exception as e:
            return f"❌ 技术方案准备失败: {type(e).__name__}: {e}"


    @mcp.tool()
    async def save_tech_spec(output_path: str, content: str) -> str:
        """保存技术方案文档.

        Args:
            output_path: 输出文件路径（由 tech_spec 返回）
            content: 完整的技术方案内容（Markdown）
        """
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            filepath = engine.save_tech_spec(output_path, content)
            return f"✅ 技术方案已保存\n📄 文件: `{filepath}`"
        except Exception as e:
            return f"❌ 保存失败: {type(e).__name__}: {e}"


    # ─── 运营角色工具 ─────────────────────────────────────────────


    @mcp.tool()
    async def user_insights(product_name: str = "", days: int = 14) -> str:
        """汇总用户运营数据 — 从 tracker/market/content-queue 扫描.

        Args:
            product_name: 产品名称（空则扫描所有）
            days: 回溯天数
        """
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            result = engine.user_insights(product_name, days)
            data_files = result.get("data_files", [])

            lines = [f"## 📊 用户洞察 — {result['product_name']}（近 {days} 天）", ""]
            lines.append(f"**数据文件**: {result['total_found']} 个")
            lines.append("")

            for df in data_files[:15]:
                lines.append(f"### {df['title']}")
                lines.append(f"📄 `{df['path']}` | 来源: `{df['source_dir']}`")
                lines.append(f"> {df['preview'][:200]}")
                lines.append("")

            if not data_files:
                lines.append("暂无相关运营数据。")

            lines.append("---")
            lines.append("📝 请分析以上数据，提取用户行为模式和运营建议。")

            return "\n".join(lines)
        except Exception as e:
            return f"❌ 获取用户洞察失败: {type(e).__name__}: {e}"


    @mcp.tool()
    async def community_digest(days: int = 7) -> str:
        """生成社群动态摘要 — 汇总已发布内容和追踪数据.

        Args:
            days: 回溯天数
        """
        try:
            engine = _engine()
            if engine is None:
                return "❌ 无法加载角色引擎"

            result = engine.community_digest(days)
            published = result.get("published_content", [])
            tracker = result.get("tracker_data", [])

            lines = [f"## 📊 社群动态摘要（近 {days} 天）", ""]

            lines.append(f"### 已发布内容（{result['published_count']} 条）")
            if published:
                lines.append("| 内容 | 平台 | 日期 |")
                lines.append("|------|------|------|")
                for p in published[:10]:
                    lines.append(f"| {p['title'][:30]} | {p['platform']} | {p['mtime'][:10]} |")
            else:
                lines.append("暂无发布记录。")
            lines.append("")

            lines.append(f"### 追踪数据（{len(tracker)} 条）")
            for t in tracker[:5]:
                lines.append(f"- {t['title']} (`{t['file']}`)")
            lines.append("")

            lines.append("---")
            lines.append("📝 请基于以上数据生成运营周报和社群互动建议。")

            return "\n".join(lines)
        except Exception as e:
            return f"❌ 社群摘要生成失败: {type(e).__name__}: {e}"