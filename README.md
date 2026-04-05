# ThirdSpace - 数字第三空间

> **不是工具，而是搭档。**
> 
> 一套基于 MCP 协议的个人知识管理系统，让你和 AI 共同构建可持续运转的知识基础设施。

<p align="center">
  <img src="https://img.shields.io/badge/MCP-Protocol-blue" alt="MCP">
  <img src="https://img.shields.io/badge/Obsidian-Compatible-purple" alt="Obsidian">
  <img src="https://img.shields.io/badge/Ship--Learn--Next-Framework-green" alt="SLN">
</p>

---

## 核心亮点

### 1. 一切皆 Item，Topic 是唯一分类轴

所有内容资产（笔记、知识卡片、Prompt、日志、计划、事件、反思、项目文档）都是 **Item**，统一存储、统一检索、统一统计。**Topic** 是唯一的分类轴，新内容写入时自动创建 Topic。

```yaml
# 统一 Frontmatter
---
type: "note"
topic: "reading"
origin: "crafted"
source: "mcp"
created: "2026-03-05 14:30:00"
tags: ["reading", "note", "crafted"]
---
```

### 2. Tool → AI → Tool 协作模式

MCP 工具只负责 IO（读写数据、抓取网页、扫描文件），所有智能输出（摘要、分析、计划生成）由 AI 完成：

```
1. collect_content（IO）：抓取网页原文 → 返回给 AI
2. AI（LLM）：阅读原文 → 生成摘要/要点/思考问题
3. save_knowledge_card（IO）：保存知识卡片
```

### 3. 知识 → 实践 的完整闭环

内置 **Ship-Learn-Next** 实践框架 + **深度反思系统**：

```
SHIP (交付) → LEARN (反思) → NEXT (迭代)
     ↑                            ↓
     └──── 持续循环成长 ──────────┘
```

反思系统的完整链路：

```
阅读 → 知识卡片（3 个思考问题：连接层/挑战层/行动层）
  → 用户回答 → 反思（Mirror/Deepen/Bridge）
  → 用户回答 Deepen → 闭环点评（含挑战回合 + 素材标记 + 行动提醒）
  → 行动执行 → 行动验证（verify_bridge_actions）
  → 每 5-6 篇 → 跨反思模式识别（meta_reflection）
```

### 4. 内容身份分离

| 类型 | 存放位置 | 特点 |
|------|----------|------|
| **原生内容** | `space/crafted/` | 你的思考、创作、复盘 |
| **收集内容** | `space/found/` | 外部文章、笔记、资料 |
| **原始数据** | `flux/` | 抓取原文、原始备份（Git 忽略） |

### 5. 主题自动演进

写入新内容时，如果 Topic 不存在会自动创建并注册到 `topics.json`。支持：

- **自动创建** - 写入时 `ensure_topic()` 自动注册
- **重新统计** - `manage_topic(action="recount")` 校准计数
- **合并建议** - `manage_topic(action="suggest_merge")` 检测相似主题

### 6. Obsidian 原生兼容

输出的 Markdown 100% 兼容 Obsidian，支持 Frontmatter、层级标签、双向链接、Graph View。

---

## 架构设计

### ItemManager - 统一数据层

```
ItemManager
├── Topic 管理     ensure_topic / create / update / delete / recount
├── Item 写入     save_item / update_item / append_to_item
├── Item 检索     list_items / search_items / get_recent
└── 统计          stats() → {total, by_topic, by_type, topic_count}
```

### 目录结构

```
thirdspace/
├── src/ts/
│   ├── mcp_server.py         # MCP Server（所有工具定义）
│   ├── items/manager.py      # ItemManager 统一数据层
│   ├── config/settings.py    # 配置管理
│   └── extractors/           # 网页内容提取器
│
├── skills/                   # Skill 扩展
│   ├── ship-learn-next/      # 实践学习框架
│   ├── mvp-project/          # 项目文档生成
│   ├── worklog/              # 工作日志
│   ├── reflect/              # 反思引擎
│   ├── lifeos/               # 人际建模与事件决策
│   ├── actions/              # 行动追踪系统（v2 统一 JSON）
│   ├── review/               # 周/月复盘
│   ├── article/              # 文章生成
│   ├── creation-tracking/    # 创作追踪
│   ├── video-analyzer/       # 视频截帧分析
│   └── feishu/               # 飞书文档读写引擎
│
├── scripts/
│   └── feishu_auth.py        # 飞书 OAuth 授权脚本
│
└── config.yaml               # 主配置文件（飞书凭证填写在 config.local.yaml）

vault/                        # 数据目录（独立于工程）
├── space/                    # Obsidian Vault（Git 备份）
│   ├── crafted/              # 原创内容
│   └── found/                # 收集内容
└── flux/                     # 原始数据（Git 忽略）
    ├── topics.json           # 主题注册表
    └── intake/               # 收集的原文
```

---

## 快速开始

### 一键安装（推荐）

```bash
git clone https://github.com/zzyong24/thirdspace-pub
cd thirdspace-pub
bash install.sh
```

脚本会自动完成：

- ✅ 创建 Python 虚拟环境并安装所有依赖（含 PDF 支持 pymupdf）
- ✅ 初始化 Vault 目录结构
- ✅ 生成 `config.yaml`（自动写入 Vault 路径）
- ✅ 部署 NoteClear 视频转录服务（如检测到 Node 20+ 且提供了目录）
- ✅ 生成 `mcp-config.json`（直接粘贴到 IDE 即可）
- ✅ 安装 `.codebuddy/rules/` AI 协作规则

安装完成后按脚本提示，把 `mcp-config.json` 的内容粘贴到 CodeBuddy / Claude Code 的 MCP 配置中即可。

**参数说明**：

```bash
bash install.sh --vault ~/my-vault      # 指定 Vault 路径，跳过路径询问
bash install.sh --noteclear ~/NoteClear # 指定 NoteClear 目录
bash install.sh --skip-noteclear        # 跳过 NoteClear 安装
```

---

### 手动安装（高级用户）

<details>
<summary>展开手动安装步骤</summary>

**1. 安装 Python 依赖**

```bash
cd thirdspace-pub
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
pip install pymupdf   # PDF 支持
```

**2. 初始化 Vault**

```bash
python3 scripts/init_vault.py ~/my-vault
```

**3. 生成配置**

```bash
cp config.example.yaml config.yaml
# 编辑 config.yaml，修改 sync.raw_dir 和 sync.context_dir 为你的 Vault 路径
```

**4. 配置 MCP Server**

在 Claude Code / CodeBuddy 的 MCP 配置中添加：

```json
{
  "mcpServers": {
    "thirdspace": {
      "command": "/path/to/thirdspace-pub/.venv/bin/python",
      "args": ["-m", "ts.mcp_server"],
      "cwd": "/path/to/thirdspace-pub",
      "env": { "PYTHONPATH": "/path/to/thirdspace-pub/src" }
    }
  }
}
```

**5. （可选）接入飞书**

```bash
# 将凭证写入 config.local.yaml
feishu:
  app_id: "cli_xxxxxxxxxxxxxxxx"
  app_secret: "xxxxxxxxxxxxxxxx"

# 运行 OAuth 授权
python scripts/feishu_auth.py
```

</details>

---

### 使用

```
你: 收集 https://mp.weixin.qq.com/s/xxx 这篇文章
AI: [collect_content → AI 生成摘要 → save_knowledge_card] 知识卡片已保存（含 3 个思考问题）

你: 记录一下今天关于 Agent 的想法
AI: [add_note] 笔记已添加到 ai 主题

你: 创建关于 Prompt Engineering 的学习计划
AI: [create_ship_plan → AI 生成计划 → save_ship_plan] 4 周迭代计划已创建

你: 查看所有主题
AI: [list_topics] 展示主题列表和内容统计

你: 对最近的知识卡片做一次反思
AI: [gather_reflections → AI 生成 Mirror/Deepen/Bridge → save_reflection] 反思已保存

你: 反思闭环
AI: [gather_reflection_closure → AI 生成闭环点评（含挑战回合+素材标记）→ save_reflection_closure]

你: 验证行动
AI: [verify_bridge_actions → AI 提出验证追问 → 用户回答 → save_action_verification]

你: 反思的反思
AI: [meta_reflection → AI 生成认知地图+行动转化诊断+成长轨迹 → add_note]

你: 打卡第2条，写了一篇口播稿
AI: [check_action → ✅ 打卡成功: [act_20260322_002]「每天写15分钟」| 🔥 连续 3 天]

你: 待办行动
AI: [list_actions → 列出所有未完成行动，过期标红、streak 断裂标记]

你: 添加一个每天散步的习惯
AI: [add_action(type=habit) → ✅ 行动已添加: [act_20260322_019] 每天散步20分钟]
```

---

## MCP 工具清单（88 个）

> ✅ 无额外依赖  ⚠️ 需要外部服务（见末尾说明）

| 分类 | 工具 | 说明 |
|------|------|------|
| **基础** | `list_topics` | 列出所有主题及统计 |
| | `manage_topic` | 主题 CRUD + recount + suggest_merge |
| | `get_context` | 获取主题内容概览 |
| | `query_context` | 跨主题搜索 |
| | `search_recent` | 按时间搜索 |
| **笔记** | `add_note` | 添加笔记 |
| **知识卡片** | `collect_content` | 抓取网页原文（IO） |
| | `save_knowledge_card` | 保存 AI 生成的知识卡片（IO） |
| | `collect_study` | 抓取高密度内容（视频/播客/教程）（IO） |
| | `save_study_doc` | 保存学习文档（IO） |
| **计划** | `create_ship_plan` | 读取知识素材（IO） |
| | `save_ship_plan` | 保存 AI 生成的计划（IO） |
| | `track_iteration` | 记录迭代结果 |
| | `list_ship_plans` | 列出所有计划 |
| | `export_plan_to_ppt` | 导出 PPT ⚠️ |
| **项目** | `generate_project_doc` | 扫描项目结构（IO） |
| | `save_project_doc` | 保存项目文档（IO） |
| **日志** | `create_worklog` | 创建今日日志 |
| | `append_worklog` | 追加日志内容 |
| | `rebuild_worklog_index` | 重建日志索引 |
| | `auto_worklog` | 自动记录工作日志（Stop Hook 场景） |
| **Prompt** | `manage_prompt` | Prompt 库 CRUD + 移动 + 分类管理 |
| **反思** | `gather_reflections` | 采集深度思考素材（IO） |
| | `save_reflection` | 保存反思（IO） |
| | `gather_reflection_closure` | 读取追问回答（IO） |
| | `save_reflection_closure` | 保存闭环点评（IO） |
| | `verify_bridge_actions` | 提取 Bridge 行动项，准备验证（IO） |
| | `save_action_verification` | 保存行动验证结果（IO） |
| | `meta_reflection` | 跨反思模式识别（IO） |
| **LifeOS** | `manage_people` | 人物画像管理 |
| | `create_event` | 创建事件 |
| | `analyze_event` | 读取事件上下文（IO） |
| | `save_event_analysis` | 保存分析（IO） |
| | `review_event` | 读取复盘上下文（IO） |
| | `search_events` | 搜索历史事件 |
| **周/月复盘** | `weekly_review` | 聚合本周数据（IO） |
| | `save_weekly_review` | 保存周报（IO） |
| | `monthly_review` | 聚合本月数据（IO） |
| | `save_monthly_review` | 保存月报（IO） |
| **文章生成** | `draft_article` | 聚合素材供 AI 撰写（IO） |
| | `save_article` | 保存文章（IO） |
| | `list_articles` | 列出已有文章 |
| **口播优化** | `polish_voiceover` | 读取口播稿 + 优化提示词（IO） |
| | `save_voiceover_polish` | 追加优化内容到原稿（IO） |
| **创作追踪** | `track_creation` | 解析媒体后台数据、评估健康度/潜力（IO） |
| | `save_tracker_analysis` | 保存 AI 深度分析（IO） |
| **行动追踪** | `add_action` | 添加行动项（todo/daily/habit） |
| | `check_action` | 打卡，自动更新 streak |
| | `list_actions` | 多维过滤查询行动 |
| | `update_action` | 修改行动属性 |
| **视频分析** | `analyze_video` | 视频截帧分析 ⚠️ ffmpeg |
| | `save_video_analysis` | 保存视频分析报告（IO） |
| **视频生成** | `generate_video_script` | 准备视频脚本素材（IO） |
| | `save_video_script` | 保存视频脚本 |
| | `render_video` | 渲染短视频 ⚠️ ffmpeg + TTS + Puppeteer |
| | `transcribe_video` | 视频转结构化笔记 |
| **Markdown 转图片** | `md2img_export` | Markdown 转精美图片 ⚠️ mkd2pic 本地服务 |
| | `md2img_get_config` | 查看样式配置 |
| | `md2img_update_config` | 修改样式配置 |
| **角色扮演** | `activate_role` | 切换 AI 角色（营销/产品/技术/商业/运营/战略） |
| | `list_roles` | 列出所有可用角色 |
| | `role_context` | 获取角色完整上下文 |
| | `draft_content` | 为指定平台生成内容草稿（IO） |
| | `save_draft_content` | 保存内容草稿 |
| | `draft_product_spec` | 收集 PRD 上下文（IO） |
| | `save_product_spec` | 保存产品规格文档 |
| | `gather_user_feedback` | 收集用户反馈 |
| | `update_roadmap` | 更新产品 Roadmap |
| | `revenue_report` | 收集收入报告数据（IO） |
| | `pricing_analysis` | 定价分析数据（IO） |
| | `conversion_funnel` | 转化漏斗数据（IO） |
| | `save_business_doc` | 保存商业分析文档 |
| | `tech_spec` | 收集技术方案上下文（IO） |
| | `save_tech_spec` | 保存技术方案 |
| | `user_insights` | 汇总用户运营数据 |
| | `community_digest` | 生成社群动态摘要 |
| | `diagnose_hook` | 诊断内容开头的钩子质量 |
| | `generate_role_image` | 生成营销图片 ⚠️ mkd2pic |
| | `publish_reminder` | 创建内容发布提醒 |
| **飞书** | `feishu_read_doc` | 读取飞书文档 / Wiki ⚠️ 飞书 API Token |
| | `send_lark_message` | 发送飞书消息 ⚠️ lark-cli |
| | `push_daily_briefing` | 推送每日简报 ⚠️ lark-cli |
| | `push_evening_reminder` | 推送晚间提醒 ⚠️ lark-cli |
| | `create_lark_task` | 创建飞书任务 ⚠️ lark-cli |
| **研究** | `research_trend` | 多源并行搜索互联网趋势 |
| **AI 上下文** | `update_ai_context` | 更新 AI 上下文索引 |
| **工作台** | `session_briefing` | 获取当日 session 状态简报 |
| | `vault_place` | 返回精确 vault 路径 + frontmatter |
| | `verify_actions` | 验证行动进度审计 |

### 外部依赖说明

| 标记 | 依赖 | 获取方式 |
|------|------|----------|
| ⚠️ ffmpeg | 本地视频处理 | `brew install ffmpeg` |
| ⚠️ mkd2pic | Markdown 转图片本地服务 | [mkd2pic](https://github.com/zzyong24/mkd2pic) |
| ⚠️ lark-cli | 飞书消息推送 | 自行配置飞书自建应用 |
| ⚠️ 飞书 API Token | 飞书文档读写 | 飞书开放平台创建自建应用 |

不依赖外部服务的工具（约 70 个）开箱即用，只需配置 `vault_path`。



## 反思系统 — 从「想通」到「做到」

ThirdSpace 内置了一套完整的深度反思引擎，设计目标是**把阅读转化为行为改变**，而不仅仅是认知积累。

### 核心设计

**Mirror-Deepen-Bridge 三层递进**：

| 层次 | 做什么 | 价值 |
|------|--------|------|
| **Mirror** | 帮你看到自己看不到的认知模式 | 旁观者清 |
| **Deepen** | 苏格拉底式追问，逼你进入更深层次 | 从行为→情绪→创造 |
| **Bridge** | 把认知转化为最小可执行行动 | 想通→做到 |

### Deepen 追问三层次约束

每次反思的 Deepen 追问严格 3 个，分别覆盖：

1. **行为层**：一个可操作的练习/挑战
2. **情绪/动机层**：触达情绪或深层动机
3. **创造层**：用画面/故事/类比回应

### 知识卡片思考问题设计（3 个精准问题）

| 层次 | 目的 |
|------|------|
| **连接层** | 把新知嫁接到旧知（你的哪个经历与此对应？） |
| **挑战层** | 形成自己的观点（哪个部分你不同意或做不到？） |
| **行动层** | 锁定最小行动（只能拿走一个改变，改什么？） |

### 完整链路

```
阅读 → 知识卡片（3 个思考问题）
  → 用户回答
  → gather_reflections → AI 生成 Mirror/Deepen/Bridge → save_reflection
  → 用户回答 Deepen 追问
  → gather_reflection_closure → AI 闭环点评（含挑战回合 + 📌素材标记 + ⏰行动提醒）
  → save_reflection_closure
  → 行动执行
  → verify_bridge_actions → AI 验证追问 → 用户回答 → save_action_verification
  → 每 5-6 篇
  → meta_reflection → AI 跨反思模式识别（认知地图 + 行动诊断 + 成长轨迹）
```

### 闭环点评增强

- **挑战回合**：每 3 次闭环至少 1 次强挑战，打破舒适区
- **📌 内容素材**：标记可转化为对外内容的反思片段
- **⏰ 行动追踪**：列出 Bridge 行动项和建议验证时间
- **📋 自动行动提取**：闭环保存后自动提取 Bridge 行动项到统一 `actions.json`

### 行动追踪系统（v2 — 统一 JSON 数据源）

反思闭环后的行动项自动写入统一的 `actions.json`，**无需手动操作**：

```
save_reflection_closure
  ↓ 自动提取 Bridge 行动项
add_action → actions.json（唯一数据源）
  ↓ 自动渲染
action-board.md（只读看板，Obsidian 中查看）
  ↓
用户完成行动 → check_action(action_id, note)
  ↓ 自动更新 streak + 看板
全部完成 → 触发 verify_bridge_actions 深度验证
```

**三种行动类型**：

| 类型 | 说明 | streak 支持 |
|------|------|-------------|
| `todo` | 一次性待办 | ❌ 完成即结束 |
| `daily` | 每日打卡 | ✅ 恩典期 1 天 |
| `habit` | 长期习惯 | ✅ 恩典期 1 天 |

**看板自动渲染**：每次数据变更后自动更新 `action-board.md`，包含过期标红、streak 连续显示、本周打卡进度等。

**外部智能体消费**：直接读取 `actions.json`，无需解析 Markdown。

### 行动验证（补上「最后一公里」）

反思闭环 ≠ 真正闭环。`verify_bridge_actions` 从 Bridge 中提取行动项，AI 向用户发起验证追问：

- 「这条行动你做了吗？具体做了什么？」
- 「这条反思改变了你的哪个**具体行为**？如果答不上来，这条反思就还没闭环。」

### 跨反思模式识别（Meta-Reflection）

积累 5-6 篇反思后触发 `meta_reflection`，横向扫描所有反思：

- **认知地图**：识别反复出现的主题/情绪/行为模式
- **行动转化诊断**：哪类行动容易做到？哪类总是做不到？
- **成长轨迹**：从第一篇到最新一篇，认知的变化弧线
- **聚焦建议**：下阶段最应该攻克的 1 个核心问题

---

## 协作哲学

> "大多数人使用 AI 的方式是「消费」——让 AI 生成内容。
> 我们做的是「建设」——和 AI 一起搭建一个可持续运转的基础设施。"

---

## AI 协作规则文件

本项目包含用于 AI 协作开发的规则文件，位于 `docs/rules/` 目录：

| 文件 | 用途 |
|------|------|
| `mcp-tools.md` | MCP 工具快捷调用指南，定义触发词与工具映射关系 |
| `project-standards.md` | 工程规范，包括 Frontmatter 约束、工具设计原则等 |

### 迁移指南

如果你要在其他环境（如另一台电脑、新项目）中使用这些规则：

1. **创建规则目录**：
   ```bash
   mkdir -p .codebuddy/rules
   ```

2. **复制规则文件**（注意扩展名改为 `.mdc`）：
   ```bash
   cp thirdspace/docs/rules/mcp-tools.md .codebuddy/rules/mcp-tools.mdc
   cp thirdspace/docs/rules/project-standards.md .codebuddy/rules/project-standards.mdc
   ```

3. **添加 Frontmatter**（可选，用于配置自动加载）：
   ```yaml
   ---
   alwaysApply: true
   enabled: true
   ---
   ```
   将此 Frontmatter 添加到 `.mdc` 文件的开头。

规则文件放置到 `.codebuddy/rules/` 后，CodeBuddy 会在每次对话中自动加载这些规则，确保 AI 行为一致。

---

## License

MIT © zyongzhu

---

<p align="center">
  Built with ❤️ by Human + AI
</p>
