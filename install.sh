#!/usr/bin/env bash
# =============================================================================
#  ThirdSpace × NoteClear 一键安装脚本
#  支持 macOS / Linux
#
#  用法：
#    bash install.sh                      # 交互模式（推荐）
#    bash install.sh --vault ~/my-vault   # 指定 Vault 路径，跳过交互
#    bash install.sh --skip-noteclear     # 跳过 NoteClear 安装
# =============================================================================
set -Eeuo pipefail

# ── 颜色 & 打印 ───────────────────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
BLUE='\033[0;34m'; CYAN='\033[0;36m'; BOLD='\033[1m'; NC='\033[0m'

info()    { echo -e "${GREEN}[✓]${NC} $*"; }
warn()    { echo -e "${YELLOW}[!]${NC} $*"; }
err()     { echo -e "${RED}[✗]${NC} $*" >&2; }
step()    { echo -e "\n${BOLD}${BLUE}▶ $*${NC}"; }
success() { echo -e "${GREEN}${BOLD}$*${NC}"; }

# ── 根目录（脚本所在位置） ────────────────────────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# ── 参数解析 ──────────────────────────────────────────────────────────────────
VAULT_PATH=""
SKIP_NOTECLEAR=false
NOTECLEAR_DIR=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --vault)       VAULT_PATH="$2"; shift 2 ;;
    --noteclear)   NOTECLEAR_DIR="$2"; shift 2 ;;
    --skip-noteclear) SKIP_NOTECLEAR=true; shift ;;
    *) shift ;;
  esac
done

# ── 欢迎界面 ──────────────────────────────────────────────────────────────────
echo ""
echo -e "${BOLD}${CYAN}╔══════════════════════════════════════════════╗${NC}"
echo -e "${BOLD}${CYAN}║   ThirdSpace × NoteClear  一键安装           ║${NC}"
echo -e "${BOLD}${CYAN}║   知识输入 · AI 协作 · Obsidian 输出         ║${NC}"
echo -e "${BOLD}${CYAN}╚══════════════════════════════════════════════╝${NC}"
echo ""

# ── 工具检测 ──────────────────────────────────────────────────────────────────
step "检查系统依赖"

require_cmd() {
  if ! command -v "$1" >/dev/null 2>&1; then
    err "缺少 $1，请先安装后重试。$2"
    exit 1
  fi
  info "$1 已就绪"
}

# Python（3.10+）
PYTHON_CMD=""
for py in python3.13 python3.12 python3.11 python3.10 python3 python; do
  if command -v "$py" >/dev/null 2>&1; then
    ver=$("$py" -c "import sys; print(sys.version_info[:2])" 2>/dev/null || echo "(0, 0)")
    major=$(echo "$ver" | tr -d '(),' | awk '{print $1}')
    minor=$(echo "$ver" | tr -d '(),' | awk '{print $2}')
    if [[ "${major:-0}" -ge 3 && "${minor:-0}" -ge 10 ]]; then
      PYTHON_CMD="$py"
      break
    fi
  fi
done

if [[ -z "$PYTHON_CMD" ]]; then
  err "需要 Python 3.10 或以上版本。"
  if [[ "$(uname -s)" == "Darwin" ]]; then
    echo "  macOS 安装方式：brew install python@3.12"
  else
    echo "  Linux 安装方式：sudo apt install python3.12 python3.12-venv"
  fi
  exit 1
fi
info "Python: $($PYTHON_CMD --version)"

# git
require_cmd git "请安装 Git：https://git-scm.com"

# Node（NoteClear 前端需要）
NODE_OK=false
if command -v node >/dev/null 2>&1; then
  node_major=$(node -e "process.stdout.write(process.versions.node.split('.')[0])")
  if [[ "$node_major" -ge 20 ]]; then
    NODE_OK=true
    info "Node.js: $(node -v)"
  else
    warn "Node.js 版本过低（$(node -v)），需要 >= 20.x"
    warn "NoteClear 安装将被跳过，可后续手动安装"
    SKIP_NOTECLEAR=true
  fi
else
  warn "未检测到 Node.js，NoteClear 安装将被跳过"
  warn "如需 NoteClear，请安装 Node 20+：https://nodejs.org"
  SKIP_NOTECLEAR=true
fi

# ── 交互确认 ──────────────────────────────────────────────────────────────────
echo ""
echo -e "${BOLD}即将安装：${NC}"
echo "  📦 ThirdSpace MCP Server（88 个 AI 工具）"
if [[ "$SKIP_NOTECLEAR" == "false" ]]; then
  echo "  🎥 NoteClear（视频/音频 → 结构化笔记）"
fi
echo ""

# Vault 路径确认
if [[ -z "$VAULT_PATH" ]]; then
  read -r -p "$(echo -e "${BOLD}Vault 存放路径${NC}（默认 ~/thirdspace-vault）: ")" input_vault
  VAULT_PATH="${input_vault:-$HOME/thirdspace-vault}"
fi
VAULT_PATH="${VAULT_PATH/#\~/$HOME}"   # 展开 ~
info "Vault 路径: $VAULT_PATH"

# NoteClear 目录确认
if [[ "$SKIP_NOTECLEAR" == "false" && -z "$NOTECLEAR_DIR" ]]; then
  default_nc="$(dirname "$SCRIPT_DIR")/NoteClear"
  if [[ -d "$default_nc" ]]; then
    read -r -p "$(echo -e "${BOLD}NoteClear 目录${NC}（检测到 $default_nc，回车确认）: ")" input_nc
    NOTECLEAR_DIR="${input_nc:-$default_nc}"
  else
    read -r -p "$(echo -e "${BOLD}NoteClear 目录${NC}（留空跳过）: ")" input_nc
    NOTECLEAR_DIR="${input_nc:-}"
  fi
fi
[[ -z "$NOTECLEAR_DIR" ]] && SKIP_NOTECLEAR=true

echo ""
read -r -p "确认开始安装？[Y/n] " confirm
case "${confirm:-Y}" in
  n|N) echo "已取消。"; exit 0 ;;
esac

# ── Step 1：ThirdSpace Python 环境 ────────────────────────────────────────────
step "安装 ThirdSpace Python 依赖"

VENV_DIR="$SCRIPT_DIR/.venv"
if [[ ! -d "$VENV_DIR" ]]; then
  info "创建虚拟环境 .venv"
  "$PYTHON_CMD" -m venv "$VENV_DIR"
else
  info "复用已有虚拟环境 .venv"
fi

# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"
VENV_PYTHON="$VENV_DIR/bin/python"

"$VENV_PYTHON" -m pip install --upgrade pip setuptools wheel -q
info "安装 thirdspace 核心依赖..."
"$VENV_PYTHON" -m pip install -e "$SCRIPT_DIR" -q
info "安装 pymupdf（PDF 支持）..."
"$VENV_PYTHON" -m pip install pymupdf -q
info "ThirdSpace 依赖安装完成"

# ── Step 2：初始化 Vault ──────────────────────────────────────────────────────
step "初始化 Vault 目录结构"

if [[ -f "$VAULT_PATH/flux/topics.json" ]]; then
  warn "Vault 已存在（$VAULT_PATH），跳过初始化"
else
  "$VENV_PYTHON" "$SCRIPT_DIR/scripts/init_vault.py" "$VAULT_PATH"
  info "Vault 初始化完成: $VAULT_PATH"
fi

# ── Step 3：生成 config.yaml ──────────────────────────────────────────────────
step "生成 ThirdSpace 配置文件"

CONFIG_FILE="$SCRIPT_DIR/config.yaml"
if [[ ! -f "$CONFIG_FILE" ]]; then
  cp "$SCRIPT_DIR/config.example.yaml" "$CONFIG_FILE"
  # 写入 vault 路径
  "$VENV_PYTHON" - <<PY
import re, pathlib
cfg = pathlib.Path("$CONFIG_FILE")
text = cfg.read_text()
text = re.sub(r'raw_dir:.*',     'raw_dir: "$VAULT_PATH/flux"',   text)
text = re.sub(r'context_dir:.*', 'context_dir: "$VAULT_PATH/space"', text)
cfg.write_text(text)
PY
  info "config.yaml 已生成（Vault 路径已写入）"
else
  warn "config.yaml 已存在，跳过（如需重置请删除后重运行）"
fi

# ── Step 4：NoteClear ─────────────────────────────────────────────────────────
NOTECLEAR_URL=""

if [[ "$SKIP_NOTECLEAR" == "false" ]]; then
  step "部署 NoteClear"

  NOTECLEAR_DIR="${NOTECLEAR_DIR/#\~/$HOME}"

  if [[ ! -d "$NOTECLEAR_DIR" ]]; then
    err "NoteClear 目录不存在: $NOTECLEAR_DIR"
    warn "跳过 NoteClear，可后续手动安装后配置 config.yaml 中的 noteclear_url"
    SKIP_NOTECLEAR=true
  else
    cd "$NOTECLEAR_DIR"

    # 部署（幂等，已部署过会快速跳过）
    if [[ ! -d ".venv" ]] || [[ ! -d "frontend/dist" ]]; then
      info "首次部署 NoteClear，这需要几分钟..."
      bash "$NOTECLEAR_DIR/deploy一键部署.sh"
    else
      info "NoteClear 已部署，跳过重新构建"
    fi

    NOTECLEAR_URL="http://localhost:8000"
    info "NoteClear 部署完成，服务地址: $NOTECLEAR_URL"
    cd "$SCRIPT_DIR"

    # 写入 config.yaml
    "$VENV_PYTHON" - <<PY
import re, pathlib
cfg = pathlib.Path("$CONFIG_FILE")
text = cfg.read_text()
text = re.sub(r'noteclear_url:.*', 'noteclear_url: "http://localhost:8000"', text)
cfg.write_text(text)
PY
    info "已将 noteclear_url 写入 config.yaml"
  fi
fi

# ── Step 5：生成 MCP 配置片段 ─────────────────────────────────────────────────
step "生成 MCP Server 配置"

MCP_SNIPPET_FILE="$SCRIPT_DIR/mcp-config.json"
cat > "$MCP_SNIPPET_FILE" << EOF
{
  "mcpServers": {
    "thirdspace": {
      "command": "${VENV_DIR}/bin/python",
      "args": ["-m", "ts.mcp_server"],
      "cwd": "${SCRIPT_DIR}",
      "env": {
        "PYTHONPATH": "${SCRIPT_DIR}/src"
      }
    }
  }
}
EOF
info "MCP 配置已保存到: $MCP_SNIPPET_FILE"

# ── Step 6：复制 AI Rules ─────────────────────────────────────────────────────
step "安装 AI 协作规则"

RULES_SRC="$SCRIPT_DIR/docs/rules"
RULES_DST="$SCRIPT_DIR/.codebuddy/rules"

if [[ -d "$RULES_SRC" ]]; then
  mkdir -p "$RULES_DST"
  for f in "$RULES_SRC"/*.md; do
    [[ -f "$f" ]] || continue
    base="$(basename "${f%.md}.mdc")"
    dst="$RULES_DST/$base"
    if [[ ! -f "$dst" ]]; then
      { echo "---"; echo "alwaysApply: true"; echo "---"; echo ""; cat "$f"; } > "$dst"
      info "规则已安装: $base"
    else
      info "规则已存在，跳过: $base"
    fi
  done
else
  warn "未找到 docs/rules 目录，跳过规则安装"
fi

# ── 完成：打印使用说明 ────────────────────────────────────────────────────────
echo ""
echo -e "${GREEN}${BOLD}╔══════════════════════════════════════════════╗${NC}"
echo -e "${GREEN}${BOLD}║              ✅ 安装完成！                   ║${NC}"
echo -e "${GREEN}${BOLD}╚══════════════════════════════════════════════╝${NC}"
echo ""
echo -e "${BOLD}📁 Vault 路径：${NC}$VAULT_PATH"
echo -e "${BOLD}⚙️  配置文件：${NC} $CONFIG_FILE"
echo -e "${BOLD}🤖 MCP 配置：${NC} $MCP_SNIPPET_FILE"
echo ""

echo -e "${BOLD}━━━ 下一步：配置你的 IDE ━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo ""
echo -e "1. 打开 ${BOLD}CodeBuddy / Claude Code${NC} 的 MCP 配置"
echo "   - CodeBuddy：IDE 设置 → MCP Servers → 粘贴以下内容"
echo "   - Claude Code：~/.claude/claude_desktop_config.json"
echo ""
echo -e "2. 粘贴以下 MCP 配置（或直接引用 ${CYAN}$MCP_SNIPPET_FILE${NC}）："
echo ""
cat "$MCP_SNIPPET_FILE"
echo ""

if [[ "$SKIP_NOTECLEAR" == "false" ]]; then
  echo -e "${BOLD}━━━ 启动 NoteClear 服务 ━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
  echo ""
  echo "  每次使用视频转录功能前，先启动 NoteClear："
  echo ""
  echo -e "  ${CYAN}cd $NOTECLEAR_DIR && bash 一键启动.sh${NC}"
  echo ""
  echo "  浏览器访问：http://localhost:8000  可在界面中填写 LLM API Key"
  echo ""
fi

echo -e "${BOLD}━━━ 使用示例 ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo ""
echo "  在 IDE 对话框中直接说："
echo "  「收集 https://... 这篇文章」"
echo "  「记录一下今天关于 xxx 的想法」"
echo "  「对最近知识卡片做一次反思」"
echo ""
echo -e "${BOLD}━━━ 完整文档 ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo ""
echo "  https://github.com/zzyong24/thirdspace-pub"
echo ""
