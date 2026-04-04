"""Mkd2picExporter — 用 Playwright 无头浏览器驱动 mkd2pic 导出图片.

工作流程：
1. 读取 mkd2pic/mcp/madopic_config.json（预设样式配置）
2. 用 Playwright 打开 mkd2pic/index.html
3. 注入 Markdown 内容 + 动态参数（封面标题、导出格式等）
4. 调用 window.MadopicApp 中的导出函数
5. 拦截下载 → 保存到目标目录
6. 返回输出文件路径列表

注意：mkd2pic 前端代码中的 JS 对象名（MadopicApp / MadopicConfig）保持不变，
因为那是前端内部实现，不属于本工程的命名范围。
"""

from __future__ import annotations

import json
import time
import zipfile
from pathlib import Path
from typing import Any


# ──────────────────────────────────────────────────────────────
# 配置路径解析
# ──────────────────────────────────────────────────────────────

# 默认路径 fallback：skills/mkd2pic/scripts/exporter.py → moon/mkd2pic/
_THIS_DIR = Path(__file__).parent
_DEFAULT_MKD2PIC_ROOT = _THIS_DIR.parent.parent.parent.parent / "mkd2pic"


def _resolve_mkd2pic_root(override: str | None = None) -> Path:
    """解析 mkd2pic 根目录：优先用 override，fallback 到默认路径."""
    if override:
        return Path(override)
    return _DEFAULT_MKD2PIC_ROOT


def _config_file(mkd2pic_root: Path) -> Path:
    return mkd2pic_root / "mcp" / "madopic_config.json"


def _index_html(mkd2pic_root: Path) -> Path:
    return mkd2pic_root / "index.html"


# 模块级常量（供直接 import 使用）
MKD2PIC_ROOT = _DEFAULT_MKD2PIC_ROOT
CONFIG_FILE = _config_file(_DEFAULT_MKD2PIC_ROOT)
INDEX_HTML = _index_html(_DEFAULT_MKD2PIC_ROOT)


def load_mcp_config(mkd2pic_root: str | None = None) -> dict[str, Any]:
    """读取预设配置文件，返回字典；文件不存在时返回空 dict."""
    root = _resolve_mkd2pic_root(mkd2pic_root)
    config_file = _config_file(root)
    if config_file.exists():
        with config_file.open(encoding="utf-8") as f:
            raw = json.load(f)
        # 过滤掉所有 _comment/_xxx 的说明键
        return {k: v for k, v in raw.items() if not k.startswith("_")}
    return {}


def save_mcp_config(updates: dict[str, Any], mkd2pic_root: str | None = None) -> None:
    """将 updates 深度合并到配置文件并保存."""
    root = _resolve_mkd2pic_root(mkd2pic_root)
    config_file = _config_file(root)

    existing: dict[str, Any] = {}
    if config_file.exists():
        with config_file.open(encoding="utf-8") as f:
            existing = json.load(f)

    def deep_merge(base: dict, override: dict) -> dict:
        result = dict(base)
        for k, v in override.items():
            if k.startswith("_"):
                continue  # 跳过说明键
            if isinstance(v, dict) and isinstance(result.get(k), dict):
                result[k] = deep_merge(result[k], v)
            else:
                result[k] = v
        return result

    merged = deep_merge(existing, updates)
    config_file.parent.mkdir(parents=True, exist_ok=True)
    with config_file.open("w", encoding="utf-8") as f:
        json.dump(merged, f, ensure_ascii=False, indent=2)


# ──────────────────────────────────────────────────────────────
# 输出目录处理
# ──────────────────────────────────────────────────────────────

def resolve_output_dir(override: str | None, mcp_cfg: dict) -> Path:
    """解析输出目录：优先用 override，其次用配置，最后用 ~/Downloads/mkd2pic-exports."""
    raw = override or mcp_cfg.get("output", {}).get("default_dir", "~/Downloads/mkd2pic-exports")
    path = Path(raw).expanduser()
    path.mkdir(parents=True, exist_ok=True)
    return path


# ──────────────────────────────────────────────────────────────
# 核心导出器
# ──────────────────────────────────────────────────────────────

class Mkd2picExporter:
    """用 Playwright 驱动 mkd2pic 完成图片导出."""

    def __init__(self, mcp_cfg: dict[str, Any] | None = None, mkd2pic_root: str | None = None):
        self.mkd2pic_root = _resolve_mkd2pic_root(mkd2pic_root)
        self.config_file = _config_file(self.mkd2pic_root)
        self.index_html = _index_html(self.mkd2pic_root)
        self.mcp_cfg = mcp_cfg or load_mcp_config(str(self.mkd2pic_root) if mkd2pic_root else None)

    # ── 公共接口 ──────────────────────────────────────────────

    async def export(
        self,
        *,
        content: str | None = None,
        file_path: str | None = None,
        mode: str | None = None,
        cover_title: str | None = None,
        cover_subtitle: str | None = None,
        export_format: str | None = None,
        output_dir: str | None = None,
    ) -> list[str]:
        """执行导出，返回输出文件路径列表."""
        # 解析内容
        md_content = self._resolve_content(content, file_path)
        if not md_content.strip():
            raise ValueError("Markdown 内容为空")

        # 解析参数
        cfg = self.mcp_cfg
        actual_mode = mode or cfg.get("export", {}).get("default_mode", "multi")
        actual_format = export_format or cfg.get("export", {}).get("default_format", "xhs")
        out_dir = resolve_output_dir(output_dir, cfg)

        # 调用 Playwright
        return await self._run_playwright(
            md_content=md_content,
            mode=actual_mode,
            cover_title=cover_title,
            cover_subtitle=cover_subtitle,
            export_format=actual_format,
            out_dir=out_dir,
        )

    # ── 内部方法 ─────────────────────────────────────────────

    def _resolve_content(self, content: str | None, file_path: str | None) -> str:
        if content:
            return content
        if file_path:
            p = Path(file_path).expanduser()
            if not p.exists():
                raise FileNotFoundError(f"Markdown 文件不存在: {file_path}")
            return p.read_text(encoding="utf-8")
        raise ValueError("必须提供 content 或 file_path 之一")

    def _build_config_js(
        self,
        cover_title: str | None,
        cover_subtitle: str | None,
    ) -> str:
        """生成注入到页面的 JS 代码，覆盖 MadopicConfig（前端内部对象名）."""
        cfg = self.mcp_cfg

        overrides: dict[str, Any] = {}

        # 封面
        cover_cfg = dict(cfg.get("cover", {}))
        if cover_title is not None:
            cover_cfg["title"] = cover_title
            cover_cfg["enabled"] = True
        if cover_subtitle is not None:
            cover_cfg["subtitle"] = cover_subtitle
        if cover_cfg:
            overrides["cover"] = cover_cfg

        # 页眉、页脚、背景、布局
        for key in ("header", "footer", "background", "layout"):
            if key in cfg:
                overrides[key] = cfg[key]

        js_lines = ["// 注入预设配置"]
        for section, values in overrides.items():
            clean = {k: v for k, v in values.items() if not k.startswith("_")}
            js_lines.append(
                f"Object.assign(window.MadopicApp.MadopicConfig.{section}, {json.dumps(clean, ensure_ascii=False)});"
            )
        js_lines.append("window.MadopicApp.applyAllConfig();")
        return "\n".join(js_lines)

    async def _run_playwright(
        self,
        *,
        md_content: str,
        mode: str,
        cover_title: str | None,
        cover_subtitle: str | None,
        export_format: str,
        out_dir: Path,
    ) -> list[str]:
        """启动 Playwright，注入内容，执行导出，保存文件."""
        try:
            from playwright.async_api import async_playwright
        except ImportError as e:
            raise ImportError(
                "请先安装 Playwright: pip install playwright && playwright install chromium"
            ) from e

        saved_files: list[str] = []
        timestamp = time.strftime("%Y%m%d_%H%M%S")

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                viewport={"width": 1400, "height": 900},
                accept_downloads=True,
            )
            page = await context.new_page()

            # 打开 mkd2pic
            await page.goto(f"file://{self.index_html.resolve()}")
            # 等待页面完全加载（前端 JS 对象名保持 MadopicApp）
            await page.wait_for_function("() => window.MadopicApp && window.MadopicApp.MadopicConfig")

            # 1. 设置导出格式（xhs / pyq / free）
            mode_btn_id = {
                "xhs": "modeXhsBtn",
                "pyq": "modePyqBtn",
                "free": "modeFreeBtn",
            }.get(export_format, "modeXhsBtn")
            await page.click(f"#{mode_btn_id}")
            await page.wait_for_timeout(300)

            # 2. 注入 Markdown 内容
            await page.evaluate(
                """(md) => {
                    const ta = document.getElementById('markdownInput');
                    const nativeInputValueSetter = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, 'value').set;
                    nativeInputValueSetter.call(ta, md);
                    ta.dispatchEvent(new Event('input', { bubbles: true }));
                }""",
                md_content,
            )
            await page.wait_for_timeout(1500)

            # 3. 注入预设配置
            config_js = self._build_config_js(cover_title, cover_subtitle)
            await page.evaluate(config_js)
            await page.wait_for_timeout(500)

            # 4. 执行导出并捕获下载
            if mode == "multi":
                async with page.expect_download(timeout=120_000) as dl_info:
                    await page.evaluate("window.MadopicApp.exportToMultiPNG()")
                download = dl_info.value
                filename = f"mkd2pic_{timestamp}.zip"
                dest = out_dir / filename
                await download.save_as(str(dest))
                saved_files.append(str(dest))

                png_dir = out_dir / f"mkd2pic_{timestamp}"
                with zipfile.ZipFile(dest, "r") as zf:
                    zf.extractall(png_dir)
                png_files = sorted(png_dir.rglob("*.png"))
                saved_files = [str(p) for p in png_files]

            elif mode == "single":
                async with page.expect_download(timeout=120_000) as dl_info:
                    await page.evaluate("window.MadopicApp.exportToPNG()")
                download = dl_info.value
                filename = f"mkd2pic_{timestamp}.png"
                dest = out_dir / filename
                await download.save_as(str(dest))
                saved_files.append(str(dest))

            elif mode == "pdf":
                async with page.expect_download(timeout=120_000) as dl_info:
                    await page.evaluate("window.MadopicApp.exportToPDF()")
                download = dl_info.value
                filename = f"mkd2pic_{timestamp}.pdf"
                dest = out_dir / filename
                await download.save_as(str(dest))
                saved_files.append(str(dest))

            else:
                raise ValueError(f"不支持的 mode: {mode}，可选值：multi | single | pdf")

            await browser.close()

        return saved_files
