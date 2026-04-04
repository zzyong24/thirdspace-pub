"""反思引擎."""
from __future__ import annotations
from pathlib import Path

def register(mcp, get_config, get_manager):
    from ts.tools._helpers import _get_reflect_engine, _get_action_engine, _guess_action_domain

    @mcp.tool()
    async def gather_reflections(topic: str = "", days: int = 7, file_path: str = "") -> str:
        """采集知识卡片中已回答的深度思考内容.

        Args:
            topic: 主题过滤
            days: 回溯天数
            file_path: 指定单个卡片路径
        """
        try:
            engine = _get_reflect_engine(get_config)
            if engine is None:
                return "❌ 无法加载 reflect_engine"
            result = engine.gather_reflections(topic=topic or None, days=days, file_path=file_path or None)
            if not result["cards"]:
                return f"📭 最近 {days} 天内无已回答的深度思考。"
            lines = [f"# 深度思考素材（{result['total_cards']} 篇，{result['total_answered']} 个已答）", ""]
            work = result.get("work", {})
            if work:
                work_lines = ["", "## 📦 用户最近工作产出（反思应结合这些具体作品）", ""]
                for key, data in work.items():
                    if not data.get("files"):
                        continue
                    label = {"voiceover": "🎙️ 口播稿", "my_tutorial": "📚 教程", "writing": "✍️ 写作"}.get(key, key)
                    work_lines.append(f"### {label}（{data['dir']}，共 {data['count']} 篇）")
                    for f in data["files"]:
                        work_lines.append(f"- **{f['title']}**")
                        preview = f["summary"][:100].replace("\n", " ").strip()
                        if preview:
                            work_lines.append(f"  > {preview}…")
                    work_lines.append("")
                lines.extend(work_lines)
            for card in result["cards"]:
                lines.extend([f"## 📄 {card['title']}", f"> 来源: {card['source']} | 作者: {card['author']} | 文件: `{card['relative_path']}`", ""])
                if card["summary"]:
                    lines.extend(["### 摘要", card["summary"], ""])
                lines.append("### 已回答")
                for i, qa in enumerate(card["answered_questions"], 1):
                    lines.extend([f"**Q{i}**: {qa['question']}", f"**A**: {qa['answer']}", ""])
                lines.append("---\n")
            lines.extend([
                "", "## 🤖 AI 指引", "",
                "请生成三层反思（Mirror/Deepen/Bridge），然后调用 `save_reflection` 保存。",
                "- `source_cards`: 源卡片路径列表", "",
                "### ⚠️ 重要：反思必须结合用户的具体工作产出",
                "上面的「用户最近工作产出」是你的核心上下文。生成反思时：",
                "1. **Mirror** 必须引用用户具体作品中的例子，不能泛泛而谈",
                "2. **Deepen** 追问应该锚定具体作品，而不是问抽象问题",
                "3. **Bridge** 行动要能连接到用户正在做的事情",
                "4. 如果用户的作品已经体现了文章的观点，要指出这一点；如果有 Gap，也要指出", "",
                "### Deepen 追问设计要求（3 个追问，严格三层次）",
                "1. **行为层练习**：一个可操作的练习/挑战（如重新表达、模拟场景）",
                "2. **情绪/动机层追问**：触达情绪或深层动机（不能用行为层问题替代）",
                "3. **创造层想象**：要求用画面、故事或类比来回应（激活叙事思维）", "",
                "### Bridge 行动设计要求",
                "- 每个行动项必须以 `### 🔨 行动 N：标题` 格式开头",
                "- 行动必须是**具体可验证的**（有明确的「做了/没做」判定标准）",
                "- 最后加一个 `### 🔗 素材标记` 小节：标注这篇反思中哪个片段可以变成一条对外内容（种草文/口播/分享）",
            ])
            return "\n".join(lines)
        except Exception as e:
            return f"采集失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def save_reflection(title: str, mirror: str, deepen: str, bridge: str, source_cards: list[str], growth_track: str = "", tags: list[str] | None = None) -> str:
        """保存反思内容.

        Args:
            title: 反思标题
            mirror: Mirror 内容
            deepen: Deepen 内容
            bridge: Bridge 内容
            source_cards: 源卡片路径
            growth_track: 成长轨迹
            tags: 标签
        """
        try:
            engine = _get_reflect_engine(get_config)
            if engine is None:
                return "❌ 无法加载 reflect_engine"
            filepath = engine.save_reflection(title=title, mirror=mirror, deepen=deepen, bridge=bridge, source_cards=source_cards, growth_track=growth_track, tags=tags)
            return f"✅ 反思已保存: {filepath}"
        except Exception as e:
            return f"保存失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def gather_reflection_closure(file_path: str) -> str:
        """读取反思文件中 Deepen 追问的用户回答.

        Args:
            file_path: 反思文件路径
        """
        try:
            engine = _get_reflect_engine(get_config)
            if engine is None:
                return "❌ 无法加载 reflect_engine"
            result = engine.gather_reflection_closure(file_path=file_path)
            if result is None:
                return "📭 未找到已回答的追问。"
            lines = [f"# 闭环素材：{result['title']}", ""]
            if result["mirror"]:
                lines.extend(["## Mirror", result["mirror"], ""])
            lines.append("## 用户回答")
            for i, qa in enumerate(result["answered_questions"], 1):
                lines.extend([f"**追问 {i}**: {qa['question']}", f"**回答**: {qa['answer']}", ""])
            lines.extend(["", "---", "",
                           "## 🤖 AI 指引", "",
                           "请生成闭环点评后调用 `save_reflection_closure` 保存。",
                           f"- `file_path`: \"{result['file_path']}\"", "",
                           "### 闭环点评设计要求",
                           "1. 对每个追问回答逐条点评（亮点 + 问题 + 练习建议）",
                           "2. **挑战回合**（必须包含）：在闭环结尾加一个不舒服的追问，例如：",
                           "   - 「你这次反思中，有没有一个你心里知道但故意没写出来的东西？」",
                           "   - 「你三个回答中哪个最敷衍？为什么那个问题让你不想深入？」",
                           "   - 「如果一周后你回看这篇反思，你觉得自己真正会做到几条？」",
                           "3. **素材标记**：在闭环末尾加 `### 📌 内容素材` 小节，标注这篇反思中可以变成对外内容的片段",
                           "4. **行动提醒**：在闭环末尾加 `### ⏰ 行动追踪` 小节，列出 Bridge 中的行动项和建议验证时间",
                           ])
            return "\n".join(lines)
        except Exception as e:
            return f"读取失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def save_reflection_closure(file_path: str, closure_content: str) -> str:
        """保存闭环点评.

        闭环保存后自动提取 Bridge 行动项，写入 Obsidian todos.md（可直接勾选完成）。

        Args:
            file_path: 反思文件路径
            closure_content: 闭环点评内容
        """
        try:
            engine = _get_reflect_engine(get_config)
            if engine is None:
                return "❌ 无法加载 reflect_engine"
            filepath = engine.save_reflection_closure(file_path=file_path, closure_content=closure_content)
            action_info = ""
            try:
                result = engine.extract_bridge_actions(file_path=file_path)
                if result and result["total_actions"] > 0:
                    action_engine = _get_action_engine(get_config)
                    if action_engine:
                        added_count = 0
                        for raw_action in result["actions"]:
                            if raw_action.get("completed"):
                                continue
                            domain = _guess_action_domain(raw_action["title"], raw_action.get("detail", ""))
                            add_result = action_engine.add_action(
                                title=raw_action["title"], detail=raw_action.get("detail", "").strip(),
                                domain=domain, priority="medium", source_type="reflection",
                                source_file=Path(filepath).name, source_label=result.get("title", ""),
                            )
                            if not add_result.get("error"):
                                added_count += 1
                        if added_count > 0:
                            action_info = (f"\n📋 已自动提取 {added_count} 个行动项到 todos.md"
                                           "\n📍 在 Obsidian 中打开 todos.md 查看并勾选完成")
                        else:
                            action_info = "\n⚠️ Bridge 行动项已全部完成，无需添加"
                    else:
                        action_info = "\n⚠️ ActionEngine 未加载，跳过行动提取"
                elif result:
                    action_info = "\n⚠️ 未发现 Bridge 行动项"
            except Exception as te:
                action_info = f"\n⚠️ 行动提取失败: {te}"
            return f"✅ 闭环已保存: {filepath}{action_info}"
        except Exception as e:
            return f"保存失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def verify_bridge_actions(file_path: str) -> str:
        """读取反思文件中的 Bridge 行动项，准备行动验证素材（IO）.

        从反思的 Bridge 章节提取行动项，返回给 AI。
        AI 基于行动项生成验证追问后调用 save_action_verification 保存。

        Args:
            file_path: 反思文件路径
        """
        try:
            engine = _get_reflect_engine(get_config)
            if engine is None:
                return "❌ 无法加载 reflect_engine"
            result = engine.extract_bridge_actions(file_path=file_path)
            if result is None:
                return "📭 未找到 Bridge 行动项。"
            if result["has_verification"]:
                return f"ℹ️ 该反思已有行动验证章节。文件: {result['file_path']}"
            lines = [f"# 行动验证素材：{result['title']}", ""]
            lines.append(f"> 创建于: {result['created']}")
            lines.append(f"> 文件: `{result['relative_path']}`")
            lines.append(f"> 共 {result['total_actions']} 个行动项")
            lines.append("")
            for i, action in enumerate(result["actions"], 1):
                status = "✅ 已标记完成" if action["completed"] else "⬜ 未完成"
                lines.extend([f"## 行动 {i}：{action['title']}", f"**状态**: {status}", ""])
                if action["detail"]:
                    lines.extend(["**详情**:", action["detail"].strip(), ""])
            lines.extend([
                "", "---", "", "## 🤖 AI 指引", "",
                "请针对每个行动项，向用户提出验证追问：",
                "- 「这条行动你做了吗？具体做了什么？」",
                "- 「如果没做，是什么阻碍了你？」",
                "- 「这条反思改变了你的哪个**具体行为**？如果答不上来，这条反思就还没闭环。」", "",
                "收到用户回答后，生成行动验证报告，调用 `save_action_verification` 保存。",
                f"- `file_path`: \"{result['file_path']}\"", "",
                "### 验证报告格式要求",
                "- 对每个行动逐条评估：做了/没做/部分做了",
                "- 给出整体行动转化率：N/M 条行动有效落地",
                "- 如果转化率低，直接指出：「你的反思在认知层很深，但行动层断裂了——原因是什么？」",
                "- 提出 1-2 条修正建议：如何让下一次反思的行动更容易执行",
            ])
            return "\n".join(lines)
        except Exception as e:
            return f"读取失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def save_action_verification(file_path: str, verification_content: str) -> str:
        """保存行动验证结果到反思文件（IO）.

        Args:
            file_path: 反思文件路径
            verification_content: AI 生成的行动验证内容
        """
        try:
            engine = _get_reflect_engine(get_config)
            if engine is None:
                return "❌ 无法加载 reflect_engine"
            filepath = engine.save_action_verification(file_path=file_path, verification_content=verification_content)
            return f"✅ 行动验证已保存: {filepath}"
        except Exception as e:
            return f"保存失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def meta_reflection(limit: int = 10) -> str:
        """跨反思模式识别 — 扫描所有反思文件，提取横向模式（IO）.

        聚合多篇反思的 Mirror/Deepen/Bridge/Closure 内容，
        返回给 AI 做跨反思的模式识别和认知地图生成。

        Args:
            limit: 最多读取的反思文件数（默认 10）
        """
        try:
            engine = _get_reflect_engine(get_config)
            if engine is None:
                return "❌ 无法加载 reflect_engine"
            result = engine.gather_meta_reflection(limit=limit)
            if not result["reflections"]:
                return "📭 暂无反思文件。"
            lines = [f"# 跨反思模式识别素材（{result['total']} 篇反思）", "",
                     f"- 已闭环: {result['total_with_closure']} 篇",
                     f"- 已验证行动: {result['total_with_verification']} 篇", ""]
            for i, r in enumerate(result["reflections"], 1):
                lines.extend([
                    f"## {i}. {r['title']}",
                    f"> 日期: {r['created']} | 标签: {', '.join(r['tags']) if isinstance(r['tags'], list) else r['tags']}",
                    f"> 闭环: {'✅' if r['has_closure'] else '❌'} | 行动验证: {'✅' if r['has_verification'] else '❌'}", "",
                ])
                if r["mirror_summary"]:
                    lines.extend(["### Mirror 核心洞察", r["mirror_summary"], ""])
                if r["deepen_answers"]:
                    lines.append("### Deepen 用户回答")
                    for j, qa in enumerate(r["deepen_answers"], 1):
                        lines.extend([f"**追问 {j}**: {qa['question']}", f"**回答**: {qa['answer']}", ""])
                if r["growth_track"]:
                    lines.extend(["### 成长轨迹", r["growth_track"], ""])
                if r["action_verify"]:
                    lines.extend(["### 行动验证", r["action_verify"], ""])
                lines.append("---\n")
            lines.extend([
                "", "## 🤖 AI 指引", "",
                "请基于以上素材，生成一份「反思的反思」（Meta-Reflection），包含：", "",
                "### 1. 认知模式地图",
                "- 识别反复出现的主题/情绪/行为模式",
                "- 哪些认知盲区在多篇反思中重复出现？",
                "- 哪些 Deepen 回答暴露了相似的深层模式？", "",
                "### 2. 行动转化诊断",
                "- Bridge 行动的整体执行率如何？",
                "- 哪类行动容易做到？哪类总是做不到？为什么？",
                "- 「想通」和「做到」之间的断裂点在哪里？", "",
                "### 3. 成长轨迹",
                "- 从第一篇到最新一篇，认知有什么变化？",
                "- 有没有从「发现问题」进化到「解决问题」？",
                "- 绘制一条简要的成长弧线", "",
                "### 4. 下阶段聚焦建议",
                "- 基于横向模式，下阶段最应该攻克的 1 个核心问题是什么？",
                "- 用什么具体方式验证这个问题是否解决？", "",
                "生成后调用 `add_note(topic='reflection', title='Meta-Reflection: ...')` 保存。",
            ])
            return "\n".join(lines)
        except Exception as e:
            return f"采集失败: {type(e).__name__}: {e}"
