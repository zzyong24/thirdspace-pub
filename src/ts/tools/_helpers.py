"""Shared helpers used across tool modules."""

from __future__ import annotations

import re
import sys
from pathlib import Path

# ── Skills path setup ────────────────────────────────────────
SKILLS_BASE = Path(__file__).parent.parent.parent.parent / "skills"
SKILL_DIR = SKILLS_BASE / "ship-learn-next" / "scripts"
MVP_SKILL_DIR = SKILLS_BASE / "mvp-project" / "scripts"
WORKLOG_SKILL_DIR = SKILLS_BASE / "worklog" / "scripts"
REFLECT_SKILL_DIR = SKILLS_BASE / "reflect" / "scripts"
LIFEOS_SKILL_DIR = SKILLS_BASE / "lifeos" / "scripts"
REVIEW_SKILL_DIR = SKILLS_BASE / "review" / "scripts"
ARTICLE_SKILL_DIR = SKILLS_BASE / "article" / "scripts"
CREATION_SKILL_DIR = SKILLS_BASE / "creation-tracking" / "scripts"
VIDEO_SKILL_DIR = SKILLS_BASE / "video-analyzer" / "scripts"
ACTIONS_SKILL_DIR = SKILLS_BASE / "actions" / "scripts"
FEISHU_SKILL_DIR = SKILLS_BASE / "feishu" / "scripts"
AI_CONTEXT_SKILL_DIR = SKILLS_BASE / "ai-context" / "scripts"
MADOPIC_SKILL_DIR = SKILLS_BASE / "mkd2pic" / "scripts"
ROLES_SKILL_DIR = SKILLS_BASE / "roles" / "scripts"
AUTOPILOT_SKILL_DIR = SKILLS_BASE / "autopilot" / "scripts"

for _skill_dir in (
    SKILL_DIR, MVP_SKILL_DIR, WORKLOG_SKILL_DIR, REFLECT_SKILL_DIR,
    LIFEOS_SKILL_DIR, REVIEW_SKILL_DIR, ARTICLE_SKILL_DIR, CREATION_SKILL_DIR,
    VIDEO_SKILL_DIR, ACTIONS_SKILL_DIR, FEISHU_SKILL_DIR, AI_CONTEXT_SKILL_DIR,
    MADOPIC_SKILL_DIR, ROLES_SKILL_DIR, AUTOPILOT_SKILL_DIR,
):
    if str(_skill_dir) not in sys.path:
        sys.path.insert(0, str(_skill_dir))


def _safe_filename(title: str, max_len: int = 40) -> str:
    import re
    return re.sub(r'[^\w\u4e00-\u9fff-]', '_', title).strip('_')[:max_len]


def _build_intake_frontmatter(
    title: str,
    url: str,
    site_type: str,
    topic: str,
    created: str | None = None,
    **extra: str,
) -> str:
    """构建 flux/intake/ 原文文件的 YAML frontmatter."""
    from datetime import datetime as _dt

    created = created or _dt.now().strftime("%Y-%m-%d %H:%M:%S")
    # 转义 title 中的双引号
    safe_title = title.replace('"', '\\"')
    lines = [
        "---",
        f'title: "{safe_title}"',
        f"url: {url}",
        f"site_type: {site_type}",
        f"topic: {topic}",
        "status: raw",
        f"created: {created}",
    ]
    for k, v in extra.items():
        if v:
            lines.append(f"{k}: {v}")
    lines.append("---")
    return "\n".join(lines)


def _update_intake_status(raw_dir: "Path", raw_filename: str, new_status: str = "processed") -> bool:
    """更新 flux/intake/ 原文文件的 frontmatter status 字段.

    Returns True if updated successfully, False otherwise.
    """
    filepath = raw_dir / "intake" / raw_filename
    if not filepath.exists():
        return False
    try:
        text = filepath.read_text(encoding="utf-8")
        if not text.startswith("---"):
            # 旧格式文件没有 frontmatter，跳过
            return False
        # 替换 status 字段
        import re
        new_text = re.sub(
            r"^status:\s*\S+",
            f"status: {new_status}",
            text,
            count=1,
            flags=re.MULTILINE,
        )
        if new_text != text:
            filepath.write_text(new_text, encoding="utf-8")
            return True
        return False
    except Exception:
        return False


def _get_knowledge_card_guidance(variables: dict[str, str]) -> str:
    """获取知识卡片生成指引（优先从文件加载，fallback 到内联）."""
    try:
        from ts.prompts import load_prompt
        return load_prompt("knowledge-card", skill="knowledge", variables=variables)
    except (FileNotFoundError, ImportError):
        return f"""⚡ 请先使用 read_file 读取完整原文，精读后再生成知识卡片并调用 save_knowledge_card 保存。

### 知识卡片生成指引

你的任务是把内容转化为一份**知识卡片**，目标是：用户凭这张卡片能回忆起核心内容，并能引发进一步思考。

### 输出结构

1. **摘要**：一句话概括文章核心主题和关键结论
2. **关键要点**：根据内容深度灵活调整数量
3. **深度思考问题**：严格 3 个
   - **连接层**：这个知识和你的哪个经历/行为对应？
   - **挑战层**：哪个部分你不同意或做不到？为什么？
   - **行动层**：如果只拿走一个改变，你选哪个？
4. **标签**：覆盖核心主题和概念

### 元数据（调用 save_knowledge_card 时传入）
- title: {variables.get('title', '')}
- topic: {variables.get('topic', '')}
- site_type: {variables.get('site_type', '')}
- url: {variables.get('url', '')}
- raw_filepath: {variables.get('raw_filepath', '')}
"""


def _get_study_doc_guidance(variables: dict[str, str]) -> str:
    """获取学习文档生成指引（优先从文件加载，fallback 到内联）."""
    try:
        from ts.prompts import load_prompt
        return load_prompt("study-doc", skill="knowledge", variables=variables)
    except (FileNotFoundError, ImportError):
        return f"""⚡ 请先使用 read_file 读取完整原文，精读后再生成学习文档并调用 save_study_doc 保存。

### 学习文档生成指引

你的任务是把高密度内容转化为一份**完整的学习文档**。

### 元数据（调用 save_study_doc 时传入）
- title: {variables.get('title', '')}
- topic: {variables.get('topic', '')}
- url: {variables.get('url', '')}
- raw_filepath: {variables.get('raw_filepath', '')}
"""


async def _fetch_html_with_playwright(url: str, timeout: int = 60000, wait_after: int = 5000) -> str:
    """使用 Playwright 抓取动态网页."""
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, channel="chrome")
        try:
            page = await browser.new_page()
            await page.goto(url, wait_until="domcontentloaded", timeout=timeout)
            await page.wait_for_timeout(wait_after)
            try:
                await page.wait_for_selector(
                    "article, .article-content, #js_content, .content, main",
                    timeout=10000,
                )
            except Exception:
                pass
            return await page.content()
        finally:
            await browser.close()


# ── Feishu engine (singleton) ────────────────────────────────
_feishu_engine = None


def _get_feishu_engine():
    """获取飞书引擎实例（懒加载）."""
    global _feishu_engine
    if _feishu_engine is not None:
        return _feishu_engine
    try:
        from feishu_engine import FeishuEngine
    except ImportError:
        import importlib.util
        path = FEISHU_SKILL_DIR / "feishu_engine.py"
        if not path.exists():
            return None
        spec = importlib.util.spec_from_file_location("feishu_engine", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        FeishuEngine = module.FeishuEngine

    # Need to import get_config at call time to avoid circular
    from ts.tools._lazy import get_config_func
    config = get_config_func()()
    if not config.feishu.enabled:
        return None

    from ts.config.settings import find_config_file
    config_file = find_config_file()
    config_local = str(config_file.parent / "config.local.yaml") if config_file else ""

    _feishu_engine = FeishuEngine(
        app_id=config.feishu.app_id,
        app_secret=config.feishu.app_secret,
        user_access_token=config.feishu.user_access_token,
        refresh_token=config.feishu.refresh_token,
        token_expire_at=config.feishu.token_expire_at,
        config_path=config_local,
    )
    return _feishu_engine


# ── Action helpers ───────────────────────────────────────────

def _get_action_engine(get_config):
    """获取 ActionEngine v3 实例（Markdown 原生模式）."""
    try:
        from action_engine import ActionEngine
    except ImportError:
        import importlib.util
        path = ACTIONS_SKILL_DIR / "action_engine.py"
        if not path.exists():
            return None
        spec = importlib.util.spec_from_file_location("action_engine", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        ActionEngine = module.ActionEngine

    config = get_config()
    return ActionEngine(Path(config.sync.context_dir))


def _guess_action_domain(title: str, detail: str = "") -> str:
    """根据标题和描述推断行动领域."""
    text = (title + " " + detail).lower()

    creation_kw = ["视频", "内容", "封面", "标题", "种草", "创作", "故事",
                   "开头", "口播", "写作", "文章", "脚本"]
    thinking_kw = ["使命", "身份", "反思", "认知", "思考", "模型", "框架",
                   "复盘", "分析"]
    wellness_kw = ["散步", "觉察", "正念", "运动", "睡眠", "冥想", "呼吸"]

    if any(kw in text for kw in creation_kw):
        return "creation"
    if any(kw in text for kw in thinking_kw):
        return "thinking"
    if any(kw in text for kw in wellness_kw):
        return "wellness"
    return "practice"


# ── Reflect engine ───────────────────────────────────────────

def _get_reflect_engine(get_config):
    try:
        from reflect_engine import ReflectEngine
    except ImportError:
        import importlib.util
        path = REFLECT_SKILL_DIR / "reflect_engine.py"
        if not path.exists():
            return None
        spec = importlib.util.spec_from_file_location("reflect_engine", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        ReflectEngine = module.ReflectEngine

    config = get_config()
    return ReflectEngine(Path(config.sync.context_dir))


# ── Role engine ──────────────────────────────────────────────

def _get_role_engine(get_config):
    """获取 RoleEngine 实例."""
    try:
        from role_engine import RoleEngine
    except ImportError:
        import importlib.util
        path = ROLES_SKILL_DIR / "role_engine.py"
        if not path.exists():
            return None
        spec = importlib.util.spec_from_file_location("role_engine", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        RoleEngine = module.RoleEngine

    config = get_config()
    return RoleEngine(Path(config.sync.context_dir), tools_config=config.tools)
