# ThirdSpace — AI 安装引导

> 本文件供 AI 工具（Claude Code、CodeBuddy 等）读取，用于引导用户完成 ThirdSpace 的安装、配置和初始化。
> 用户说「帮我安装 ThirdSpace」或「配置 MCP」时，请按照以下流程执行。

---

## 项目简介

ThirdSpace 是一套基于 MCP 协议的个人知识管理系统，提供 88 个 MCP 工具，让 AI 成为你的知识管理搭档。

- **核心**：笔记、知识卡片、反思、周报、行动追踪、LifeOS 等
- **数据**：全部存储在本地 Vault（Markdown 文件），兼容 Obsidian
- **协议**：标准 MCP，支持 Claude Code、CodeBuddy、Cursor 等所有 MCP 客户端

---

## 安装流程（AI 执行）

### Step 1：检测环境

```bash
python3 --version   # 需要 >= 3.10
which uv || which pip
```

如果没有 `uv`，建议安装（更快）：
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### Step 2：安装依赖

```bash
cd <thirdspace 项目根目录>

# 推荐用 uv
uv pip install -e .

# 或用 pip
pip install -e .
```

### Step 3：初始化 Vault

**询问用户** Vault 存放路径（默认建议 `~/vault`），然后执行：

```bash
python3 scripts/init_vault.py ~/vault
# 或用户指定的路径
```

初始化后会生成：
- `flux/topics.json` — 主题注册表（5 个预设主题）
- `ai-context/profile.md` — AI 上下文（需要用户填写个人信息）
- `ai-context/vault-map.md` — Vault 目录索引
- `space/` — 知识空间目录结构
- `.gitignore` — 排除私人数据

### Step 4：生成配置文件

```bash
cp config.example.yaml config.yaml
```

**必填项**（询问用户后修改）：

```yaml
sync:
  raw_dir: "~/vault/flux"       # 改为用户的 vault 路径
  context_dir: "~/vault/space"  # 改为用户的 vault 路径
```

**可选项**（按需配置，留空则对应功能不可用）：

```yaml
tools:
  mkd2pic_root: ""        # Markdown 转图片，留空跳过
  lark_cli_path: ""       # 飞书推送，留空跳过
  lark_user_id: ""        # 飞书用户 ID，留空跳过
  noteclear_url: ""       # 视频转笔记服务，留空跳过
  last30days_root: ""     # 趋势研究引擎，留空跳过
```

### Step 5：验证 MCP Server 能启动

```bash
cd <thirdspace 项目根目录>
python3 -m ts.mcp_server --help
```

如果没有报错，说明安装成功。

### Step 6：输出 MCP 配置

根据用户使用的工具，输出对应的配置片段：

#### Claude Code（`~/.claude/claude_mcp_config.json` 或 `~/Library/Application Support/Claude/claude_desktop_config.json`）

```json
{
  "mcpServers": {
    "thirdspace": {
      "command": "python3",
      "args": ["-m", "ts.mcp_server"],
      "cwd": "/用户的thirdspace目录"
    }
  }
}
```

#### CodeBuddy（MCP 配置面板）

```json
{
  "name": "thirdspace",
  "command": "python3",
  "args": ["-m", "ts.mcp_server"],
  "cwd": "/用户的thirdspace目录"
}
```

#### 使用 uv 时（推荐，自动管理依赖）

```json
{
  "mcpServers": {
    "thirdspace": {
      "command": "uv",
      "args": ["run", "--directory", "/用户的thirdspace目录", "python", "-m", "ts.mcp_server"]
    }
  }
}
```

---

## 安装完成后的验证

配置好 MCP 后，在对话框输入：

```
list_topics
```

如果返回主题列表，说明一切正常。

然后引导用户填写个人信息：

```
打开 <vault路径>/ai-context/profile.md，在「关于我」部分填写你的基本信息
```

---

## 常见问题排查

| 问题 | 原因 | 解决 |
|------|------|------|
| `ModuleNotFoundError: No module named 'ts'` | 未安装依赖或未在正确目录 | 在 thirdspace 根目录执行 `pip install -e .` |
| `FileNotFoundError: config.yaml` | 未生成配置文件 | 执行 `cp config.example.yaml config.yaml` |
| `KeyError: vault_path` | config.yaml 路径未修改 | 将 `sync.raw_dir` 和 `sync.context_dir` 改为实际路径 |
| MCP Server 无响应 | Python 版本不符 | 确认 `python3 --version >= 3.10` |
| `list_topics` 返回空 | Vault 未初始化 | 运行 `python3 scripts/init_vault.py <vault路径>` |

---

## 目录结构说明（供 AI 理解）

```
thirdspace/
├── CLAUDE.md              # 本文件（AI 安装引导）
├── README.md              # 项目说明（供人阅读）
├── config.example.yaml    # 配置模板
├── config.yaml            # 实际配置（不进 Git）
├── pyproject.toml         # Python 依赖
├── scripts/
│   └── init_vault.py      # Vault 初始化脚本
├── src/ts/
│   ├── mcp_server.py      # MCP Server 入口
│   ├── items/manager.py   # 统一数据层
│   ├── config/settings.py # 配置管理
│   └── tools/             # 88 个 MCP 工具实现
└── skills/                # Skill 扩展模块（15 个）

vault/                     # 数据目录（独立于工程，用户自定义路径）
├── flux/
│   ├── topics.json        # 主题注册表
│   └── intake/            # 网页抓取原文
├── space/
│   ├── crafted/           # 原创内容
│   └── found/             # 收集内容
└── ai-context/
    ├── profile.md         # 用户画像（AI 对话背景）
    └── vault-map.md       # Vault 内容索引
```

---

## 工具依赖（可选，留空不影响核心功能）

| 工具 | 功能 | 安装方式 |
|------|------|----------|
| ffmpeg | 视频截帧分析、短视频渲染 | `brew install ffmpeg` |
| mkd2pic | Markdown 转精美图片 | [github.com/zzyong24/mkd2pic](https://github.com/zzyong24/mkd2pic) |
| lark-cli | 飞书消息推送 | `npm install -g @nicepkg/lark-cli` |
| NoteClear | 视频转结构化笔记 | [github.com/zzyong24/NoteClear](https://github.com/zzyong24/NoteClear) |
