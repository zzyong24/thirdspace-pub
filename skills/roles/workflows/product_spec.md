# 产品规格工作流

## 触发条件
用户要求设计新功能、写 PRD、产品规划

## 完整流程

### Step 1: 角色切换
```
activate_role("product")
→ 加载产品角色 System Prompt + 知识背景
```

### Step 2: 需求素材收集
```
draft_product_spec(product_name="产品名", feature_description="功能描述")
→ 扫描 vault 中的产品文档、用户反馈、roadmap
→ 返回素材 + PRD 模板给 AI
→ AI 生成产品规格文档
→ save_product_spec() 保存到 crafted/product/
```

### Step 3: 用户反馈收集（可选）
```
gather_user_feedback(product_name="产品名", days=30)
→ 扫描 tracker/、reflections/ 中的反馈
→ AI 聚类分析痛点和需求优先级
```

### Step 4: Roadmap 更新
```
update_roadmap(product_name="产品名", milestone="里程碑", status="in_progress")
→ 更新或创建 roadmap 文件
→ 自动记录更新时间
```

### Step 5: 触发下游角色
```
产品规格文档保存到 crafted/product/ 后：
→ 营销角色可扫描新功能 → 准备推广内容
→ 技术角色可阅读规格 → 开始技术方案
→ 商业角色可感知更新 → 评估定价影响
```

## 产出物
- `crafted/product/{date}_{product}_spec.md` — 产品规格文档
- `crafted/roadmap/{product}_roadmap.md` — Roadmap 文件
