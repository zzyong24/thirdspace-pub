#!/bin/bash
# launchd-env.sh — 为 launchd 定时任务动态设置 PATH
#
# launchd 环境没有 shell profile，导致 nvm/homebrew 等用户态工具不在 PATH 中。
# 所有 plist 都通过这个脚本包一层，而不是在 plist 里硬编码 PATH。
#
# 用法（plist ProgramArguments）：
#   /path/to/launchd-env.sh /path/to/.venv/bin/python /path/to/script.py [args...]
#
# 设计原则：
#   - 不硬编码任何路径，全部动态发现
#   - 失败时写 macOS 通知 + 日志标记（不静默吞错）

set -euo pipefail

# ── 动态发现 PATH 组件 ──

# 1. NVM node（找到最新版本）
NVM_DIR="${NVM_DIR:-$HOME/.nvm}"
if [ -d "$NVM_DIR/versions/node" ]; then
    # 取最新的 node 版本目录
    NODE_BIN=$(ls -d "$NVM_DIR/versions/node"/*/bin 2>/dev/null | sort -V | tail -1)
    if [ -n "$NODE_BIN" ]; then
        export PATH="$NODE_BIN:$PATH"
    fi
fi

# 2. Homebrew（Apple Silicon + Intel 双路径）
for brew_prefix in /opt/homebrew /usr/local; do
    if [ -d "$brew_prefix/bin" ]; then
        export PATH="$brew_prefix/bin:$PATH"
    fi
done

# 3. 用户 local bin
for user_bin in "$HOME/.local/bin" "$HOME/bin"; do
    if [ -d "$user_bin" ]; then
        export PATH="$user_bin:$PATH"
    fi
done

# 4. 确保系统基础路径
export PATH="$PATH:/usr/bin:/bin:/usr/sbin:/sbin"

# 5. HOME（launchd 有时不设置）
export HOME="${HOME:-$(eval echo ~$(whoami))}"

# ── 执行目标命令 ──

if [ $# -eq 0 ]; then
    echo "用法: launchd-env.sh <command> [args...]" >&2
    exit 1
fi

# 执行，捕获退出码
"$@"
EXIT_CODE=$?

# ── 失败告警 ──

if [ $EXIT_CODE -ne 0 ]; then
    SCRIPT_NAME=$(basename "${2:-$1}")
    TIMESTAMP=$(date "+%Y-%m-%d %H:%M")

    # macOS 通知（用户能在通知中心看到）
    osascript -e "display notification \"$SCRIPT_NAME 执行失败 (exit $EXIT_CODE)\" with title \"ThirdSpace 定时任务\" subtitle \"$TIMESTAMP\"" 2>/dev/null || true

    # 写入 worklog 告警（如果知识库存在）
    VAULT=""
    for p in "$HOME/workbase/github/moon/vault" "$HOME/ThirdSpace"; do
        if [ -f "$p/ai-context/bootstrap.md" ]; then
            VAULT="$p"
            break
        fi
    done

    if [ -n "$VAULT" ]; then
        DATE_STR=$(date "+%Y-%m-%d")
        YEAR=$(date "+%Y")
        MONTH=$(date "+%m")
        WEEKDAY_NUM=$(date "+%u")
        case "$WEEKDAY_NUM" in
            1) WEEKDAY="周一" ;; 2) WEEKDAY="周二" ;; 3) WEEKDAY="周三" ;;
            4) WEEKDAY="周四" ;; 5) WEEKDAY="周五" ;; 6) WEEKDAY="周六" ;;
            7) WEEKDAY="周日" ;; *) WEEKDAY="周一" ;;
        esac
        WORKLOG="$VAULT/space/crafted/work/worklog/$YEAR/$MONTH/$DATE_STR-$WEEKDAY.md"

        if [ -f "$WORKLOG" ]; then
            echo "" >> "$WORKLOG"
            echo "- **[$TIMESTAMP]** ⚠️ 定时任务失败: \`$SCRIPT_NAME\` (exit $EXIT_CODE)" >> "$WORKLOG"
        fi
    fi
fi

exit $EXIT_CODE
