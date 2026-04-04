#!/usr/bin/env python3
"""AI 上下文智能更新器 — 每晚自动刷新 ai-context/ 全部内容.

与 AIContextUpdater（纯 IO）不同，本脚本调用 Claude 来**理解**知识库内容，
生成有深度的、反映你真实状态的上下文文件。

流程：
    1. 纯 IO 更新：vault-map（文件统计）、场景路径校验
    2. 采集素材：最近 worklog、反思、事件、文章、产品文档
    3. Claude 分析：基于素材重新生成 profile.md + CONTEXT.md 的关键章节
    4. 写入文件

用法：
    python scripts/refresh_ai_context.py              # 完整更新
    python scripts/refresh_ai_context.py --dry-run     # 只输出不写入
    python scripts/refresh_ai_context.py --io-only     # 只跑纯 IO 更新（不调 Claude）

crontab：
    33 21 * * * cd /path/to/thirdspace && .venv/bin/python scripts/refresh_ai_context.py >> /tmp/refresh_ai_context.log 2>&1
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

# --------------------------------------------------------------------------- #
# Paths
# --------------------------------------------------------------------------- #
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))
sys.path.insert(0, str(PROJECT_ROOT / "skills" / "ai-context" / "scripts"))

from ts.config import load_config  # noqa: E402
from ts.items.manager import ItemManager  # noqa: E402
from ai_context_updater import AIContextUpdater  # noqa: E402

# Import frontmatter audit from audit_vault
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))
from audit_vault import audit_frontmatter, SPACE_DIR as AUDIT_SPACE_DIR  # noqa: E402

CONFIG = load_config(PROJECT_ROOT / "config.yaml")
SPACE_DIR = Path(CONFIG.sync.context_dir)  # vault/space
FLUX_DIR = Path(CONFIG.sync.raw_dir)       # vault/flux
VAULT_DIR = SPACE_DIR.parent               # vault/
AI_CONTEXT_DIR = VAULT_DIR / "ai-context"
CLAUDE_CLI = CONFIG.tools.claude_cli_path


# --------------------------------------------------------------------------- #
# 1. 素材采集（从知识库收集最近内容给 Claude 分析）
# --------------------------------------------------------------------------- #

def collect_recent_materials() -> dict[str, str]:
    """采集最近的知识库内容作为 Claude 分析的素材."""
    materials: dict[str, str] = {}

    # 最近 7 天 worklog
    worklog_dir = SPACE_DIR / "crafted" / "work" / "worklog"
    if worklog_dir.exists():
        recent_logs = sorted(worklog_dir.glob("*.md"), reverse=True)[:7]
        texts = []
        for f in recent_logs:
            content = f.read_text(encoding="utf-8")
            # 只取前 2000 字，避免太长
            texts.append(f"### {f.stem}\n{content[:2000]}")
        if texts:
            materials["recent_worklog"] = "\n\n".join(texts)

    # 最近反思
    reflect_dir = SPACE_DIR / "crafted" / "reflections"
    if reflect_dir.exists():
        recent = sorted(reflect_dir.glob("*.md"), reverse=True)[:3]
        texts = []
        for f in recent:
            content = f.read_text(encoding="utf-8")
            texts.append(f"### {f.stem}\n{content[:2000]}")
        if texts:
            materials["recent_reflections"] = "\n\n".join(texts)

    # 最近人际事件
    events_dir = SPACE_DIR / "crafted" / "lifeos" / "events"
    if events_dir.exists():
        recent = sorted(events_dir.glob("*.md"), reverse=True)[:3]
        texts = []
        for f in recent:
            content = f.read_text(encoding="utf-8")
            texts.append(f"### {f.stem}\n{content[:1500]}")
        if texts:
            materials["recent_events"] = "\n\n".join(texts)

    # 最近文章
    writing_dir = SPACE_DIR / "crafted" / "writing"
    if writing_dir.exists():
        recent = sorted(writing_dir.glob("*.md"), reverse=True)[:3]
        texts = []
        for f in recent:
            content = f.read_text(encoding="utf-8")
            texts.append(f"### {f.stem}\n{content[:1500]}")
        if texts:
            materials["recent_writing"] = "\n\n".join(texts)

    # 产品文档
    product_dir = SPACE_DIR / "crafted" / "product"
    if product_dir.exists():
        for f in sorted(product_dir.glob("*.md"), reverse=True):
            content = f.read_text(encoding="utf-8")
            materials.setdefault("product_docs", "")
            materials["product_docs"] += f"\n### {f.stem}\n{content[:2000]}"

    # 商业构想
    business_dir = SPACE_DIR / "crafted" / "business"
    if business_dir.exists():
        for f in sorted(business_dir.glob("*.md"), reverse=True):
            content = f.read_text(encoding="utf-8")
            materials.setdefault("business_docs", "")
            materials["business_docs"] += f"\n### {f.stem}\n{content[:2000]}"

    # 行动追踪
    actions_dir = SPACE_DIR / "crafted" / "actions"
    if actions_dir.exists():
        recent = sorted(actions_dir.glob("*.md"), reverse=True)[:3]
        texts = []
        for f in recent:
            content = f.read_text(encoding="utf-8")
            texts.append(f"### {f.stem}\n{content[:1000]}")
        if texts:
            materials["recent_actions"] = "\n\n".join(texts)

    # 创作追踪数据
    tracker_dir = SPACE_DIR / "crafted" / "tracker"
    if tracker_dir.exists():
        recent = sorted(tracker_dir.glob("*.md"), reverse=True)[:1]
        for f in recent:
            materials["creation_tracker"] = f.read_text(encoding="utf-8")[:2000]

    # 当前 profile（Claude 需要看到旧版才知道改什么）
    profile_path = AI_CONTEXT_DIR / "profile.md"
    if profile_path.exists():
        materials["current_profile"] = profile_path.read_text(encoding="utf-8")

    # 当前 CONTEXT.md
    context_path = AI_CONTEXT_DIR / "CONTEXT.md"
    if context_path.exists():
        materials["current_context"] = context_path.read_text(encoding="utf-8")

    return materials


# --------------------------------------------------------------------------- #
# 2. Claude 智能更新
# --------------------------------------------------------------------------- #

REFRESH_SYSTEM_PROMPT = """你是 ThirdSpace 知识库的自维护系统。

## 你的任务

基于用户最近的 worklog、反思、事件、文章、产品文档等素材，更新两个核心索引文件。

你必须输出一个 JSON 对象，包含两个 key：

```json
{
  "profile_md": "完整的 profile.md 内容（Markdown 格式）",
  "context_md": "完整的 CONTEXT.md 内容（Markdown 格式）"
}
```

## profile.md 更新规则

profile.md 是给所有 AI 工具读的「我是谁」文件。

更新要点：
1. **身份定位**：从最近的 worklog 和事件中推断当前角色是否有变化（可能不只是工程师了）
2. **核心产品**：从产品文档中提取最新的产品列表和状态，收入数据要准确
3. **写作风格**：保留已有的分析（除非最近文章风格明显变了）
4. **当前阶段**：这是最重要的部分——
   - 最近动态：从 worklog 和事件中提取最近在做什么、发生了什么大事
   - 工作项目：从 worklog 中提取工作相关的项目进展
   - 写作聚焦：从最近文章看在写什么方向
   - 收入：从产品文档或 tracker 中提取最新数字
   - 探索方向：从反思和行动追踪中看到新的探索方向
5. **知识库动态数据**：保留 `### 内容统计` 和 `### 最近关注方向` 结构，数据会由 IO 工具单独更新，你写个占位即可：
   ```
   > 内容统计由 `update_ai_context(section="profile")` 自动生成，此处保留结构。
   ```

## CONTEXT.md 更新规则

CONTEXT.md 是所有 AI 的统一入口——「读完这个文件，你就知道我是谁、我有什么、该怎么帮我」。

更新要点：
1. **我是谁**：与 profile.md 的身份定位保持同步，但更简洁
2. **我有什么产品**：产品表格要准确反映当前状态
3. **价值观**：除非反思中明确提到价值观变化，否则保留
4. **知识库结构**：保留原有结构描述（文件系统不会变）
5. **怎么操作知识库**：保留 MCP 工具表（不变）
6. **场景路由**：保留（不变）
7. **全局约束**：保留（不变）

## 关键原则

- **如实反映**：从素材中看到什么就写什么，不要美化也不要编造
- **保留结构**：两个文件的 Markdown 结构保持不变，只更新内容
- **不丢信息**：如果素材中没有某个信息的更新，保留当前版本的内容
- **方向开放**：不要把用户锁死在某个方向上。如果看到新的探索迹象，写进去
- **数据准确**：收入、产品状态等数据必须有素材支撑，不要猜

## 输出格式

严格输出 JSON，不要有其他文字。两个 value 都是完整的 Markdown 文件内容。
"""


def refresh_with_claude(materials: dict[str, str], dry_run: bool = False) -> dict[str, str]:
    """调用 Claude 基于素材生成更新后的 profile.md 和 CONTEXT.md."""

    # 构建 user message
    parts = [f"以下是我的知识库最近内容，请基于这些素材更新 profile.md 和 CONTEXT.md。\n\n今天日期：{datetime.now().strftime('%Y-%m-%d')}\n"]

    section_names = {
        "current_profile": "当前 profile.md（需要更新的文件）",
        "current_context": "当前 CONTEXT.md（需要更新的文件）",
        "recent_worklog": "最近 7 天工作日志",
        "recent_reflections": "最近反思",
        "recent_events": "最近人际事件",
        "recent_writing": "最近文章",
        "product_docs": "产品文档",
        "business_docs": "商业构想",
        "recent_actions": "最近行动追踪",
        "creation_tracker": "创作数据追踪",
    }

    for key, label in section_names.items():
        if key in materials:
            parts.append(f"## {label}\n\n{materials[key]}")

    user_message = "\n\n---\n\n".join(parts)

    print(f"📊 素材总量：{len(user_message)} 字符")

    try:
        print("🧠 Claude 分析知识库，更新 AI 上下文中...")
        cmd = [
            CLAUDE_CLI,
            "-p",
            "--system-prompt", REFRESH_SYSTEM_PROMPT,
            "--output-format", "text",
            "--dangerously-skip-permissions",
            "--no-session-persistence",
            user_message,
        ]
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=180,
            env={**os.environ, "NO_COLOR": "1"},
        )

        if result.returncode != 0 or not result.stdout.strip():
            error = result.stderr or result.stdout or "无输出"
            print(f"❌ Claude 失败: {error[:300]}", file=sys.stderr)
            return {}

        output = result.stdout.strip()
        print("✅ Claude 分析完成")

        # 解析 JSON 输出
        # Claude 可能在 JSON 前后加了文字，提取 JSON 部分
        json_start = output.find("{")
        json_end = output.rfind("}") + 1
        if json_start == -1 or json_end == 0:
            print("❌ Claude 输出中未找到 JSON", file=sys.stderr)
            # Fallback: 如果不是 JSON，可能是纯文本，尝试分割
            return _parse_non_json_output(output)

        try:
            parsed = json.loads(output[json_start:json_end])
            return parsed
        except json.JSONDecodeError:
            print("❌ JSON 解析失败，尝试 fallback", file=sys.stderr)
            return _parse_non_json_output(output)

    except subprocess.TimeoutExpired:
        print("❌ Claude 超时（180s）", file=sys.stderr)
        return {}
    except Exception as e:
        print(f"❌ 异常: {e}", file=sys.stderr)
        return {}


def _parse_non_json_output(output: str) -> dict[str, str]:
    """当 Claude 没有输出纯 JSON 时的 fallback 解析."""
    result = {}

    # 尝试找 profile.md 和 CONTEXT.md 的内容块
    if "# MoonlitClear — 个人画像" in output:
        start = output.index("# MoonlitClear — 个人画像")
        # 找到 CONTEXT.md 的开始（如果有的话）
        context_marker = "# MoonlitClear — AI 上下文索引"
        if context_marker in output:
            end = output.index(context_marker)
            result["profile_md"] = output[start:end].strip()
            result["context_md"] = output[end:].strip()
        else:
            result["profile_md"] = output[start:].strip()

    return result


# --------------------------------------------------------------------------- #
# 3. 写入文件
# --------------------------------------------------------------------------- #

def write_updates(updates: dict[str, str], dry_run: bool = False) -> None:
    """将更新后的内容写入文件."""

    if "profile_md" in updates and updates["profile_md"].strip():
        profile_path = AI_CONTEXT_DIR / "profile.md"
        content = updates["profile_md"]

        if dry_run:
            print(f"\n{'='*50}")
            print("📄 profile.md 预览（前 1000 字）:")
            print(content[:1000])
            print(f"{'='*50}\n")
        else:
            # 备份
            if profile_path.exists():
                backup = AI_CONTEXT_DIR / "profile.md.bak"
                backup.write_text(profile_path.read_text(encoding="utf-8"), encoding="utf-8")

            profile_path.write_text(content, encoding="utf-8")
            print(f"✅ profile.md 已更新（{len(content)} 字符）")

    if "context_md" in updates and updates["context_md"].strip():
        context_path = AI_CONTEXT_DIR / "CONTEXT.md"
        content = updates["context_md"]

        if dry_run:
            print(f"\n{'='*50}")
            print("📄 CONTEXT.md 预览（前 1000 字）:")
            print(content[:1000])
            print(f"{'='*50}\n")
        else:
            # 备份
            if context_path.exists():
                backup = AI_CONTEXT_DIR / "CONTEXT.md.bak"
                backup.write_text(context_path.read_text(encoding="utf-8"), encoding="utf-8")

            context_path.write_text(content, encoding="utf-8")
            print(f"✅ CONTEXT.md 已更新（{len(content)} 字符）")


# --------------------------------------------------------------------------- #
# Frontmatter 完整性审计（每日守护）
# --------------------------------------------------------------------------- #

AUDIT_CACHE_FILE = AI_CONTEXT_DIR / ".frontmatter-audit-cache.json"


def run_frontmatter_audit(dry_run: bool = False) -> None:
    """在 refresh 末尾运行 frontmatter 完整性检查.

    - 调用 audit_vault.audit_frontmatter 扫描所有 .md 文件
    - 与上次缓存对比，识别新增不完整文件
    - completeness < 100% 时记录 warning
    - 发现新增不完整文件时，推送飞书告警
    """
    issues, total, complete = audit_frontmatter(SPACE_DIR)
    pct = (complete / total * 100) if total > 0 else 0
    incomplete_count = total - complete

    print(f"   总文件: {total}, 完整: {complete} ({pct:.0f}%), 缺字段: {incomplete_count}")

    # 读取上次缓存
    prev_incomplete_files: set[str] = set()
    if AUDIT_CACHE_FILE.exists():
        try:
            cache = json.loads(AUDIT_CACHE_FILE.read_text(encoding="utf-8"))
            prev_incomplete_files = set(cache.get("incomplete_files", []))
        except Exception:
            pass

    # 当前不完整文件集合
    current_incomplete_files = {item["file"] for item in issues}

    # 新增不完整文件 = 当前不完整 - 上次不完整
    new_incomplete = current_incomplete_files - prev_incomplete_files

    if new_incomplete:
        print(f"   ⚠️ 发现 {len(new_incomplete)} 个新增不完整文件:")
        for f in sorted(new_incomplete)[:10]:
            issue = next((i for i in issues if i["file"] == f), None)
            missing_str = ", ".join(issue["missing"]) if issue else "?"
            print(f"      - {f} (缺: {missing_str})")
        if len(new_incomplete) > 10:
            print(f"      ... 还有 {len(new_incomplete) - 10} 个")

    if pct < 100:
        print(f"   ⚠️ Frontmatter 完整度 {pct:.0f}% (目标 100%)")

    # 更新缓存
    if not dry_run:
        AI_CONTEXT_DIR.mkdir(parents=True, exist_ok=True)
        cache_data = {
            "date": datetime.now().strftime("%Y-%m-%d"),
            "total": total,
            "complete": complete,
            "incomplete_files": sorted(current_incomplete_files),
        }
        AUDIT_CACHE_FILE.write_text(
            json.dumps(cache_data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    # 推送飞书告警（仅有新增不完整文件时）
    if new_incomplete and not dry_run:
        _push_frontmatter_alert(new_incomplete, issues, pct)


def _push_frontmatter_alert(
    new_files: set[str],
    issues: list[dict],
    completeness_pct: float,
) -> None:
    """通过飞书推送 frontmatter 告警."""
    try:
        # 尝试调用 lark-cli 推送
        lines = [
            f"🔍 **Frontmatter 完整性告警**",
            f"",
            f"完整度: {completeness_pct:.0f}%",
            f"新增不完整文件: {len(new_files)} 个",
            f"",
        ]
        for f in sorted(new_files)[:5]:
            issue = next((i for i in issues if i["file"] == f), None)
            missing_str = ", ".join(issue["missing"]) if issue else "?"
            lines.append(f"- `{f}` 缺: {missing_str}")
        if len(new_files) > 5:
            lines.append(f"- ... 还有 {len(new_files) - 5} 个")
        lines.append(f"\n运行 `python scripts/audit_vault.py` 查看完整报告")

        msg = "\n".join(lines)

        # 使用 lark-cli 推送（如果可用）
        lark_cli = Path(PROJECT_ROOT / "skills" / "lark-cli" / "lark-cli.mjs")
        if lark_cli.exists():
            subprocess.run(
                ["node", str(lark_cli), "send", "--text", msg],
                capture_output=True,
                timeout=15,
            )
            print("   📤 已推送飞书告警")
        else:
            print("   ℹ️ lark-cli 不可用，跳过飞书推送")
    except Exception as e:
        print(f"   ⚠️ 飞书推送失败: {e}")


# --------------------------------------------------------------------------- #
# 主流程
# --------------------------------------------------------------------------- #

def main():
    parser = argparse.ArgumentParser(description="AI 上下文智能更新器")
    parser.add_argument("--dry-run", action="store_true", help="只输出不写入")
    parser.add_argument("--io-only", action="store_true", help="只跑纯 IO 更新")
    args = parser.parse_args()

    print(f"\n{'='*50}")
    print(f"🔄 AI 上下文刷新 — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"{'='*50}\n")

    # Step 1: 纯 IO 更新（vault-map + 场景校验）
    print("📁 Step 1: 纯 IO 更新...")
    updater = AIContextUpdater(space_dir=SPACE_DIR, flux_dir=FLUX_DIR)
    print(updater.update_vault_map())
    invalid = updater.validate_scenes()
    if invalid:
        print(f"⚠️ 场景文件有 {len(invalid)} 个失效路径")
        for p in invalid:
            print(f"   - {p}")
    else:
        print("✅ 场景路径全部有效")

    # Step 1.5: 重新统计所有 topic 的 content_count
    print("\n📊 Step 1.5: 重新统计 topic 内容数...")
    manager = ItemManager(space_dir=SPACE_DIR, flux_dir=FLUX_DIR)
    recount_result = manager.recount_all()
    print(f"✅ 已重新统计 {len(recount_result)} 个 topic:")
    for key, count in sorted(recount_result.items(), key=lambda x: x[1], reverse=True):
        if count > 0:
            print(f"   - {key}: {count}")

    if args.io_only:
        # IO-only 模式还跑一下纯 IO 的 profile 更新
        print("\n📁 IO-only: 更新 profile 统计数据...")
        print(updater.update_profile_dynamic())
        # 同样跑 frontmatter 审计
        print(f"\n🔍 Frontmatter 完整性审计...")
        run_frontmatter_audit(dry_run=args.dry_run)
        print("\n🔄 IO-only 更新完成！")
        return

    # Step 2: 采集素材
    print("\n📚 Step 2: 采集知识库素材...")
    materials = collect_recent_materials()
    for key, value in materials.items():
        print(f"   - {key}: {len(value)} 字符")

    # Step 3: Claude 智能更新
    print("\n🧠 Step 3: Claude 智能更新...")
    updates = refresh_with_claude(materials, dry_run=args.dry_run)

    if not updates:
        print("⚠️ Claude 未返回更新内容，保留当前文件")
        # Fallback 到纯 IO 更新 profile
        print("📁 Fallback: 纯 IO 更新 profile...")
        print(updater.update_profile_dynamic())
        return

    # Step 4: 写入
    print("\n📝 Step 4: 写入文件...")
    write_updates(updates, dry_run=args.dry_run)

    # Step 5: 最后跑一次 IO 更新，确保统计数据准确
    # （Claude 可能不会精确计算文件数，IO 工具更准）
    if not args.dry_run:
        print("\n📁 Step 5: IO 补充更新（统计数据校准）...")
        # 只更新 vault-map（profile 已经被 Claude 更新了，不覆盖）
        print(updater.update_vault_map())

    print(f"\n🔄 AI 上下文刷新完成！")

    # Step 6: Frontmatter 完整性审计（每日守护）
    print(f"\n🔍 Step 6: Frontmatter 完整性审计...")
    run_frontmatter_audit(dry_run=args.dry_run)


if __name__ == "__main__":
    main()
