"""知识卡片数据模型.

知识卡片的生成已改为由 AI（Claude）直接完成，
不再使用规则引擎。此模块仅保留数据模型定义。
"""

from dataclasses import dataclass, field


@dataclass
class KnowledgeCard:
    """知识卡片：摘要 + 关键要点 + 思考问题."""

    summary: str  # 文章摘要（3-5 句话）
    key_points: list[str]  # 关键要点列表
    thinking_questions: list[str]  # 引发深度思考的问题
    tags_suggested: list[str] = field(default_factory=list)  # 建议标签
