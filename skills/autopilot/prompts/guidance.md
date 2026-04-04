## Autopilot 使用指引

Autopilot 提供 session 自驱能力：状态感知、文件放置、行动验证。

### 工具用法

- `session_briefing()`: 聚合 profile + todos + roadmap + worklog，生成今日状态简报。适合 session 开始时调用，或用户问「今天做什么」。
- `vault_place(content_type, product, title)`: 确定文件在 vault 中的精确路径和 frontmatter。写入 vault 前必须调用。
  - content_type 可选：article / marketing / reflection / event / product-spec / business / content-queue / tracker / prompt / dev-note / tool-note / roadmap / review-weekly / review-monthly / voiceover / strategic-radar
- `verify_actions(days_back)`: 审计行动进度——todos 完成/待完成/超期 + roadmap 状态 + worklog 覆盖率。

### 关键规则

- session_briefing 后应按四层优先级扫描生成推荐行动（见 CLAUDE.md 的 Session 启动协议）
- vault_place 返回的路径和 frontmatter 必须严格遵守，不要自行创建新目录
