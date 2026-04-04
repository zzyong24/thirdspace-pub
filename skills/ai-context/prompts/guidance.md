## AI Context 索引更新指引

纯 IO 工具，扫描 vault 文件系统并刷新 `ai-context/` 下的索引文件。

### 工具用法

`update_ai_context(section)` 支持以下范围：
- `profile`: 只更新 profile.md 的动态区（内容统计、最近关注方向）
- `vault-map`: 重新扫描目录结构，重新生成 vault-map.md
- `scenes`: 校验场景文件中引用的路径是否仍然存在
- `all`: 执行以上全部操作

### 使用场景

- 知识库结构发生较大变化后（新增/删除主题、批量导入内容）
- 定期维护（每周一次即可）
- 发现 AI 上下文信息过时时
