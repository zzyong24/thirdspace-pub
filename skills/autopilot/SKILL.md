---
name: autopilot
description: |
  自驱动 AI 系统。提供 session 状态感知、文件放置决策、行动验证。

  支持：
  - session_briefing：聚合 profile + todos + roadmap + worklog → 今日推荐
  - vault_place：内容类型 → 精确路径 + frontmatter 模板
  - verify_actions：行动验证 → 完成/待完成/超期/roadmap 进度

  当用户提到：
  - "今天做什么" / "有什么推荐"
  - "这个文件放哪" / "写到哪个目录"
  - "进度怎么样" / "验证行动"
  时使用此 Skill。
triggers:
  - "今天做什么"
  - "session briefing"
  - "文件放哪"
  - "vault place"
  - "进度检查"
  - "行动验证"
  - "verify actions"
---

# Autopilot 自驱动工作流

## 可用 MCP 工具

| 工具 | 用途 |
|------|------|
| `session_briefing()` | 聚合当前状态，输出今日推荐数据 |
| `vault_place(content_type, product, title)` | 根据内容类型返回精确路径 + frontmatter |
| `verify_actions(days_back)` | 行动验证：完成/待完成/超期/roadmap 进度 |

## 设计原则

- **工具只做 IO 聚合**：读取文件、解析数据、返回结构化结果
- **智能分析交给 AI**：工具返回数据，AI 基于数据做判断和推荐
- **vault-writing-spec.md 是权威**：vault_place 的 TYPE_MAP 与规范保持一致
