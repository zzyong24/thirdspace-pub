"""创作追踪."""
from __future__ import annotations
from pathlib import Path

def register(mcp, get_config, get_manager):
    from ts.tools._helpers import CREATION_SKILL_DIR

    def _get_creation_tracker():
        try:
            from creation_tracker import CreationTracker
        except ImportError:
            import importlib.util
            path = CREATION_SKILL_DIR / "creation_tracker.py"
            if not path.exists(): raise ImportError("无法加载 creation_tracker")
            spec = importlib.util.spec_from_file_location("creation_tracker", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            CreationTracker = module.CreationTracker
        config = get_config()
        tracking_dir = Path(config.sync.context_dir) / "crafted" / "tracker"
        return CreationTracker(tracking_dir)

    @mcp.tool()
    async def track_creation(raw_data: str = "", excel_dir: str = "", recent_days: int = 14) -> str:
        """一键创作数据分析 — 解析 Excel + 生成 tracker 文件 + 返回分析上下文.

        用法：用户把最新 Excel 覆盖到 export_tracker/ 目录后，直接调用此工具（不传参即可）。
        工具返回结构化数据 + 分析指引，AI 应基于返回内容直接生成深度分析，
        然后调用 save_tracker_analysis 保存到 tracker 文件。全流程一条指令走完。

        输入方式（优先级从高到低）：
        1. excel_dir: Excel 文件所在目录路径
        2. raw_data: 从媒体后台复制的表格文本（向后兼容）
        3. 不传参: 自动扫描 export_tracker/ 目录

        Args:
            raw_data: 从媒体后台复制的表格数据（旧方式）
            excel_dir: Excel 文件所在目录路径（新方式，优先）
            recent_days: 近期天数阈值，默认 14 天（更早的数据只出现在汇总中）
        """
        try:
            tracker = _get_creation_tracker()
            if excel_dir:
                result = tracker.process_data(excel_dir=Path(excel_dir), recent_days=recent_days)
            elif raw_data:
                result = tracker.process_data(raw_text=raw_data, recent_days=recent_days)
            else:
                result = tracker.process_data(recent_days=recent_days)
            if not result.get("success"):
                return f"❌ 解析失败: {result.get('error')}\n\n原始数据预览:\n{result.get('raw_preview', '')}"
            summary = result["summary"]
            recent_works = result.get("recent_works", [])
            older_works = result.get("older_works", [])
            potential = result.get("potential_works", [])
            cross_platform = result.get("cross_platform", [])
            platform_stats = result.get("platform_stats", {})
            platform_counts = summary.get("platform_counts", {})
            platform_labels = {"douyin": "抖音", "xiaohongshu": "小红书"}
            def fmt_pct(v):
                if v is None: return "-"
                if isinstance(v, float): return f"{v:.1f}%"
                return f"{v}%"
            def fmt_val(v):
                if v is None: return "-"
                if isinstance(v, float): return f"{v:.1f}"
                return f"{v}"
            platform_info = ""
            if platform_counts:
                parts = [f"{platform_labels.get(p, p)} {c} 条" for p, c in platform_counts.items()]
                platform_info = f"（{' + '.join(parts)}）"
            lines = ["# 📊 创作数据分析", "", f"**总作品**: {summary['total']} 条{platform_info}", f"**近 {summary.get('recent_days', 14)} 天**: {summary.get('recent_count', 0)} 条（重点分析）", f"**更早**: {summary.get('older_count', 0)} 条（仅统计）", f"**潜力作品**: {summary['potential_count']} 条", f"**数据文件**: `{result.get('tracker_file', '')}`", ""]
            if platform_stats:
                lines.extend(["## 分平台汇总", "", "| 平台 | 作品数 | 总播放 | 均播放 | 均5s完播 | 均2s跳出 | 均互动率 |", "|------|--------|--------|--------|----------|----------|----------|"])
                for plat, s in platform_stats.items():
                    plat_label = platform_labels.get(plat, plat)
                    lines.append(f"| {plat_label} | {s['count']} | {s['views']} | {s['avg_views']:.0f} | {fmt_pct(s.get('avg_5s'))} | {fmt_pct(s.get('avg_2s'))} | {fmt_pct(s.get('avg_ir'))} |")
                lines.append("")
            platforms = sorted(set(w.get("platform", "unknown") for w in recent_works))
            for plat in platforms:
                p_works = [w for w in recent_works if w.get("platform", "unknown") == plat]
                if not p_works: continue
                plat_label = platform_labels.get(plat, plat)
                lines.extend([f"## {plat_label}近期作品（{len(p_works)} 条）", ""])
                is_xhs = plat == "xiaohongshu"
                if is_xhs:
                    lines.extend(["| 作品 | 形式 | 曝光 | 观看 | 封面点击率 | 互动率 | 健康 | 潜力 |", "|------|------|------|------|------------|--------|------|------|"])
                else:
                    lines.extend(["| 作品 | 形式 | 播放 | 完播率 | 5s完播 | 2s跳出 | 互动率 | 健康 | 潜力 |", "|------|------|------|--------|--------|--------|--------|------|------|"])
                for w in p_works:
                    health_icons = []
                    h = w.get("health", {})
                    if h.get("5s_completion") == "bad": health_icons.append("🔴5s")
                    elif h.get("5s_completion") == "warning": health_icons.append("🟡5s")
                    if h.get("2s_bounce") == "bad": health_icons.append("🔴2s")
                    if h.get("completion_rate") == "bad": health_icons.append("🔴完播")
                    if h.get("interaction_rate") == "good": health_icons.append("✅互动")
                    health_str = " ".join(health_icons) if health_icons else "—"
                    potential_str = "🌟" if w.get("potential", {}).get("has_potential") else "—"
                    title = w.get("title", "").replace("\n", " ").replace("\r", "")[:25]
                    if is_xhs:
                        lines.append(f"| {title} | {w.get('format', '-')} | {fmt_val(w.get('impressions'))} | {fmt_val(w.get('views'))} | {fmt_pct(w.get('cover_click_rate'))} | {fmt_pct(w.get('interaction_rate'))} | {health_str} | {potential_str} |")
                    else:
                        lines.append(f"| {title} | {w.get('format', '-')} | {fmt_val(w.get('views'))} | {fmt_pct(w.get('completion_rate'))} | {fmt_pct(w.get('5s_completion'))} | {fmt_pct(w.get('2s_bounce'))} | {fmt_pct(w.get('interaction_rate'))} | {health_str} | {potential_str} |")
                lines.append("")
            if older_works:
                older_views = sum(w.get("views", 0) or 0 for w in older_works)
                older_ir = [w.get("interaction_rate", 0) or 0 for w in older_works if w.get("interaction_rate")]
                avg_ir = sum(older_ir) / len(older_ir) if older_ir else 0
                lines.extend([f"## 更早作品汇总（{len(older_works)} 条，仅统计）", "", f"- 总播放: {older_views}，平均互动率: {avg_ir:.1f}%", ""])
            if cross_platform:
                lines.extend(["## 🔀 跨平台同内容对比", "", "| 内容 | 抖音播放 | 抖音互动率 | 小红书播放 | 小红书互动率 |", "|------|----------|------------|------------|--------------|"])
                for pair in cross_platform[:10]:
                    dy = pair.get("douyin", {}); xhs = pair.get("xiaohongshu", {}); hint = pair.get("title_hint", "?")
                    lines.append(f"| {hint} | {fmt_val(dy.get('views'))} | {fmt_pct(dy.get('interaction_rate'))} | {fmt_val(xhs.get('views'))} | {fmt_pct(xhs.get('interaction_rate'))} |")
                lines.append("")
            recent_titles = {w.get("title", "")[:10] for w in recent_works}
            recent_potential = [p for p in potential if p.get("title", "")[:10] in recent_titles]
            if recent_potential:
                lines.extend(["## 🌟 潜力作品（值得重做）", ""])
                for p in recent_potential:
                    plat_label = platform_labels.get(p.get("platform", ""), "")
                    lines.append(f"**{p['title'][:30]}**（{plat_label}）")
                    for r in p.get("reasons", []): lines.append(f"- {r}")
                    for a in p.get("suggested_actions", []): lines.append(f"- 💡 {a}")
                    lines.append("")
            lines.extend(["---", "", "## 🤖 请直接生成分析并保存", "", "基于以上数据，作为营销专家请直接输出：", "", "**1. 核心发现**（3 条以内，每条有数据支撑）", "**2. 流量漏斗断裂点**（曝光→点击→5s→完播→互动→转化，哪环流失最严重？）", "**3. 内容四象限**（高播高互=爆款 / 低播高互=潜力股 / 高播低互=黑洞 / 低播低互=失败）", "**4. 本周具体行动**（3 个最高优先级，具体到标题/封面怎么改）", "**5. A/B 实验**（1-2 个，有变量控制和成功标准）", "", "分析完后调用 `save_tracker_analysis` 保存：", f"```", f"tracker_file = \"{result.get('tracker_file', '')}\"", f"```", "", "**注意**：重点分析近期作品，老数据只作趋势参考。直白不装，每个结论带数据。"])
            return "\n".join(lines)
        except Exception as e:
            import traceback
            return f"处理失败: {type(e).__name__}: {e}\n\n{traceback.format_exc()}"

    @mcp.tool()
    async def save_tracker_analysis(tracker_file: str, analysis: str) -> str:
        """保存 AI 生成的深度分析到 tracker 文件.

        Args:
            tracker_file: tracker 文件完整路径（从 track_creation 返回的 tracker_file）
            analysis: AI 生成的深度分析内容（Markdown 格式）
        """
        try:
            tracker = _get_creation_tracker()
            filepath = Path(tracker_file)
            if not filepath.exists():
                if not filepath.is_absolute():
                    filepath = tracker.tracking_dir / filepath.name
                if not filepath.exists():
                    return f"❌ 文件不存在: {tracker_file}"
            success = tracker.append_analysis(filepath, analysis)
            if success:
                return f"✅ 分析已保存\n\n📄 文件: {filepath.name}\n💾 位置: {filepath}\n📊 分析内容已追加到 \"AI 深度分析\" 章节\n"
            else:
                return f"❌ 保存失败: 无法写入文件 {filepath}"
        except Exception as e:
            return f"保存失败: {type(e).__name__}: {e}"
