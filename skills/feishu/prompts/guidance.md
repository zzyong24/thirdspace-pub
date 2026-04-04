## 飞书集成使用指引

通过 lark-cli 与飞书交互：读取文档、发送消息、推送简报、创建任务。

### 工具用法

- `feishu_read_doc(doc_url)`: 读取飞书文档或 Wiki 内容。支持 `/wiki/` 和 `/docx/` 链接。
- `send_lark_message(content, msg_type)`: 给自己发飞书消息。默认 markdown 格式，支持加粗、列表等富文本。
- `push_daily_briefing()`: 推送每日早间简报（自动聚合待办、习惯、焦点）。适合每天早上 9 点调用。
- `push_evening_reminder()`: 推送晚间日记提醒（检查日记和反思状态）。适合每天晚上 10 点调用。
- `create_lark_task(title, due_date, notes)`: 在飞书任务中心创建任务，支持设置截止日期。

### 使用场景

- 需要推送提醒、进度更新到飞书时
- 收集飞书文档内容到知识库时（配合 collect_content 使用）
- 定时自动化场景（早间简报、晚间提醒）
