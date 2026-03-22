"""Ship-Learn-Next 计划导出器 - 使用 python-pptx 直接生成 PPT."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any

from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR


# 风格配置
STYLES = {
    "snoopy": {
        "primary": RGBColor(0x66, 0x7E, 0xEA),
        "secondary": RGBColor(0x76, 0x4B, 0xA2),
        "accent": RGBColor(0xFF, 0x6B, 0x6B),
        "bg_light": RGBColor(0xF8, 0xF9, 0xFA),
        "text_dark": RGBColor(0x33, 0x33, 0x33),
        "text_light": RGBColor(0xFF, 0xFF, 0xFF),
        "text_muted": RGBColor(0x66, 0x66, 0x66),
    },
    "cyberpunk": {
        "primary": RGBColor(0x00, 0xD4, 0xFF),
        "secondary": RGBColor(0xFF, 0x00, 0x80),
        "accent": RGBColor(0x00, 0xFF, 0x88),
        "bg_light": RGBColor(0x1A, 0x1A, 0x2E),
        "text_dark": RGBColor(0xE0, 0xE0, 0xE0),
        "text_light": RGBColor(0xFF, 0xFF, 0xFF),
        "text_muted": RGBColor(0xAA, 0xAA, 0xCC),
    },
    "manga": {
        "primary": RGBColor(0xE9, 0x4D, 0x58),
        "secondary": RGBColor(0xFF, 0x8C, 0x42),
        "accent": RGBColor(0x4E, 0xC5, 0xD4),
        "bg_light": RGBColor(0xFF, 0xF5, 0xF0),
        "text_dark": RGBColor(0x2D, 0x2D, 0x2D),
        "text_light": RGBColor(0xFF, 0xFF, 0xFF),
        "text_muted": RGBColor(0x77, 0x77, 0x77),
    },
    "oatmeal": {
        "primary": RGBColor(0x8B, 0x6F, 0x4E),
        "secondary": RGBColor(0xD4, 0xA5, 0x74),
        "accent": RGBColor(0xE8, 0x6F, 0x51),
        "bg_light": RGBColor(0xFA, 0xF3, 0xEB),
        "text_dark": RGBColor(0x3D, 0x3D, 0x3D),
        "text_light": RGBColor(0xFF, 0xFF, 0xFF),
        "text_muted": RGBColor(0x88, 0x88, 0x88),
    },
}


def _get_style(name: str) -> dict:
    return STYLES.get(name, STYLES["snoopy"])


def _add_gradient_bg(slide, color1: RGBColor, color2: RGBColor):
    """给 slide 添加渐变背景."""
    background = slide.background
    fill = background.fill
    fill.gradient()
    fill.gradient_stops[0].color.rgb = color1
    fill.gradient_stops[0].position = 0.0
    fill.gradient_stops[1].color.rgb = color2
    fill.gradient_stops[1].position = 1.0


def _add_solid_bg(slide, color: RGBColor):
    """给 slide 添加纯色背景."""
    background = slide.background
    fill = background.fill
    fill.solid()
    fill.fore_color.rgb = color


def _add_textbox(slide, left, top, width, height, text, font_size=18,
                 color=RGBColor(0x33, 0x33, 0x33), bold=False,
                 alignment=PP_ALIGN.LEFT, font_name="Microsoft YaHei"):
    """添加一个文本框."""
    txBox = slide.shapes.add_textbox(left, top, width, height)
    tf = txBox.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = text
    p.font.size = Pt(font_size)
    p.font.color.rgb = color
    p.font.bold = bold
    p.font.name = font_name
    p.alignment = alignment
    return txBox


def _add_multiline_textbox(slide, left, top, width, height, lines,
                           font_size=16, color=RGBColor(0x55, 0x55, 0x55),
                           line_spacing=1.5, bullet=False,
                           font_name="Microsoft YaHei"):
    """添加多行文本框."""
    txBox = slide.shapes.add_textbox(left, top, width, height)
    tf = txBox.text_frame
    tf.word_wrap = True

    for i, line in enumerate(lines):
        if i == 0:
            p = tf.paragraphs[0]
        else:
            p = tf.add_paragraph()
        display_text = f"• {line}" if bullet else line
        p.text = display_text
        p.font.size = Pt(font_size)
        p.font.color.rgb = color
        p.font.name = font_name
        p.space_after = Pt(font_size * (line_spacing - 1))

    return txBox


class PlanExporter:
    """将 Ship-Learn-Next 计划导出为 PPT."""

    def __init__(
        self,
        plans_dir: Path | None = None,
        huashu_slides_dir: Path | None = None,
    ):
        if plans_dir is None:
            skills_dir = Path(__file__).parent.parent
            plans_dir = skills_dir / "plans"
        self.plans_dir = plans_dir

    def export_to_ppt(
        self,
        plan_id: str,
        style: str = "snoopy",
        output_name: str | None = None,
    ) -> dict[str, Any]:
        """将计划导出为 PPT."""
        plan_data = self._read_plan(plan_id)
        if "error" in plan_data:
            return plan_data

        s = _get_style(style)
        prs = Presentation()
        prs.slide_width = Inches(13.333)
        prs.slide_height = Inches(7.5)
        blank_layout = prs.slide_layouts[6]  # blank

        slide_count = 0

        # --- Slide 1: 封面 ---
        slide = prs.slides.add_slide(blank_layout)
        _add_gradient_bg(slide, s["primary"], s["secondary"])
        _add_textbox(slide, Inches(1), Inches(2), Inches(11.3), Inches(1.5),
                     f"🚀 {plan_data['name']}", font_size=48,
                     color=s["text_light"], bold=True, alignment=PP_ALIGN.CENTER)
        _add_textbox(slide, Inches(1), Inches(3.8), Inches(11.3), Inches(0.8),
                     "Ship-Learn-Next 实践计划", font_size=28,
                     color=s["text_light"], alignment=PP_ALIGN.CENTER)
        if plan_data.get("created_date"):
            _add_textbox(slide, Inches(1), Inches(5), Inches(11.3), Inches(0.6),
                         plan_data["created_date"], font_size=20,
                         color=s["text_light"], alignment=PP_ALIGN.CENTER)
        slide_count += 1

        # --- Slide 2: 学习目标 ---
        slide = prs.slides.add_slide(blank_layout)
        _add_solid_bg(slide, s["bg_light"])
        _add_textbox(slide, Inches(0.8), Inches(0.5), Inches(11.7), Inches(1),
                     "🎯 学习目标", font_size=40,
                     color=s["text_dark"], bold=True)
        _add_textbox(slide, Inches(0.8), Inches(1.8), Inches(11.7), Inches(4),
                     plan_data.get("learning_goal", ""), font_size=24,
                     color=s["text_muted"])
        # 预期成果
        outcomes = plan_data.get("expected_outcomes", [])
        if outcomes:
            _add_textbox(slide, Inches(0.8), Inches(3.5), Inches(11.7), Inches(0.8),
                         "📋 预期成果", font_size=28,
                         color=s["text_dark"], bold=True)
            _add_multiline_textbox(slide, Inches(0.8), Inches(4.3), Inches(11.7), Inches(3),
                                   outcomes, font_size=18, color=s["text_muted"], bullet=True)
        slide_count += 1

        # --- Slide 3+: 每周计划 ---
        for week in plan_data.get("weeks", []):
            slide = prs.slides.add_slide(blank_layout)
            _add_solid_bg(slide, s["bg_light"])

            # 标题
            _add_textbox(slide, Inches(0.8), Inches(0.3), Inches(11.7), Inches(0.9),
                         f"🔄 Week {week['number']}: {week['theme']}", font_size=36,
                         color=s["primary"], bold=True)

            # 周期
            if week.get("period"):
                _add_textbox(slide, Inches(0.8), Inches(1.1), Inches(11.7), Inches(0.5),
                             week["period"], font_size=16, color=s["text_muted"])

            # SHIP
            y_offset = 1.6
            _add_textbox(slide, Inches(0.8), Inches(y_offset), Inches(2), Inches(0.5),
                         "🚀 SHIP（交付）", font_size=20,
                         color=s["accent"], bold=True)
            ship_text = week.get("ship_task", "")
            # 截断过长文本
            if len(ship_text) > 300:
                ship_text = ship_text[:297] + "..."
            _add_textbox(slide, Inches(0.8), Inches(y_offset + 0.5), Inches(11.7), Inches(1.5),
                         ship_text, font_size=16, color=s["text_muted"])

            # 验收标准
            y_offset = 3.8
            criteria = week.get("criteria", "")
            if criteria:
                _add_textbox(slide, Inches(0.8), Inches(y_offset), Inches(2.5), Inches(0.5),
                             "✅ 验收标准", font_size=20,
                             color=RGBColor(0x27, 0xAE, 0x60), bold=True)
                if len(criteria) > 200:
                    criteria = criteria[:197] + "..."
                _add_textbox(slide, Inches(0.8), Inches(y_offset + 0.5), Inches(11.7), Inches(1),
                             criteria, font_size=16, color=s["text_muted"])
                y_offset += 1.5

            # LEARN 反思问题
            learn_items = week.get("learn_prompts", [])
            if learn_items:
                _add_textbox(slide, Inches(0.8), Inches(y_offset), Inches(3), Inches(0.5),
                             "📝 LEARN（反思）", font_size=20,
                             color=s["secondary"], bold=True)
                _add_multiline_textbox(
                    slide, Inches(0.8), Inches(y_offset + 0.5),
                    Inches(11.7), Inches(2),
                    learn_items[:3], font_size=14,
                    color=s["text_muted"], bullet=True,
                )

            slide_count += 1

        # --- 最后一页：行动号召 ---
        slide = prs.slides.add_slide(blank_layout)
        _add_gradient_bg(slide, s["primary"], s["secondary"])
        _add_textbox(slide, Inches(1), Inches(2), Inches(11.3), Inches(1.2),
                     "🚀 开始你的 Ship-Learn-Next 之旅", font_size=42,
                     color=s["text_light"], bold=True, alignment=PP_ALIGN.CENTER)
        _add_textbox(slide, Inches(1), Inches(3.8), Inches(11.3), Inches(0.8),
                     '"100次重复胜过100小时学习"', font_size=28,
                     color=s["text_light"], alignment=PP_ALIGN.CENTER)
        _add_textbox(slide, Inches(1), Inches(5), Inches(11.3), Inches(0.8),
                     "SHIP → LEARN → NEXT", font_size=36,
                     color=s["text_light"], bold=True, alignment=PP_ALIGN.CENTER)
        slide_count += 1

        # 保存文件
        output_dir = self.plans_dir / "output"
        output_dir.mkdir(parents=True, exist_ok=True)
        fname = output_name or plan_data.get("filename", plan_id)
        output_file = output_dir / f"{fname}.pptx"
        prs.save(str(output_file))

        if output_file.exists():
            return {
                "success": True,
                "plan_id": plan_id,
                "output_file": str(output_file),
                "slide_count": slide_count,
                "style": style,
            }
        else:
            return {"error": "PPT 导出失败"}

    def _read_plan(self, plan_id: str) -> dict[str, Any]:
        """读取计划文件."""
        plan_file = None

        candidate = self.plans_dir / f"{plan_id}.md"
        if candidate.exists():
            plan_file = candidate

        if not plan_file:
            for prefix in ("ship-plan_", "Plan-"):
                if not plan_id.startswith(prefix):
                    candidate = self.plans_dir / f"{prefix}{plan_id}.md"
                    if candidate.exists():
                        plan_file = candidate
                        break

        if not plan_file:
            for file in self.plans_dir.glob("*.md"):
                if plan_id in file.stem:
                    plan_file = file
                    break

        if not plan_file:
            return {"error": f"未找到计划: {plan_id}"}

        content = plan_file.read_text(encoding="utf-8")
        return self._parse_plan_content(content, plan_file)

    def _parse_plan_content(self, content: str, file: Path) -> dict[str, Any]:
        """解析计划内容."""
        data: dict[str, Any] = {
            "file": str(file),
            "filename": file.stem,
            "content": content,
        }

        title_match = re.search(r"# Ship-Learn-Next Plan - (.+)", content)
        data["name"] = title_match.group(1).strip() if title_match else "未命名计划"

        date_match = re.search(r"创建日期[:：]\s*(.+)", content)
        data["created_date"] = date_match.group(1).strip() if date_match else ""

        goal_match = re.search(r"##\s*学习目标\s*\n+(.+?)(?=\n##|\Z)", content, re.DOTALL)
        data["learning_goal"] = goal_match.group(1).strip() if goal_match else ""

        # 提取预期成果
        outcomes_match = re.search(r"##\s*预期成果\s*\n+(.+?)(?=\n##|\Z)", content, re.DOTALL)
        if outcomes_match:
            outcomes_text = outcomes_match.group(1).strip()
            data["expected_outcomes"] = [
                line.lstrip("- ").strip()
                for line in outcomes_text.split("\n")
                if line.strip().startswith("- ")
            ]
        else:
            data["expected_outcomes"] = []

        # 提取每周计划
        weeks = []
        week_pattern = r"### Week (\d+):\s*(.+?)\n(.*?)(?=### Week|\Z)"
        for m in re.finditer(week_pattern, content, re.DOTALL):
            week_num = int(m.group(1))
            week_theme = m.group(2).strip()
            week_content = m.group(3)

            # 周期
            period_match = re.search(r"\*\*周期\*\*[:：]\s*(.+)", week_content)
            period = period_match.group(1).strip() if period_match else ""

            # SHIP
            ship_match = re.search(
                r"(?:🚀\s*)?SHIP[（(]交付[）)]\*?\*?[:：]?\s*(.+?)(?=\n\*\*✅|\n\*\*📝|\n\*\*⏭|\n---|\Z)",
                week_content, re.DOTALL,
            )
            ship_task = ship_match.group(1).strip() if ship_match else ""

            # 验收标准
            criteria_match = re.search(
                r"(?:✅\s*)?验收标准\*?\*?[:：]?\s*(.+?)(?=\n\*\*📝|\n\*\*⏭|\n---|\Z)",
                week_content, re.DOTALL,
            )
            criteria = criteria_match.group(1).strip() if criteria_match else ""

            # LEARN 反思
            learn_match = re.search(
                r"(?:📝\s*)?LEARN[（(]反思[）)]\*?\*?[:：]?\s*\n(.+?)(?=\n\*\*⏭|\n---|\Z)",
                week_content, re.DOTALL,
            )
            learn_prompts = []
            if learn_match:
                learn_text = learn_match.group(1)
                for line in learn_text.split("\n"):
                    line = line.strip()
                    if line.startswith("- [ ]") or line.startswith("- [x]"):
                        learn_prompts.append(line[5:].strip())
                    elif line.startswith("- "):
                        learn_prompts.append(line[2:].strip())

            weeks.append({
                "number": week_num,
                "theme": week_theme,
                "period": period,
                "ship_task": ship_task,
                "criteria": criteria,
                "learn_prompts": learn_prompts,
            })

        data["weeks"] = weeks
        data["total_weeks"] = len(weeks)
        return data
