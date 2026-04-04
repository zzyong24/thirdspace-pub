# MCP 工具快捷调用指南

> **文件用途**：此文件是 AI 协作开发时的规则文件，用于告诉 AI 如何根据用户输入自动调用对应的 MCP 工具。
> 
> **迁移说明**：将此文件复制到 `.codebuddy/rules/mcp-tools.mdc` 即可让 CodeBuddy 自动加载这些规则。
> 
> **原始位置**：`.codebuddy/rules/mcp-tools.mdc`

---

当用户输入以下关键词或工具名时，自动调用对应的 MCP 工具（server: thirdspace）：

## 工具清单

### 主题管理
- **触发词**: `list_topics`, `主题列表`, `topics`
- **工具**: `list_topics`

- **触发词**: `get_context`, `查看主题`, `context`
- **工具**: `get_context`
- **参数**: `topic` (可选)

- **触发词**: `manage_topic`, `管理主题`, `创建主题`, `删除主题`, `重新统计`, `recount`
- **工具**: `manage_topic`
- **参数**: `action` (create | update | delete | list | suggest_merge | recount), `topic_key`, `name`, `description`, `keywords`, `parent`
- **说明**: `recount` 操作重新扫描文件系统，校准所有 topic 的 content_count

### 搜索查询
- **触发词**: `query`, `搜索`, `query_context`, `search`
- **工具**: `query_context`
- **参数**: `query`, `topics` (可选)

- **触发词**: `recent`, `最近`, `search_recent`
- **工具**: `search_recent`
- **参数**: `days` (默认7), `topic` (可选)

### 笔记
- **触发词**: `note`, `笔记`, `add_note`, `记录`
- **工具**: `add_note`
- **参数**: `content` (必填), `topic` (必填), `title` (可选)

### 内容收集
- **触发词**: `collect`, `收藏`, `collect_content`, `抓取`
- **工具**: `collect_content`
- **参数**: `url` (必填), `topic` (可选), `html` (可选), `download_images` (可选)
- **说明**: 只负责抓取+存原文，返回正文给 AI 生成知识卡片，之后需调用 `save_knowledge_card`

- **触发词**: `save_card`, `保存卡片`, `save_knowledge_card`, `知识卡片`
- **工具**: `save_knowledge_card`
- **参数**: `title` (必填), `summary` (必填), `key_points` (必填, list), `thinking_questions` (必填, list), `tags` (可选, list), `topic` (默认 reading), `site_type` (可选), `url` (可选), `author` (可选), `publish_date` (可选), `site_name` (可选), `raw_filepath` (可选)
- **说明**: 在 `collect_content` 返回正文后，AI 阅读并生成摘要/要点/思考问题，再调用此工具保存为 Obsidian 知识卡片

### MVP 项目文档
- **触发词**: `generate`, `generate_project_doc`, `项目文档`, `扫描项目`
- **工具**: `generate_project_doc`
- **参数**: `project_path` (必填，项目根目录绝对路径)
- **说明**: 只负责扫描项目结构，返回原始数据给 AI，AI 生成文档后调用 `save_project_doc`

- **触发词**: `save_doc`, `保存文档`, `save_project_doc`
- **工具**: `save_project_doc`
- **参数**: `project_name` (必填), `project_path` (必填), `content` (必填, Markdown 格式)
- **说明**: 在 `generate_project_doc` 返回扫描数据后，AI 生成项目文档，再调用此工具保存

### 工作日志
- **触发词**: `worklog`, `日志`, `create_worklog`, `今日日志`
- **工具**: `create_worklog`
- **参数**: `content` (可选)

- **触发词**: `append`, `补充日志`, `append_worklog`, `追加`
- **工具**: `append_worklog`
- **参数**: `content` (必填, AI 负责格式化), `section` (可选, AI 指定目标章节)
- **说明**: AI 负责理解用户意图、判断章节、格式化内容（列表前缀/缩进等），工具只写入

- **触发词**: `rebuild_index`, `重建索引`, `rebuild_worklog_index`
- **工具**: `rebuild_worklog_index`

### Prompt 管理
- **触发词**: `prompt`, `manage_prompt`, `prompt列表`, `管理prompt`
- **工具**: `manage_prompt`
- **参数**: `action` (必填: list | get | add | update | delete | move | list_categories | add_category), `category` (分类目录名), `name` (prompt 名称, 不含 .md), `content` (prompt 内容), `new_category` (目标分类/新建分类名), `new_name` (重命名)
- **说明**: 管理 prompts 主题下的 prompt 文件，按用途分类。分类目录必须英文 kebab-case。
- **prompt add 流程**: 用户提供原始素材（主题、用途、提示词等），**AI 必须按照工程规范第 5 条的 Prompt 内容格式规范生成结构化内容**（元数据块 + 核心特征 + Prompt 正文代码块 + 使用示例），然后调用 `manage_prompt(action="add")` 保存。参考范本：`tools/dontbesilent文风生成器.md`
- **常用操作**:
  - `manage_prompt(action="list")` — 列出所有 prompt
  - `manage_prompt(action="get", category="tools", name="文风解剖术")` — 获取内容
  - `manage_prompt(action="add", category="meta-skills", name="xxx", content="AI按格式规范生成的内容")` — 添加
  - `manage_prompt(action="move", category="tools", name="xxx", new_category="perspectives")` — 移动

### 深度反思
- **触发词**: `reflect`, `反思`, `复盘思考`, `deep_reflect`, `反思复盘`
- **工具**: `gather_reflections`
- **参数**: `topic` (可选), `days` (默认7), `file_path` (可选，指定单个卡片路径)
- **说明**: 只负责读取知识卡片中已回答的深度思考，返回给 AI。AI 生成 Mirror/Deepen/Bridge 三层反馈后调用 `save_reflection`

- **触发词**: `save_reflect`, `保存反思`, `save_reflection`
- **工具**: `save_reflection`
- **参数**: `title` (必填), `mirror` (必填), `deepen` (必填), `bridge` (必填), `source_cards` (必填, list), `growth_track` (可选), `tags` (可选, list)
- **说明**: 在 `gather_reflections` 返回思考素材后，AI 生成反思反馈，再调用此工具保存到 `space/crafted/reflections/`

- **触发词**: `reflect_end`, `反思闭环`, `闭环点评`, `gather_reflection_closure`
- **工具**: `gather_reflection_closure`
- **参数**: `file_path` (必填，反思文件路径)
- **说明**: 读取反思文件中 Deepen 追问的用户回答，返回给 AI。AI 生成闭环点评后调用 `save_reflection_closure`

- **触发词**: `save_closure`, `保存闭环`, `save_reflection_closure`
- **工具**: `save_reflection_closure`
- **参数**: `file_path` (必填，反思文件路径), `closure_content` (必填，AI 生成的闭环点评 Markdown)
- **说明**: 在 `gather_reflection_closure` 返回素材后，AI 生成闭环点评，再调用此工具追加到反思文件的 `Closure — 闭环点评` 章节

- **触发词**: `verify`, `行动验证`, `verify_bridge_actions`, `验证行动`
- **工具**: `verify_bridge_actions`
- **参数**: `file_path` (必填，反思文件路径)
- **说明**: 从反思文件的 Bridge 章节提取行动项，返回给 AI。AI 向用户提出验证追问，收到回答后生成行动验证报告，调用 `save_action_verification` 保存

- **触发词**: `save_verify`, `保存验证`, `save_action_verification`
- **工具**: `save_action_verification`
- **参数**: `file_path` (必填，反思文件路径), `verification_content` (必填，AI 生成的行动验证 Markdown)
- **说明**: 将 AI 生成的行动验证报告追加到反思文件的 `Action Verify — 行动验证` 章节

- **触发词**: `meta_reflect`, `跨反思`, `meta_reflection`, `模式识别`, `反思的反思`
- **工具**: `meta_reflection`
- **参数**: `limit` (默认10，最多读取的反思文件数)
- **说明**: 扫描所有反思文件，提取 Mirror/Deepen/Bridge/Closure 的关键内容，返回给 AI。AI 生成跨反思模式识别报告（认知地图、行动转化诊断、成长轨迹、聚焦建议），调用 `add_note(topic='reflection')` 保存

### 行动打卡
- **触发词**: `generate_tracker`, `生成打卡`, `generate_action_tracker`, `打卡表`
- **工具**: `generate_action_tracker`
- **参数**: `file_path` (必填，反思文件路径)
- **说明**: 从反思文件 Bridge 章节提取行动项，生成独立打卡表格文件（`crafted/reflections/trackers/`）。通常由 `save_reflection_closure` 闭环后自动触发，也可手动补建

- **触发词**: `打卡`, `check`, `check_action`, `完成行动`
- **工具**: `check_action`
- **参数**: `tracker_file` (必填，打卡表文件路径或文件名), `action_id` (必填，行动编号), `note` (可选，完成备注)
- **说明**: 勾选打卡表中某个行动项，自动更新进度。全部完成时建议触发 `verify_bridge_actions` 深度验证

- **触发词**: `待办`, `待办行动`, `pending`, `list_pending_actions`, `未完成行动`
- **工具**: `list_pending_actions`
- **参数**: `days` (默认7，0表示所有)
- **说明**: 列出所有未完成的行动项，按紧急程度排序（过期优先）。返回结构化数据，支持外部智能体（如龙虾）消费和推送提醒

### Ship-Learn-Next 计划
- **触发词**: `ship`, `plan`, `create_ship_plan`, `实践计划`
- **工具**: `create_ship_plan`
- **参数**: `topic` (必填), `focus` (可选), `duration_weeks` (可选)
- **说明**: 只负责读取知识库素材，返回给 AI，AI 生成计划后调用 `save_ship_plan`

- **触发词**: `save_plan`, `保存计划`, `save_ship_plan`
- **工具**: `save_ship_plan`
- **参数**: `plan_name` (必填), `source_topic` (必填), `learning_goal` (必填), `expected_outcomes` (必填, list), `weeks` (必填, list of dict), `duration_weeks` (可选)
- **说明**: 在 `create_ship_plan` 返回知识素材后，AI 生成个性化计划，再调用此工具保存

- **触发词**: `track`, `track_iteration`, `迭代记录`
- **工具**: `track_iteration`
- **参数**: `plan_id`, `week`, `ship_result`, `learn_reflection`, `next_adjustment`

- **触发词**: `list_plans`, `计划列表`, `list_ship_plans`
- **工具**: `list_ship_plans`

- **触发词**: `export_ppt`, `导出PPT`, `export_plan_to_ppt`
- **工具**: `export_plan_to_ppt`
- **参数**: `plan_id`, `style` (可选)

### LifeOS 人际建模与事件决策
- **触发词**: `manage_people`, `人物`, `人物管理`, `people`
- **工具**: `manage_people`
- **参数**: `action` (必填: list | get | add | update | delete | search), `person_id` (get/update/delete 时必填), `data` (JSON 字符串, add/update/search 时使用)
- **说明**: 管理人物画像（people.json），traits/tags/interaction_summary 为追加模式，relation/org 为合并更新模式
- **常用操作**:
  - `manage_people(action="list")` — 列出所有人物
  - `manage_people(action="get", person_id="tianpeng")` — 查看完整画像
  - `manage_people(action="add", data='{"id":"xxx","name":"xxx","org":{"department":"xxx"}}')` — 新增人物
  - `manage_people(action="update", person_id="tianpeng", data='{"traits":["新特征"],"notes":"新认知"}')` — 更新画像
  - `manage_people(action="search", data="领导")` — 搜索人物

- **触发词**: `create_event`, `新事件`, `记录事件`, `事件`
- **工具**: `create_event`
- **参数**: `title` (必填), `description` (必填), `domain` (默认 work), `event_type` (默认 routine), `urgency` (默认 medium), `people` (list, 可选), `emotion` (默认 平静)
- **说明**: 创建事件文档骨架，根据 urgency 自动选完整/轻量模板。创建后自动调用 `analyze_event`

- **触发词**: `analyze_event`, `分析事件`
- **工具**: `analyze_event`
- **参数**: `event_path` (必填, 事件文件完整路径)
- **说明**: 第一步 IO，读取事件+关联人物画像+历史事件。返回上下文给 AI 生成分析后调用 `save_event_analysis`

- **触发词**: `save_event_analysis`, `保存分析`
- **工具**: `save_event_analysis`
- **参数**: `event_path` (必填), `section` (必填: 事件剖析 | 处理原则 | 处理建议 | 预演模拟 | checklist | 复盘 | AI建议), `content` (必填, Markdown)
- **说明**: 将 AI 分析写入事件文档的对应章节

- **触发词**: `review_event`, `复盘事件`, `事件复盘`
- **工具**: `review_event`
- **参数**: `event_path` (必填)
- **说明**: 第一步 IO，读取完整事件+执行记录+关联人物。AI 生成复盘后调用 `save_event_analysis(section='复盘')` + `manage_people(action='update')` 回写画像

- **触发词**: `search_events`, `搜索事件`, `历史事件`
- **工具**: `search_events`
- **参数**: `query` (可选), `event_type` (可选), `domain` (可选), `people` (可选, list), `status` (可选), `days` (可选)
- **说明**: 多维度搜索历史事件，用于决策前查询类似经验

### LifeOS 完整事件处理流程（AI 行为指引）

当用户输入事件叙述时，AI 应自动执行以下流程：

1. **识别人物**：从叙述中识别涉及的人物
   - 已有人物 → 记录 person_id
   - 新人物 → 调用 `manage_people(action="add")` 创建骨架
2. **创建事件**：调用 `create_event`（自动推断 event_type, urgency, people）
3. **读取上下文**：调用 `analyze_event` 获取人物画像+历史事件
4. **AI 生成分析**：基于上下文生成事件剖析/处理原则/处理建议/预演模拟/Checklist
5. **保存分析**：对每个章节调用 `save_event_analysis`
6. **事件完成后**：用户要求复盘时，调用 `review_event` → AI 复盘 → `save_event_analysis` + `manage_people(action="update")` 回写人物画像

### 周/月复盘
- **触发词**: `weekly`, `周报`, `周复盘`, `weekly_review`, `本周总结`
- **工具**: `weekly_review`
- **参数**: `week_offset` (默认0, 0=本周, -1=上周), `prompt_name` (可选，风格模板如 "tools/周报风格")
- **说明**: 聚合工作日志、知识卡片、反思、Ship 计划进度，返回给 AI。AI 生成周报后调用 `save_weekly_review`

- **触发词**: `save_weekly`, `保存周报`, `save_weekly_review`
- **工具**: `save_weekly_review`
- **参数**: `week_label` (必填, 如 2026-W11), `highlights` (必填, list), `knowledge_summary` (必填), `practice_progress` (必填), `insights` (必填), `next_focus` (必填, list), `content` (可选，自定义格式)
- **说明**: 保存 AI 生成的周报到 `space/crafted/reviews/`

- **触发词**: `monthly`, `月报`, `月复盘`, `monthly_review`, `本月总结`
- **工具**: `monthly_review`
- **参数**: `month_offset` (默认0, 0=本月, -1=上月), `prompt_name` (可选，风格模板)
- **说明**: 聚合本月数据+周报摘要+主题分布，返回给 AI。AI 生成月报后调用 `save_monthly_review`

- **触发词**: `save_monthly`, `保存月报`, `save_monthly_review`
- **工具**: `save_monthly_review`
- **参数**: `month_label` (必填, 如 2026-03), `theme` (必填), `achievements` (必填, list), `knowledge_graph` (必填), `growth_track` (必填), `next_okr` (必填, list), `content` (可选)
- **说明**: 保存 AI 生成的月报

### 文章生成
- **触发词**: `draft`, `写文章`, `draft_article`, `文章素材`, `撰写`
- **工具**: `draft_article`
- **参数**: `topic` (可选，主题过滤), `focus` (可选，关键词), `style` (默认 insight，可选 tutorial | story | listicle), `days` (默认30，回溯天数), `prompt_name` (可选，风格模板)
- **说明**: 聚合知识卡片、反思、笔记作为素材返回给 AI。AI 撰写文章后调用 `save_article`
- **风格说明**:
  - `insight`: 洞察型，观点先行，论据支撑
  - `tutorial`: 教程型，步骤清晰，实操为主
  - `story`: 叙事型，以经历串联观点
  - `listicle`: 清单型，N 个要点并列

- **触发词**: `save_article`, `保存文章`, `发布文章`
- **工具**: `save_article`
- **参数**: `title` (必填), `content` (必填, Markdown), `topic` (可选), `tags` (可选, list), `sources` (可选, list, 引用源路径), `publish_to` (可选, iwiki | wechat_draft)
- **说明**: 保存 AI 生成的文章到 `space/crafted/writing/`

- **触发词**: `list_articles`, `文章列表`, `我的文章`
- **工具**: `list_articles`
- **参数**: `topic` (可选), `days` (默认90)
- **说明**: 列出已有文章，避免重复创作

### 创作追踪
- **触发词**: `track`, `track_creation`, `创作追踪`, `视频数据`, `抖音数据`
- **工具**: `track_creation`
- **参数**: `raw_data` (必填，从抖音创作者后台复制的表格数据)
- **说明**: 解析数据、计算指标、评估健康度/潜力、生成 `tracker_YYYYMMDD.md`。返回结构化数据 + 历史横向对比给 AI 分析，AI 分析后调用 `save_tracker_analysis` 保存。
- **使用方式**: 用户直接粘贴从抖音创作者后台复制的数据，AI 自动识别并调用此工具
- **存储位置**: `space/crafted/tracker/tracker_YYYYMMDD.md`

- **触发词**: `save_analysis`, `保存分析`, `save_tracker_analysis`
- **工具**: `save_tracker_analysis`
- **参数**: `tracker_file` (必填，tracker 文件完整路径), `analysis` (必填，AI 生成的深度分析 Markdown)
- **说明**: 将 AI 深度分析保存到 tracker 文件的 "AI 深度分析" 章节

- **AI 分析职责**:
  1. **核心问题诊断**：哪些指标有严重问题？根因是什么？
  2. **流量漏斗分析**：找出漏斗断裂点
  3. **内容矩阵定位**：四象限分析（播放量 × 互动率）
  4. **对照实验建议**：设计 A/B 测试验证假设
  5. **下一步行动**：3 个最高优先级的可执行行动

- **横向对比（A/B 测试支持）**:
  - 工具自动读取历史 tracker 文件
  - 识别相似标题的内容做数据对比
  - 支持多版本内容效果对比分析

- **潜力作品判定条件**：
  - 互动率高（≥5%）但播放量低（<100）→ 内容好但入口差，重做标题/封面
  - 2s跳出高（>50%）但5s完播还行（>30%）→ 封面问题，优化封面设计
  - 播放量高（>500）但完播率极低（<2%）→ 钩子失效，重设计前20s节奏

### Prompt 风格模板使用说明

周/月复盘和文章生成工具都支持 `prompt_name` 参数来引入风格模板：

1. **模板位置**: `space/crafted/prompts/{category}/{name}.md`
2. **引用方式**: 
   - 完整路径: `prompt_name="tools/周报风格"`
   - 仅名称: `prompt_name="周报风格"`（自动搜索所有分类）
3. **模板效果**: 工具返回素材时会附带风格模板内容，AI 据此调整输出风格
4. **推荐用法**: 
   - 先用 `manage_prompt(action="add")` 创建风格模板
   - 调用复盘/文章工具时指定 `prompt_name`

## 使用规则

1. 当用户输入匹配到触发词时，直接调用对应 MCP 工具，不需要额外确认
2. 如果缺少必填参数，向用户询问
3. 工具调用格式：使用 `mcp_call_tool(serverName="thirdspace", toolName="xxx", arguments="...")`
4. 简写也能识别，如 `generate("/path/to/project")` 等同于调用 `generate_project_doc`

### 多角色 AI 协作系统

- **触发词**: `角色`, `roles`, `list_roles`, `角色列表`
- **工具**: `list_roles`
- **说明**: 列出所有可用角色及状态

- **触发词**: `切换角色`, `activate`, `activate_role`, `启动角色`
- **工具**: `activate_role`
- **参数**: `role_name` (必填: marketing | product | tech | business | operations)
- **说明**: 切换当前 AI 角色，加载对应 System Prompt 和知识背景

- **触发词**: `角色上下文`, `role_context`, `角色信息`
- **工具**: `role_context`
- **参数**: `role_name` (必填)
- **说明**: 获取角色完整上下文（知识库摘要、最近产出、待办事项）

### 营销角色工具

- **触发词**: `发小红书`, `内容草稿`, `draft_content`, `写文案`, `推广内容`
- **工具**: `draft_content`
- **参数**: `topic` (必填), `platform` (默认 xiaohongshu: xiaohongshu | douyin | bilibili | jike), `style` (默认 "痛点先行")
- **说明**: 从 vault 检索素材，按平台格式准备内容上下文。AI 生成内容后调用 `save_draft_content` 保存

- **触发词**: `保存草稿`, `save_draft`, `save_draft_content`
- **工具**: `save_draft_content`
- **参数**: `output_path` (必填，由 draft_content 返回), `title` (必填), `content` (必填), `platform` (必填), `tags` (可选，逗号分隔)

- **触发词**: `钩子诊断`, `diagnose_hook`, `检查开头`, `hook`
- **工具**: `diagnose_hook`
- **参数**: `content` (必填，待诊断的内容文本)
- **说明**: 基于 dbskill 钩子诊断方法论，返回诊断框架。AI 做评分和改进建议

- **触发词**: `生成图片`, `配图`, `generate_role_image`, `图片生成`
- **工具**: `generate_role_image`
- **参数**: `markdown_content` (必填), `export_format` (默认 xhs: xhs | pyq | free), `cover_title` (可选), `cover_subtitle` (可选), `output_dir` (可选)
- **说明**: 调用 mkd2pic 无头浏览器生成精美图片

- **触发词**: `发布提醒`, `publish`, `publish_reminder`, `安排发布`
- **工具**: `publish_reminder`
- **参数**: `content_path` (必填), `platform` (必填), `scheduled_time` (可选), `notes` (可选)
- **说明**: 在 todos.md 创建高优先级发布提醒

### 产品角色工具

- **触发词**: `产品规格`, `PRD`, `draft_product_spec`, `功能设计`
- **工具**: `draft_product_spec`
- **参数**: `product_name` (必填), `feature_description` (可选)
- **说明**: 收集产品规格文档素材和模板。AI 生成后调用 `save_product_spec` 保存

- **触发词**: `保存规格`, `save_product_spec`
- **工具**: `save_product_spec`
- **参数**: `output_path` (必填), `content` (必填)

- **触发词**: `用户反馈`, `feedback`, `gather_user_feedback`
- **工具**: `gather_user_feedback`
- **参数**: `product_name` (必填), `days` (默认30)

- **触发词**: `更新路线图`, `roadmap`, `update_roadmap`
- **工具**: `update_roadmap`
- **参数**: `product_name` (必填), `milestone` (必填), `status` (必填: planned | in_progress | done | blocked), `notes` (可选)

### 商业角色工具

- **触发词**: `收入报告`, `revenue`, `revenue_report`
- **工具**: `revenue_report`
- **参数**: `period` (默认 monthly: weekly | monthly | quarterly)
- **说明**: 收集商业数据。AI 生成报告后调用 `save_business_doc` 保存

- **触发词**: `定价分析`, `pricing`, `pricing_analysis`
- **工具**: `pricing_analysis`
- **参数**: `product_name` (必填)

- **触发词**: `转化漏斗`, `funnel`, `conversion_funnel`
- **工具**: `conversion_funnel`
- **参数**: `product_name` (必填)

- **触发词**: `保存商业文档`, `save_business_doc`
- **工具**: `save_business_doc`
- **参数**: `output_path` (必填), `content` (必填)

### 技术角色工具

- **触发词**: `技术方案`, `tech_spec`, `架构设计`
- **工具**: `tech_spec`
- **参数**: `feature_name` (必填), `context` (可选)
- **说明**: 收集技术上下文。AI 生成方案后调用 `save_tech_spec` 保存

- **触发词**: `保存技术方案`, `save_tech_spec`
- **工具**: `save_tech_spec`
- **参数**: `output_path` (必填), `content` (必填)

### 运营角色工具

- **触发词**: `用户洞察`, `user_insights`, `运营数据`
- **工具**: `user_insights`
- **参数**: `product_name` (可选), `days` (默认14)

- **触发词**: `社群摘要`, `community_digest`, `社群动态`
- **工具**: `community_digest`
- **参数**: `days` (默认7)

### 视频生成工具（my-artifacts）

- **触发词**: `视频脚本`, `generate_video_script`, `短视频脚本`, `口播稿`
- **工具**: `generate_video_script`
- **参数**: `content` (必填, Markdown 原文或主题观点), `topic` (可选, 作品目录名), `style` (默认 teach: teach | story)
- **说明**: 读取 my-artifacts 配置和 Prompt 模板，返回素材给 AI。AI 生成口播稿后调用 `save_video_script` 保存

- **触发词**: `保存脚本`, `save_video_script`, `保存口播稿`
- **工具**: `save_video_script`
- **参数**: `work_dir` (必填, 由 generate_video_script 返回), `script_content` (必填), `script_full_content` (可选)

- **触发词**: `渲染视频`, `render_video`, `生成视频`, `导出视频`
- **工具**: `render_video`
- **参数**: `work_dir` (必填), `platform` (默认 both: douyin | xiaohongshu | both), `tts_voice` (可选)
- **说明**: 调用 Puppeteer 截帧 + TTS + ffmpeg 渲染最终短视频。前提：work_dir 中已有 vertical.html 和 script-full.md

### 视频转写工具（NoteClear）

- **触发词**: `转写视频`, `transcribe_video`, `视频笔记`, `视频转文字`, `视频总结`
- **工具**: `transcribe_video`
- **参数**: `source` (必填, B站/YouTube URL 或本地视频路径), `output_topic` (默认 reading)
- **说明**: 调用 NoteClear 服务转写视频语音并生成结构化摘要。完成后建议调用 `save_knowledge_card` 保存为知识卡片

### 飞书推送工具（lark-cli）

- **触发词**: `发飞书`, `推送飞书`, `send_lark_message`, `飞书消息`
- **工具**: `send_lark_message`
- **参数**: `content` (必填, 消息内容), `msg_type` (默认 text: text | markdown)
- **说明**: 通过 lark-cli 发送飞书消息给自己

- **触发词**: `每日简报`, `push_daily_briefing`, `早间推送`, `今日简报`
- **工具**: `push_daily_briefing`
- **参数**: 无
- **说明**: 自动读取待办任务、习惯清单、昨日焦点，组装 Markdown 推送到飞书

- **触发词**: `晚间提醒`, `push_evening_reminder`, `日记提醒`
- **工具**: `push_evening_reminder`
- **参数**: 无
- **说明**: 检查今日日记是否已创建，推送个性化日记提醒到飞书

- **触发词**: `飞书任务`, `create_lark_task`, `创建飞书任务`
- **工具**: `create_lark_task`
- **参数**: `title` (必填), `due_date` (可选, YYYY-MM-DD), `notes` (可选)
- **说明**: 在飞书任务中心创建新任务

### 互联网趋势研究（last30days-skill）

- **触发词**: `研究趋势`, `research_trend`, `互联网趋势`, `热点研究`, `竞品调研`, `市场趋势`
- **工具**: `research_trend`
- **参数**: `topic` (必填, 研究主题), `days` (默认 30, 最大 90)
- **说明**: 多源并行搜索（Reddit、X、YouTube、HackerNews 等），返回结构化聚合结果。跨角色通用：营销找热点、产品做竞品调研、商业看市场

### 营销发布完整工作流（AI 行为指引）

当用户要求"帮我发小红书/抖音/B站"时，AI 应自动执行以下流程：

1. **切换角色**: `activate_role("marketing")` — 加载营销思维
2. **收集素材**: `draft_content(topic, platform, style)` — 获取素材和格式要求
3. **AI 生成内容** — 基于素材撰写文案
4. **保存草稿**: `save_draft_content(...)` — 保存到 content-queue
5. **诊断钩子**: `diagnose_hook(content)` — 检查开头质量，必要时优化
6. **生成图片**: `generate_role_image(content, format)` — mkd2pic 渲染配图
7. **发布提醒**: `publish_reminder(...)` — 创建待办提醒用户审核发布

### 短视频制作完整工作流（AI 行为指引）

当用户要求"帮我做短视频/教学视频"时，AI 应自动执行以下流程：

1. **切换角色**: `activate_role("marketing")` — 加载营销思维
2. **准备素材**: `generate_video_script(content, topic)` — 获取模板和配置
3. **AI 生成脚本** — 根据模板生成口播稿
4. **保存脚本**: `save_video_script(work_dir, script, script_full)` — 保存到作品目录
5. **AI 生成幻灯片** — 生成 vertical.html（AI 排版）
6. **渲染视频**: `render_video(work_dir, platform)` — Puppeteer + TTS + ffmpeg 合成

### 视频转笔记工作流（AI 行为指引）

当用户要求"帮我总结这个视频/转写这个视频"时：

1. **提交转写**: `transcribe_video(source, output_topic)` — 调用 NoteClear 服务
2. **AI 精炼内容** — 基于摘要和转写文本生成知识卡片
3. **保存卡片**: `save_knowledge_card(...)` — 保存为 Obsidian 知识卡片
