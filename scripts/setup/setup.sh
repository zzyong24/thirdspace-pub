#!/bin/bash
# setup.sh — ThirdSpace 一键配置脚本
#
# 在新设备上运行一次，自动完成：
#   1. Python venv 检查
#   2. Git 全局 hooks 配置
#   3. Claude Code MCP 配置
#   4. launchd 定时任务安装
#   5. 本地配置文件引导
#
# 用法：
#   cd /path/to/moon/thirdspace && bash scripts/setup/setup.sh
#
# 不硬编码任何路径，所有路径从当前位置动态推导

set -euo pipefail

# ── 颜色 ──
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
BLUE='\033[0;34m'
NC='\033[0m'

info()  { echo -e "${BLUE}ℹ️  $1${NC}"; }
ok()    { echo -e "${GREEN}✅ $1${NC}"; }
warn()  { echo -e "${YELLOW}⚠️  $1${NC}"; }
fail()  { echo -e "${RED}❌ $1${NC}"; }

# ── 路径发现 ──

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
THIRDSPACE_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"  # setup -> scripts -> thirdspace
MOON_ROOT="$(cd "$THIRDSPACE_ROOT/.." && pwd)"       # thirdspace -> moon
VAULT_DIR="$MOON_ROOT/vault"
VENV_DIR="$THIRDSPACE_ROOT/.venv"

echo ""
echo "╔══════════════════════════════════════════════╗"
echo "║     ThirdSpace — 一键配置                    ║"
echo "╚══════════════════════════════════════════════╝"
echo ""
info "工程根目录: $MOON_ROOT"
info "ThirdSpace: $THIRDSPACE_ROOT"
info "知识库:     $VAULT_DIR"
echo ""

# ── 检查前置条件 ──

if [ ! -f "$VAULT_DIR/ai-context/bootstrap.md" ]; then
    fail "未找到知识库: $VAULT_DIR/ai-context/bootstrap.md"
    exit 1
fi

# ── Step 1: Python venv ──

echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
info "Step 1: 检查 Python 虚拟环境"

if [ -f "$VENV_DIR/bin/python" ]; then
    PYTHON_VERSION=$("$VENV_DIR/bin/python" --version 2>&1)
    ok "venv 已就绪: $PYTHON_VERSION"
else
    warn "venv 不存在，正在创建..."
    python3 -m venv "$VENV_DIR"
    "$VENV_DIR/bin/pip" install -r "$THIRDSPACE_ROOT/requirements.txt" 2>/dev/null || true
    ok "venv 已创建"
fi

# ── Step 2: Git 全局 Hooks ──

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
info "Step 2: 配置 Git 全局 Hooks"

GIT_HOOKS_DIR="$HOME/.config/git/hooks"
mkdir -p "$GIT_HOOKS_DIR"

POST_COMMIT_SRC="$THIRDSPACE_ROOT/scripts/setup/post-commit-worklog"
POST_COMMIT_DST="$GIT_HOOKS_DIR/post-commit"

if [ -f "$POST_COMMIT_SRC" ]; then
    cp "$POST_COMMIT_SRC" "$POST_COMMIT_DST"
    chmod +x "$POST_COMMIT_DST"
    ok "post-commit hook 已安装"
else
    warn "post-commit-worklog 源文件不存在: $POST_COMMIT_SRC"
fi

# 设置全局 hooksPath（幂等）
CURRENT_HOOKS_PATH=$(git config --global core.hooksPath 2>/dev/null || echo "")
if [ "$CURRENT_HOOKS_PATH" = "$GIT_HOOKS_DIR" ]; then
    ok "Git hooksPath 已配置: $GIT_HOOKS_DIR"
else
    git config --global core.hooksPath "$GIT_HOOKS_DIR"
    ok "Git hooksPath 已设置: $GIT_HOOKS_DIR"
fi

# ── Step 3: Claude Code MCP 配置 ──

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
info "Step 3: 配置 Claude Code MCP"

CLAUDE_DIR="$HOME/.claude"
MCP_CONFIG="$CLAUDE_DIR/mcp.json"

mkdir -p "$CLAUDE_DIR"

# 生成 MCP 配置（动态路径）
MCP_CONTENT=$(cat <<EOF
{
  "mcpServers": {
    "thirdspace": {
      "command": "$VENV_DIR/bin/python",
      "args": ["-m", "ts.mcp_server"],
      "cwd": "$THIRDSPACE_ROOT",
      "env": {
        "PYTHONPATH": "$THIRDSPACE_ROOT/src"
      }
    }
  }
}
EOF
)

if [ -f "$MCP_CONFIG" ]; then
    # 检查是否已有 thirdspace 配置
    if grep -q "thirdspace" "$MCP_CONFIG" 2>/dev/null; then
        ok "MCP 配置已存在（跳过）"
    else
        warn "mcp.json 已存在但无 thirdspace 配置，请手动合并:"
        echo "$MCP_CONTENT"
    fi
else
    echo "$MCP_CONTENT" > "$MCP_CONFIG"
    ok "mcp.json 已生成: $MCP_CONFIG"
fi

# ── Step 4: Claude Code Stop Hook ──

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
info "Step 4: 配置 Claude Code Stop Hook"

HOOKS_DIR="$CLAUDE_DIR/hooks"
HOOK_SCRIPT="$HOOKS_DIR/session-stop.sh"
SETTINGS_FILE="$CLAUDE_DIR/settings.json"

mkdir -p "$HOOKS_DIR"

# 复制 hook 脚本（如果全局 hook 不存在）
if [ ! -f "$HOOK_SCRIPT" ]; then
    # 从 bootstrap 里的模板生成（或直接用已有的）
    # 这里假设已有全局 hook，如果没有就创建一个最简版
    cat > "$HOOK_SCRIPT" << 'HOOKEOF'
#!/bin/bash
# 全局 Claude Code Stop Hook — 确保当天 worklog 文件存在

VAULT=""
for p in "./vault" "$HOME/workbase/github/moon/vault" "$HOME/ThirdSpace"; do
    if [ -f "$p/ai-context/bootstrap.md" ]; then
        VAULT="$p"
        break
    fi
done
[ -z "$VAULT" ] && exit 0

DATE_STR=$(date "+%Y-%m-%d")
WEEKDAY_NUM=$(date "+%u")
YEAR=$(date "+%Y")
MONTH=$(date "+%m")

case "$WEEKDAY_NUM" in
    1) WEEKDAY="周一" ;; 2) WEEKDAY="周二" ;; 3) WEEKDAY="周三" ;;
    4) WEEKDAY="周四" ;; 5) WEEKDAY="周五" ;; 6) WEEKDAY="周六" ;;
    7) WEEKDAY="周日" ;; *) WEEKDAY="周一" ;;
esac

MONTH_DIR="$VAULT/space/crafted/work/worklog/$YEAR/$MONTH"
FILEPATH="$MONTH_DIR/$DATE_STR-$WEEKDAY.md"

mkdir -p "$MONTH_DIR"
if [ ! -f "$FILEPATH" ]; then
    cat > "$FILEPATH" << EOF
# $DATE_STR $WEEKDAY

## 今日工作内容

（自动记录）

## 重点记录（可直接粘贴）

-

## 问题 & 解决方案



## 参考 / 链接

-

## 明日计划

EOF
fi

exit 0
HOOKEOF
    chmod +x "$HOOK_SCRIPT"
    ok "session-stop.sh 已创建"
else
    ok "session-stop.sh 已存在（跳过）"
fi

# 确保 settings.json 注册了 hook
if [ -f "$SETTINGS_FILE" ]; then
    if grep -q "session-stop.sh" "$SETTINGS_FILE" 2>/dev/null; then
        ok "settings.json 已注册 Stop hook"
    else
        warn "settings.json 存在但未注册 Stop hook，请手动检查"
    fi
else
    warn "settings.json 不存在，请手动配置"
fi

# ── Step 5: launchd 定时任务 ──

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
info "Step 5: 安装 launchd 定时任务"

GENERATE_PLISTS="$THIRDSPACE_ROOT/scripts/setup/generate-plists.sh"
if [ -f "$GENERATE_PLISTS" ]; then
    bash "$GENERATE_PLISTS"
else
    warn "generate-plists.sh 不存在，跳过定时任务安装"
fi

# ── Step 6: 本地配置检查 ──

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
info "Step 6: 检查本地配置"

LOCAL_CONFIG="$THIRDSPACE_ROOT/config.local.yaml"
if [ -f "$LOCAL_CONFIG" ]; then
    ok "config.local.yaml 已存在"
else
    warn "config.local.yaml 不存在！请创建："
    echo ""
    echo "  cp $THIRDSPACE_ROOT/config.yaml $LOCAL_CONFIG"
    echo ""
    echo "  然后填入以下必填项："
    echo "  - sync.raw_dir / sync.context_dir"
    echo "  - tools.lark_cli_path / lark_user_id"
    echo "  - feishu.app_id / app_secret"
    echo ""
fi

# ── 汇总 ──

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
ok "配置完成！"
echo ""
echo "  验证命令："
echo "    launchctl list | grep moonlitclear   # 定时任务"
echo "    git config --global core.hooksPath   # Git hooks"
echo "    cat ~/.claude/mcp.json               # MCP 配置"
echo ""
echo "  如需重新生成定时任务 plist："
echo "    bash $GENERATE_PLISTS"
echo ""
