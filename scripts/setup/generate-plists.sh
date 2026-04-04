#!/bin/bash
# generate-plists.sh — 动态生成所有 launchd plist 文件
#
# 不硬编码任何路径：从当前脚本位置推导工程根，从 .venv 推导 python
# 每次运行自动 unload 旧的 + load 新的
#
# 用法：
#   bash thirdspace/scripts/setup/generate-plists.sh          # 生成 + 加载
#   bash thirdspace/scripts/setup/generate-plists.sh --dry-run  # 只打印不写入

set -euo pipefail

DRY_RUN=false
[ "${1:-}" = "--dry-run" ] && DRY_RUN=true

# ── 路径发现 ──

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
THIRDSPACE_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"  # scripts/setup -> scripts -> thirdspace
VENV_PYTHON="$THIRDSPACE_ROOT/.venv/bin/python"
LAUNCHD_ENV="$THIRDSPACE_ROOT/scripts/launchd-env.sh"
SCRIPTS_DIR="$THIRDSPACE_ROOT/scripts"
LAUNCH_AGENTS_DIR="$HOME/Library/LaunchAgents"

if [ ! -f "$VENV_PYTHON" ]; then
    echo "❌ 未找到 Python venv: $VENV_PYTHON" >&2
    exit 1
fi

if [ ! -f "$LAUNCHD_ENV" ]; then
    echo "❌ 未找到 launchd-env.sh: $LAUNCHD_ENV" >&2
    exit 1
fi

mkdir -p "$LAUNCH_AGENTS_DIR"

# ── 定义所有定时任务 ──

# 格式: label|script_args|hour|minute|log_path
JOBS=(
    "strategic-radar|strategic_radar.py|8|47|/tmp/strategic_radar.log"
    "morning-briefing|daily_push.py morning|9|0|/tmp/thirdspace_push.log"
    "evening-reminder|daily_push.py evening|23|30|/tmp/thirdspace_push.log"
    "refresh-ai-context|refresh_ai_context.py|23|27|/tmp/refresh_ai_context.log"
)

for job in "${JOBS[@]}"; do
    IFS='|' read -r LABEL SCRIPT_ARGS HOUR MINUTE LOG_PATH <<< "$job"

    PLIST_NAME="com.moonlitclear.$LABEL"
    PLIST_PATH="$LAUNCH_AGENTS_DIR/$PLIST_NAME.plist"

    # 把 SCRIPT_ARGS 拆成数组
    read -ra ARGS_ARRAY <<< "$SCRIPT_ARGS"
    SCRIPT_FILE="${ARGS_ARRAY[0]}"
    EXTRA_ARGS=()
    if [ ${#ARGS_ARRAY[@]} -gt 1 ]; then
        EXTRA_ARGS=("${ARGS_ARRAY[@]:1}")
    fi

    # 构建 ProgramArguments XML 片段
    PROGRAM_ARGS="        <string>$LAUNCHD_ENV</string>
        <string>$VENV_PYTHON</string>
        <string>$SCRIPTS_DIR/$SCRIPT_FILE</string>"

    for arg in "${EXTRA_ARGS[@]+"${EXTRA_ARGS[@]}"}"; do
        PROGRAM_ARGS="$PROGRAM_ARGS
        <string>$arg</string>"
    done

    PLIST_CONTENT="<?xml version=\"1.0\" encoding=\"UTF-8\"?>
<!DOCTYPE plist PUBLIC \"-//Apple//DTD PLIST 1.0//EN\" \"http://www.apple.com/DTDs/PropertyList-1.0.dtd\">
<plist version=\"1.0\">
<dict>
    <key>Label</key>
    <string>$PLIST_NAME</string>
    <key>ProgramArguments</key>
    <array>
$PROGRAM_ARGS
    </array>
    <key>WorkingDirectory</key>
    <string>$THIRDSPACE_ROOT</string>
    <key>StartCalendarInterval</key>
    <dict>
        <key>Hour</key>
        <integer>$HOUR</integer>
        <key>Minute</key>
        <integer>$MINUTE</integer>
    </dict>
    <key>StandardOutPath</key>
    <string>$LOG_PATH</string>
    <key>StandardErrorPath</key>
    <string>$LOG_PATH</string>
</dict>
</plist>"

    if $DRY_RUN; then
        echo "=== $PLIST_NAME ==="
        echo "$PLIST_CONTENT"
        echo ""
    else
        # Unload 旧的（忽略错误）
        launchctl unload "$PLIST_PATH" 2>/dev/null || true

        # 写入新的
        echo "$PLIST_CONTENT" > "$PLIST_PATH"

        # Load 新的
        launchctl load "$PLIST_PATH"

        echo "✅ $PLIST_NAME — 已生成并加载"
    fi
done

if ! $DRY_RUN; then
    echo ""
    echo "📋 当前状态："
    launchctl list | grep moonlitclear || echo "（无匹配）"
fi
