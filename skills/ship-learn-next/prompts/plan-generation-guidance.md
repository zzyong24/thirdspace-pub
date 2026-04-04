## Ship-Learn-Next 计划生成指引

收到 `create_ship_plan` 返回的知识素材后，生成迭代实践计划并调用 `save_ship_plan` 保存。

### 计划设计原则

Ship-Learn-Next 是一个以交付驱动学习的迭代框架：
- **Ship**: 每周必须交付一个最小可验收的产出物
- **Learn**: 围绕交付过程中的痛点进行针对性学习
- **Next**: 基于本周反思调整下周方案

### 需要生成的字段

1. `plan_name`: 计划名称
2. `source_topic`: 来源主题（从素材元数据获取）
3. `learning_goal`: 学习目标（一句话描述）
4. `expected_outcomes`: 预期成果列表
5. `weeks`: 每周计划列表，每周包含：
   - `theme`: 本周主题
   - `ship_task`: 交付任务（具体、可验收）
   - `ship_criteria`: 验收标准（明确的「做了/没做」判定）
   - `learn_prompts`: 学习反思问题列表
6. `duration_weeks`: 周数

### 关键要求

- 交付任务必须是**最小可验收**的，不是「学完XX」而是「产出XX」
- 每周难度递进，但每周都独立可完成
- 验收标准要具体到可以打勾
