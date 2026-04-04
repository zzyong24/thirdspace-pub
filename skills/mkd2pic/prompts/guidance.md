## Markdown 转图片使用指引

通过 Playwright 无头浏览器将 Markdown 渲染为精美图片。

### 工具用法

- `md2img_export`: 渲染 Markdown 为图片
  - `mode`: multi（多图 ZIP，默认）| single（单图 PNG）| pdf
  - `export_format`: xhs（小红书 3:4，默认）| pyq（朋友圈 9:16）| free
  - `cover_title` / `cover_subtitle`: 封面标题（multi 模式可选）
  - content 和 file_path 二选一，都传以 content 优先

- `md2img_get_config`: 查看当前样式预设（页眉/页脚/背景/字号/边距）

- `md2img_update_config`: 修改样式预设（深度合并，只传需要改的字段）

### 常用场景

- 文章 → 小红书图片卡片
- 知识点 → 朋友圈分享图
- 内容 → 精美 PDF

### 注意

- 样式预设从 `madopic_config.json` 读取，修改后需重启 MCP 生效
- 支持中文完美渲染
