# 营销发布工作流

## 触发条件
用户要求生成推广内容、发小红书/抖音/B站/即刻帖子

## 完整流程

### Step 1: 角色切换
```
activate_role("marketing")
→ 加载营销角色 System Prompt + 知识背景
→ AI 进入营销思维模式
```

### Step 2: 素材收集 + 内容生成
```
draft_content(topic="主题", platform="xiaohongshu", style="痛点先行")
→ 自动从 vault 检索相关素材（产品文档、反思、用户反馈）
→ 返回素材 + 平台规范给 AI
→ AI 按平台格式生成：标题 + 正文 + 标签 + 分页文案
→ save_draft_content() 保存到 crafted/content-queue/
```

### Step 3: 钩子诊断
```
diagnose_hook(content=第一张卡片文案)
→ 返回钩子诊断框架（停留力/共鸣感/承诺感）
→ AI 根据框架评分并给出改进建议
→ AI 优化文案后重新保存
```

### Step 4: 图片生成
```
generate_role_image(markdown_content=分页文案, format="xhs")
→ mkd2pic Playwright 无头渲染
→ 生成 3-6 张图片（封面 + 内容卡片）
→ 保存到 crafted/content-queue/images/
→ 返回图片路径列表
```

### Step 5: 发布提醒
```
publish_reminder(content_path=..., platform="xiaohongshu", scheduled_time="18:00")
→ 在 todos.md 中创建高优先级发布提醒
→ 提示用户审核并发布
```

### Step 6: 用户审核
```
用户打开 crafted/content-queue/ 目录
→ 审核文案和图片
→ 微调内容
→ 手动发布到对应平台
→ 在 Obsidian 中勾选 todos.md 的发布提醒
```

## 平台适配表

| 平台 | 图片格式 | 图片数量 | 文案长度 | 关键要求 |
|------|----------|----------|----------|----------|
| 小红书 | xhs (3:4) | 3-6 | ≤1000字 | 标题有emoji, 标签6-10个 |
| 抖音图文 | pyq (9:16) | 5-9 | ≤500字 | 每图一个观点 |
| B站 | free (16:9) | 1-3 | ≥800字 | 深度优先 |
| 即刻 | free (1:1) | 1-2 | ≤300字 | 互动感强 |

## 注意事项
- 所有内容必须基于 vault 中的真实素材，不得编造
- 每条内容开头 3 秒是生死线，必须用 diagnose_hook 检查
- 图片和文案保存在同一目录下，便于 Obsidian 预览
- 发布提醒自动加 ⏫ 高优先级标记
