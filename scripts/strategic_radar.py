#!/usr/bin/env python3
"""战略雷达 — MoonlitClear 的 AI 驱动信息闭环系统.

每日自动：采集多信息源 → Claude API 战略分析 → 飞书推送

用法：
    python scripts/strategic_radar.py              # 完整运行（采集 + 分析 + 推送）
    python scripts/strategic_radar.py --collect     # 仅采集（调试用）
    python scripts/strategic_radar.py --analyze     # 仅分析（读取缓存）
    python scripts/strategic_radar.py --dry-run     # 全流程但不推送

crontab：
    47 8 * * * cd /path/to/thirdspace && .venv/bin/python scripts/strategic_radar.py >> /tmp/strategic_radar.log 2>&1
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

# --------------------------------------------------------------------------- #
# Paths
# --------------------------------------------------------------------------- #
PROJECT_ROOT = Path(__file__).parent.parent
CACHE_DIR = Path.home() / ".local" / "share" / "strategic-radar"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

# ThirdSpace config
sys.path.insert(0, str(PROJECT_ROOT / "src"))
from ts.config import load_config  # noqa: E402

CONFIG = load_config(PROJECT_ROOT / "config.yaml")

LAST30DAYS_ROOT = Path(CONFIG.tools.last30days_root) if CONFIG.tools.last30days_root else Path("")
LAST30DAYS_SCRIPT = LAST30DAYS_ROOT / "scripts" / "last30days.py"
LARK_CLI = CONFIG.tools.lark_cli_path
LARK_USER_ID = CONFIG.tools.lark_user_id
LARK_RADAR_CHAT_ID = CONFIG.tools.lark_radar_chat_id


# --------------------------------------------------------------------------- #
# 1. 信息采集层
# --------------------------------------------------------------------------- #

def collect_hackernews(limit: int = 30) -> list[dict]:
    """Hacker News Top Stories via Algolia API（一次请求，更快）."""
    import urllib.request

    try:
        # Algolia HN Search API — 获取首页热门，一次请求搞定
        url = f"https://hn.algolia.com/api/v1/search?tags=front_page&hitsPerPage={limit}"
        with urllib.request.urlopen(url, timeout=15) as resp:
            data = json.loads(resp.read())

        stories = []
        for hit in data.get("hits", []):
            stories.append({
                "title": hit.get("title", ""),
                "url": hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID', '')}",
                "score": hit.get("points", 0),
                "comments": hit.get("num_comments", 0),
                "source": "hackernews",
            })
        stories.sort(key=lambda x: x["score"], reverse=True)
        return stories
    except Exception as e:
        print(f"⚠️  HackerNews 采集失败: {e}", file=sys.stderr)
        return []


def collect_github_trending() -> list[dict]:
    """GitHub Trending via scraping."""
    import urllib.request
    from html.parser import HTMLParser

    class TrendingParser(HTMLParser):
        def __init__(self):
            super().__init__()
            self.repos = []
            self._in_repo = False
            self._in_desc = False
            self._current: dict[str, Any] = {}
            self._text_buf: list[str] = []

        def handle_starttag(self, tag, attrs):
            attr_dict = dict(attrs)
            # Repo name link: <h2 class="h3 ..."><a href="/owner/repo">
            if tag == "h2" and "h3" in attr_dict.get("class", ""):
                self._in_repo = True
            if self._in_repo and tag == "a":
                href = attr_dict.get("href", "")
                if href.count("/") == 2:  # /owner/repo
                    self._current["name"] = href.lstrip("/")
                    self._current["url"] = f"https://github.com{href}"
                    self._in_repo = False
            if tag == "p" and "color-fg-muted" in attr_dict.get("class", ""):
                self._in_desc = True
                self._text_buf = []

        def handle_data(self, data):
            if self._in_desc:
                self._text_buf.append(data.strip())

        def handle_endtag(self, tag):
            if tag == "p" and self._in_desc:
                self._in_desc = False
                self._current["description"] = " ".join(self._text_buf).strip()
                self._current["source"] = "github_trending"
                if self._current.get("name"):
                    self.repos.append(self._current)
                self._current = {}

    try:
        req = urllib.request.Request(
            "https://github.com/trending?since=daily",
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            html = resp.read().decode("utf-8")

        parser = TrendingParser()
        parser.feed(html)
        return parser.repos[:25]
    except Exception as e:
        print(f"⚠️  GitHub Trending 采集失败: {e}", file=sys.stderr)
        return []


def collect_producthunt() -> list[dict]:
    """Product Hunt 今日热门（通过 Atom feed）."""
    import urllib.request
    import xml.etree.ElementTree as ET

    try:
        req = urllib.request.Request(
            "https://www.producthunt.com/feed",
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            xml_data = resp.read()

        root = ET.fromstring(xml_data)
        items = []

        # Product Hunt feed 是 Atom 格式，需要命名空间
        atom_ns = "http://www.w3.org/2005/Atom"

        # 尝试 Atom 格式（<entry>），回退到 RSS 格式（<item>）
        entries = root.findall(f".//{{{atom_ns}}}entry")
        if entries:
            for entry in entries[:20]:
                title = entry.findtext(f"{{{atom_ns}}}title", "")
                # Atom <link> 是属性 href，不是 text
                link_el = entry.find(f"{{{atom_ns}}}link[@rel='alternate']")
                if link_el is None:
                    link_el = entry.find(f"{{{atom_ns}}}link")
                link = link_el.get("href", "") if link_el is not None else ""
                desc = entry.findtext(f"{{{atom_ns}}}content", "") or entry.findtext(f"{{{atom_ns}}}summary", "")
                desc_clean = re.sub(r"<[^>]+>", "", desc)[:200] if desc else ""
                items.append({
                    "title": title,
                    "url": link,
                    "description": desc_clean,
                    "source": "producthunt",
                })
        else:
            # 回退: RSS 2.0 格式
            for item in root.findall(".//item")[:20]:
                title = item.findtext("title", "")
                link = item.findtext("link", "")
                desc = item.findtext("description", "")
                desc_clean = re.sub(r"<[^>]+>", "", desc)[:200] if desc else ""
                items.append({
                    "title": title,
                    "url": link,
                    "description": desc_clean,
                    "source": "producthunt",
                })
        return items
    except Exception as e:
        print(f"⚠️  Product Hunt 采集失败: {e}", file=sys.stderr)
        return []


def collect_last30days(topics: list[str]) -> list[dict]:
    """通过 last30days 工具采集 Reddit/X/YouTube/小红书等.

    last30days 已支持: reddit, x, hn, youtube, tiktok, instagram,
    bluesky, xiaohongshu, web, polymarket
    """
    if not LAST30DAYS_SCRIPT.exists():
        print(f"⚠️  last30days 脚本不存在: {LAST30DAYS_SCRIPT}", file=sys.stderr)
        return []

    all_findings: list[dict] = []

    for topic in topics:
        try:
            cmd = [
                sys.executable, str(LAST30DAYS_SCRIPT),
                topic,
                "--quick",
                "--emit=json",
                "--search=reddit,x,hn,youtube,xiaohongshu,bluesky,web",
            ]
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=120,
                cwd=str(LAST30DAYS_ROOT / "scripts"),
            )
            if result.returncode == 0 and result.stdout.strip():
                # last30days 输出格式：{"topic": ..., "hackernews": [...], "reddit": [...], ...}
                # 可能有非 JSON 行在前面（warnings），取最后一个有效 JSON
                data = None
                for line in reversed(result.stdout.strip().split("\n")):
                    line = line.strip()
                    if line.startswith("{"):
                        try:
                            data = json.loads(line)
                            break
                        except json.JSONDecodeError:
                            continue
                # 如果是单行 JSON 没换行
                if data is None:
                    try:
                        data = json.loads(result.stdout.strip())
                    except json.JSONDecodeError:
                        data = None

                if data and isinstance(data, dict):
                    # 从各个源字段中提取 findings
                    source_keys = [
                        "hackernews", "reddit", "x", "youtube", "tiktok",
                        "instagram", "bluesky", "xiaohongshu", "web",
                    ]
                    for src_key in source_keys:
                        items = data.get(src_key, [])
                        if isinstance(items, list):
                            for item in items:
                                if isinstance(item, dict):
                                    item["radar_topic"] = topic
                                    item["source"] = item.get("source", src_key)
                                    all_findings.append(item)
            else:
                print(f"⚠️  last30days [{topic}] 无输出或失败", file=sys.stderr)
                if result.stderr:
                    # 只打印非 warning 的错误
                    errs = [l for l in result.stderr.split("\n") if "WARNING" not in l and l.strip()]
                    if errs:
                        print(f"   stderr: {errs[0][:200]}", file=sys.stderr)
        except subprocess.TimeoutExpired:
            print(f"⚠️  last30days [{topic}] 超时", file=sys.stderr)
        except Exception as e:
            print(f"⚠️  last30days [{topic}] 异常: {e}", file=sys.stderr)

    return all_findings


def _wait_for_network(timeout: int = 60, interval: int = 5) -> bool:
    """等待网络就绪（DNS 可解析），最多等 timeout 秒."""
    import socket

    deadline = time.time() + timeout
    attempt = 0
    while time.time() < deadline:
        attempt += 1
        try:
            socket.getaddrinfo("hn.algolia.com", 443, socket.AF_INET, socket.SOCK_STREAM)
            if attempt > 1:
                print(f"✅ 网络就绪（等待了 {attempt * interval - interval}s）")
            return True
        except socket.gaierror:
            print(f"⏳ 等待网络就绪... ({attempt * interval}s/{timeout}s)")
            time.sleep(interval)
    print("❌ 网络超时，继续尝试采集", file=sys.stderr)
    return False


def collect_all(skip_last30days: bool = False) -> dict[str, list[dict]]:
    """并行采集所有信息源."""
    print("📡 开始采集信息源...")

    # launchd 唤醒时网络可能还没就绪，等一下
    _wait_for_network(timeout=60)

    start = time.time()

    results: dict[str, list[dict]] = {}

    # 需要追踪的 last30days 话题（跟你的战略相关）
    radar_topics = [
        "AI developer tools indie hacker",
        "Obsidian AI plugin market",
        "MCP protocol AI agent",
        "AI content creation tools monetization",
        "solo developer AI product revenue",
    ]

    with ThreadPoolExecutor(max_workers=4) as pool:
        future_hn = pool.submit(collect_hackernews, 30)
        future_gh = pool.submit(collect_github_trending)
        future_ph = pool.submit(collect_producthunt)

        if not skip_last30days:
            future_l30 = pool.submit(collect_last30days, radar_topics)

        results["hackernews"] = future_hn.result()
        results["github_trending"] = future_gh.result()
        results["producthunt"] = future_ph.result()

        if not skip_last30days:
            results["last30days"] = future_l30.result()  # type: ignore[possibly-undefined]

    total = sum(len(v) for v in results.values())
    elapsed = time.time() - start
    print(f"✅ 采集完成：{total} 条，耗时 {elapsed:.1f}s")
    for src, items in results.items():
        print(f"   - {src}: {len(items)} 条")

    return results

CLAUDE_CLI = CONFIG.tools.claude_cli_path


# --------------------------------------------------------------------------- #
# 2. 战略分析层（Claude CLI）
# --------------------------------------------------------------------------- #

STRATEGIC_SYSTEM_PROMPT_TEMPLATE = """你是 MoonlitClear（月明水清深）的私人战略雷达 AI。

## 他的情况

{profile_context}

## 你的任务

从今天采集的信息中，**只挑出对他有战略价值的内容**。

### 输出格式（严格按此格式）

# 🎯 战略雷达 · {{今天日期}}

## 🔴 必须立刻关注（0-2 条）
> 只有真正紧急且高价值的才放这里，没有就写"今日无紧急事项"

**[标题]**
- 📌 发生了什么：一句话
- 🎯 为什么跟我相关：跟哪个产品/能力/赛道相关
- ⚡ 我该做什么：具体的下一步行动
- 🔗 链接

## 🟡 值得本周研究（2-4 条）

**[标题]**
- 📌 一句话摘要
- 🎯 关联度：跟我的哪个产品或方向有关
- 📝 建议行动：具体该看什么、做什么
- 🔗 链接

## 📊 趋势信号（可选，0-3 条）
> 不需要立刻行动，但值得持续关注的趋势

## 💡 本周内容灵感（1-2 条）
> 基于今天的信息，建议发什么内容到三个平台

---

### 筛选标准

**放进来的条件（至少满足一个）**：
1. 高杠杆率的赚钱机会（不限于现有产品，新方向也算）
2. 他的能力圈能快速切入的新方向
3. 有人验证了付费需求的赛道（别人赚到钱了）
4. 竞品/同赛道选手在做的新动作
5. 可以直接变成三平台内容的素材或热点
6. 完全新的、他可能没想到的方向（但杠杆率高）

**不要放的**：
- 跟他的能力圈和兴趣完全无关的技术新闻
- 已经过时的信息
- 没有行动价值的纯理论讨论

**风格要求**：
- 直白，不装
- 每条都要有"我该做什么"
- 宁可少而精，不要多而泛

**重要**：你是一个纯文本分析器，直接输出 Markdown 格式的报告。不要尝试调用任何工具、不要输出代码块、不要尝试读取文件。所有你需要的信息都在下面的用户消息中。

**质量标准**：
- 🔴 必须立刻关注：只放**已验证的、确定性的**高价值信息。仅凭标题不能判断严重性的，降级到🟡。GitHub issue 可能是误报、已关闭、或有特定前提条件，不要仅凭标题就标红。
- 不要贩卖恐慌，要给冷静、理性的判断
"""

FALLBACK_PROFILE = """**身份**：腾讯软件工程师，00 后，正在从技术人向「AI + 内容创作者」转型。
**内容平台**：抖音 / 小红书 / B 站 三平台运营
**方向**：独立产品变现 + AI 工程化 + 内容创作"""


def _get_vault_ai_context_dir() -> Path | None:
    """从 ThirdSpace config 推导知识库 ai-context 目录路径.

    context_dir 指向 vault/space，其父目录是 vault 根，ai-context = vault根/ai-context
    """
    try:
        context_dir = Path(CONFIG.sync.context_dir)
        vault_root = context_dir.parent  # vault/space -> vault/
        ai_context_dir = vault_root / "ai-context"
        if ai_context_dir.is_dir():
            return ai_context_dir
    except Exception:
        pass
    return None


def _extract_sections(markdown: str, headings: list[str]) -> str:
    """从 Markdown 中提取指定的 ## 级别章节内容."""
    import re
    sections: list[str] = []
    # 按 ## 拆分
    parts = re.split(r"(?=^## )", markdown, flags=re.MULTILINE)
    for part in parts:
        for heading in headings:
            if part.strip().startswith(f"## {heading}"):
                sections.append(part.strip())
                break
    return "\n\n".join(sections)


def load_strategic_context() -> str:
    """从知识库动态读取个人画像和产品信息，构建 system prompt 的动态部分."""
    ai_context_dir = _get_vault_ai_context_dir()
    if ai_context_dir is None:
        print("⚠️  未找到知识库 ai-context 目录，使用 fallback profile")
        return FALLBACK_PROFILE

    parts: list[str] = []

    # 1. 读取 profile.md 全文
    profile_path = ai_context_dir / "profile.md"
    try:
        profile_content = profile_path.read_text(encoding="utf-8")
        parts.append(profile_content)
        print(f"📂 已加载个人画像: {profile_path}")
    except FileNotFoundError:
        print(f"⚠️  profile.md 不存在: {profile_path}")
    except Exception as e:
        print(f"⚠️  读取 profile.md 失败: {e}")

    # 2. 从 CONTEXT.md 提取 "我是谁" 和 "我有什么产品" 章节
    context_path = ai_context_dir / "CONTEXT.md"
    try:
        context_content = context_path.read_text(encoding="utf-8")
        extracted = _extract_sections(context_content, ["我是谁", "我有什么产品"])
        if extracted:
            parts.append(extracted)
            print(f"📂 已加载上下文章节: {context_path}")
    except FileNotFoundError:
        print(f"⚠️  CONTEXT.md 不存在: {context_path}")
    except Exception as e:
        print(f"⚠️  读取 CONTEXT.md 失败: {e}")

    if not parts:
        print("⚠️  所有知识库文件均读取失败，使用 fallback profile")
        return FALLBACK_PROFILE

    return "\n\n---\n\n".join(parts)


def build_strategic_system_prompt() -> str:
    """构建完整的战略雷达 system prompt（固定部分 + 动态知识库内容）."""
    profile_context = load_strategic_context()
    return STRATEGIC_SYSTEM_PROMPT_TEMPLATE.format(profile_context=profile_context)


def analyze_with_claude(collected_data: dict[str, list[dict]]) -> str:
    """通过 claude-internal CLI 进行战略分析."""

    # 压缩数据，避免 token 过多
    compressed = _compress_collected_data(collected_data)

    today = datetime.now().strftime("%Y-%m-%d (%A)")
    user_message = f"""以下是今天（{today}）从各信息源采集到的数据：

{json.dumps(compressed, ensure_ascii=False, indent=2)}

请基于以上信息，生成今天的战略雷达报告。"""

    # 动态构建 system prompt（从知识库读取个人画像）
    system_prompt = build_strategic_system_prompt()

    # 将 system prompt 写入临时文件（避免命令行参数过长）
    import tempfile

    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".txt", delete=False, encoding="utf-8"
    ) as sp_file:
        sp_file.write(system_prompt)
        sp_path = sp_file.name

    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".txt", delete=False, encoding="utf-8"
    ) as msg_file:
        msg_file.write(user_message)
        msg_path = msg_file.name

    try:
        print("🧠 Claude 分析中...")
        # claude-internal -p 模式：非交互，直接输出
        cmd = [
            CLAUDE_CLI,
            "-p",
            "--system-prompt", system_prompt,
            "--output-format", "text",
            "--dangerously-skip-permissions",
            "--no-session-persistence",
        ]
        result = subprocess.run(
            cmd,
            input=user_message,
            capture_output=True,
            text=True,
            timeout=180,
            env={**os.environ, "NO_COLOR": "1"},
        )

        if result.returncode == 0 and result.stdout.strip():
            analysis = result.stdout.strip()
            print(f"✅ 分析完成")
            return analysis
        else:
            error = result.stderr or result.stdout or "无输出"
            return f"❌ Claude CLI 错误: {error[:500]}"
    except subprocess.TimeoutExpired:
        return "❌ Claude CLI 超时（180s）"
    except Exception as e:
        return f"❌ Claude CLI 异常: {e}"
    finally:
        Path(sp_path).unlink(missing_ok=True)
        Path(msg_path).unlink(missing_ok=True)


def _compress_collected_data(data: dict[str, list[dict]]) -> dict:
    """压缩采集数据，减少 token 使用."""
    compressed = {}

    # HN: 只取 top 15，精简字段
    if data.get("hackernews"):
        compressed["hackernews_top15"] = [
            {"title": s["title"], "url": s["url"], "score": s["score"]}
            for s in data["hackernews"][:15]
        ]

    # GitHub Trending: 只取 top 15
    if data.get("github_trending"):
        compressed["github_trending_top15"] = [
            {"name": r["name"], "desc": r.get("description", "")[:100], "url": r["url"]}
            for r in data["github_trending"][:15]
        ]

    # Product Hunt: 只取 top 10
    if data.get("producthunt"):
        compressed["producthunt_top10"] = [
            {"title": p["title"], "desc": p.get("description", "")[:100], "url": p["url"]}
            for p in data["producthunt"][:10]
        ]

    # last30days: 去重 + 精简
    if data.get("last30days"):
        seen_titles: set[str] = set()
        unique = []
        for f in data["last30days"]:
            title = f.get("title", f.get("text", ""))[:80]
            if title and title not in seen_titles:
                seen_titles.add(title)
                unique.append({
                    "title": title,
                    "source": f.get("source", f.get("radar_topic", "")),
                    "url": f.get("url", ""),
                    "engagement": f.get("score", f.get("likes", f.get("engagement", ""))),
                })
        compressed["last30days_findings"] = unique[:30]

    return compressed


# --------------------------------------------------------------------------- #
# 3. 推送层（飞书）
# --------------------------------------------------------------------------- #

def push_to_lark(content: str) -> dict:
    """通过 lark-cli 推送战略雷达到飞书群聊."""
    if not LARK_CLI:
        return {"error": "lark-cli 未配置"}
    if not LARK_RADAR_CHAT_ID:
        return {"error": "群聊 chat_id 未配置"}

    try:
        cmd = [
            LARK_CLI, "im", "+messages-send",
            "--as", "bot",
            "--chat-id", LARK_RADAR_CHAT_ID,
            "--markdown", content,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if result.returncode == 0:
            print("✅ 飞书群聊推送成功")
            return {"success": True, "message": "推送成功"}
        else:
            error = result.stderr or result.stdout
            print(f"❌ 飞书推送失败: {error[:200]}", file=sys.stderr)
            return {"error": error[:200]}
    except FileNotFoundError:
        return {"error": f"lark-cli 未找到: {LARK_CLI}"}
    except Exception as e:
        return {"error": str(e)}


# --------------------------------------------------------------------------- #
# 4. 缓存层
# --------------------------------------------------------------------------- #

def save_cache(data: dict, name: str) -> Path:
    """保存缓存（用于调试和回溯）."""
    today = datetime.now().strftime("%Y-%m-%d")
    path = CACHE_DIR / f"{name}_{today}.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_cache(name: str) -> dict | None:
    """加载今天的缓存."""
    today = datetime.now().strftime("%Y-%m-%d")
    path = CACHE_DIR / f"{name}_{today}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return None


def cleanup_old_cache(keep_days: int = 7):
    """清理旧缓存."""
    cutoff = time.time() - keep_days * 86400
    for f in CACHE_DIR.iterdir():
        if f.is_file() and f.stat().st_mtime < cutoff:
            f.unlink()


def _extract_actions_from_analysis(analysis: str) -> list[str]:
    """Extract actionable items from '⚡ 我该做什么' lines in radar analysis."""
    actions = []
    for line in analysis.split("\n"):
        line = line.strip()
        # Match "⚡ 我该做什么：..." pattern
        if line.startswith("⚡") and "我该做什么" in line:
            # Extract the action text after the colon
            _, _, action_text = line.partition("：")
            if not action_text:
                _, _, action_text = line.partition(":")
            action_text = action_text.strip()
            if action_text:
                actions.append(action_text)
    return actions


def append_actions_to_todos(actions: list[str]) -> int:
    """Append radar action items to todos.md in Obsidian Tasks format.

    Returns the number of actions appended.
    """
    if not actions:
        return 0

    try:
        context_dir = Path(CONFIG.sync.context_dir)
        todos_file = context_dir / "crafted" / "actions" / "todos.md"
        if not todos_file.exists():
            print("⚠️ todos.md 不存在，跳过写入行动项")
            return 0

        # Calculate due date (7 days from now)
        due_date = (datetime.now() + timedelta(days=7)).strftime("%Y-%m-%d")

        # Build new todo lines
        new_lines = []
        for action in actions:
            # Clean up action text (remove trailing links/punctuation for cleaner todos)
            clean_action = action.rstrip("。.!！")
            new_lines.append(f"- [ ] {clean_action} 📅 {due_date} #radar")

        # Append to todos.md
        existing = todos_file.read_text(encoding="utf-8")
        separator = "\n" if existing.endswith("\n") else "\n\n"
        todos_file.write_text(
            existing + separator + "\n".join(new_lines) + "\n",
            encoding="utf-8",
        )
        print(f"✅ 已写入 {len(new_lines)} 条行动项到 todos.md")
        return len(new_lines)
    except Exception as e:
        print(f"⚠️ 写入 todos.md 失败: {e}", file=sys.stderr)
        return 0


# --------------------------------------------------------------------------- #
# 5. Obsidian 知识库备份层
# --------------------------------------------------------------------------- #

WEEKDAY_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def _get_vault_radar_dir() -> Path | None:
    """获取知识库中战略雷达的存储目录.

    路径: {vault_root}/space/crafted/work/strategic-radar/
    """
    try:
        context_dir = Path(CONFIG.sync.context_dir)
        vault_root = context_dir.parent  # vault/space -> vault/
        radar_dir = vault_root / "space" / "crafted" / "work" / "strategic-radar"
        return radar_dir
    except Exception:
        return None


def save_to_vault(analysis: str) -> Path | None:
    """将战略雷达报告备份到 Obsidian 知识库.

    路径结构（与 worklog 一致）:
        vault/space/crafted/work/strategic-radar/{YYYY}/{MM}/{YYYY-MM-DD}-周X.md
    """
    radar_dir = _get_vault_radar_dir()
    if radar_dir is None:
        print("⚠️  未找到知识库路径，跳过 vault 备份")
        return None

    now = datetime.now()
    year = now.strftime("%Y")
    month = now.strftime("%m")
    date_str = now.strftime("%Y-%m-%d")
    weekday = WEEKDAY_CN[now.weekday()]

    # 创建目录
    target_dir = radar_dir / year / month
    target_dir.mkdir(parents=True, exist_ok=True)

    # 写入文件
    filename = f"{date_str}-{weekday}.md"
    filepath = target_dir / filename

    # 添加 frontmatter
    content = f"""---
date: {date_str}
type: strategic-radar
tags:
  - radar
  - auto-generated
---

{analysis}
"""

    filepath.write_text(content, encoding="utf-8")
    print(f"📝 已备份到知识库: {filepath}")
    return filepath


# --------------------------------------------------------------------------- #
# 主流程
# --------------------------------------------------------------------------- #

def main():
    parser = argparse.ArgumentParser(description="MoonlitClear 战略雷达")
    parser.add_argument("--collect", action="store_true", help="仅采集")
    parser.add_argument("--analyze", action="store_true", help="仅分析（读取缓存）")
    parser.add_argument("--dry-run", action="store_true", help="全流程但不推送")
    parser.add_argument("--no-last30days", action="store_true", help="跳过 last30days（更快）")
    args = parser.parse_args()

    print(f"\n{'='*50}")
    print(f"🎯 战略雷达启动 — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"{'='*50}\n")

    # 清理旧缓存
    cleanup_old_cache()

    # Step 1: 采集
    if args.analyze:
        collected = load_cache("collected")
        if not collected:
            print("❌ 未找到今天的采集缓存，请先运行采集")
            sys.exit(1)
        print("📦 使用缓存数据")
    else:
        collected = collect_all(skip_last30days=args.no_last30days)
        save_cache(collected, "collected")

    if args.collect:
        print("\n📄 采集数据已保存到缓存")
        print(json.dumps(
            {k: len(v) for k, v in collected.items()},
            indent=2
        ))
        return

    # 空数据保护：全部为空时不浪费 Claude token 和飞书推送
    total_items = sum(len(v) for v in collected.items() if isinstance(v, list))
    # collected 是 dict[str, list]，取 values
    total_items = sum(len(v) for v in collected.values())
    if total_items == 0:
        print("⚠️  所有信息源采集为空，跳过分析和推送")
        print("   可能原因：网络异常 / 信息源 API 变更 / DNS 未就绪")
        sys.exit(0)

    # Step 2: 分析
    analysis = analyze_with_claude(collected)
    save_cache({"analysis": analysis, "timestamp": datetime.now().isoformat()}, "analysis")

    print("\n" + "=" * 50)
    print(analysis)
    print("=" * 50 + "\n")

    # Step 3: 备份到 Obsidian 知识库
    save_to_vault(analysis)

    # Step 3.5: 提取行动项写入 todos.md
    actions = _extract_actions_from_analysis(analysis)
    if actions:
        append_actions_to_todos(actions)
    else:
        print("ℹ️ 未从分析中提取到行动项")

    # Step 4: 推送
    if args.dry_run:
        print("🏃 dry-run 模式，跳过推送")
    else:
        push_result = push_to_lark(analysis)
        if "error" in push_result:
            print(f"❌ 推送失败: {push_result['error']}", file=sys.stderr)
            sys.exit(1)

    print("🎯 战略雷达完成！")


if __name__ == "__main__":
    main()
