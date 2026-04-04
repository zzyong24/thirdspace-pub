"""学习文档收集（高密度内容专用）."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path


def register(mcp, get_config, get_manager):
    from ts.items.manager import Item
    from ts.tools._helpers import (
        _safe_filename,
        _fetch_html_with_playwright,
        _get_study_doc_guidance,
        _get_feishu_engine,
        _build_intake_frontmatter,
        _update_intake_status,
    )

    @mcp.tool()
    async def collect_study(
        url: str,
        html: str | None = None,
        topic: str | None = None,
        download_images: bool = True,
    ) -> str:
        """收集高密度内容（视频访谈/播客/教程）生成学习文档。

        第一步：抓取内容、提取正文、保存原文。
        返回正文给 AI 生成学习文档后调用 save_study_doc 保存。

        适用场景：
        - 视频访谈、播客（知识密度高，不适合压缩成卡片）
        - 长篇教程、技术文档
        - 任何需要"详尽笔记"而非"反思卡片"的内容

        区别于 collect_content：
        - collect_content → 生成知识卡片（促进反思）
        - collect_study → 生成学习文档（便于复习）

        Args:
            url: 网页 URL
            html: HTML 内容（可选，仅普通网页有效）
            topic: 目标主题（默认 reading）
            download_images: 是否下载图片
        """
        try:
            from urllib.parse import urlparse

            config = get_config()
            raw_dir = Path(config.sync.raw_dir)
            mgr = get_manager()

            parsed = urlparse(url)

            # ── 飞书文档分支 ──────────────────────────────────────────────
            is_feishu = (
                parsed.netloc.endswith("feishu.cn") or parsed.netloc.endswith("larksuite.com")
            ) and ("/wiki/" in url or "/docx/" in url)

            if is_feishu:
                engine = _get_feishu_engine()
                if engine is None:
                    return "❌ 飞书未配置，请在 config.local.yaml 中填入 app_id / app_secret / user_access_token"
                try:
                    result = engine.get_doc_content(url)
                except Exception as e:
                    return f"❌ 飞书读取失败: {type(e).__name__}: {e}"

                title = result["title"] or "飞书文档"
                content = result["plain_text"]
                doc_id = result["document_id"]
                final_topic = topic or "reading"
                mgr.ensure_topic(final_topic)

                # 保存原文到 flux/intake/
                now = datetime.now()
                safe_title = _safe_filename(title, 50)
                collect_dir = raw_dir / "intake"
                collect_dir.mkdir(parents=True, exist_ok=True)
                raw_filename = f"feishu_{now.strftime('%Y%m%d_%H%M%S')}_{safe_title}.md"
                raw_filepath = collect_dir / raw_filename

                # URL 去重
                is_duplicate = False
                for existing_file in collect_dir.glob("*.md"):
                    try:
                        head = existing_file.read_text(encoding="utf-8")[:500]
                        if url in head or doc_id in head:
                            is_duplicate = True
                            raw_filepath = existing_file
                            break
                    except Exception:
                        continue

                if not is_duplicate:
                    fm = _build_intake_frontmatter(
                        title=title, url=url, site_type="feishu", topic=final_topic,
                    )
                    raw_filepath.write_text(
                        f"{fm}\n\n# {title}\n\n{content}",
                        encoding="utf-8",
                    )

                raw_abs_path = str(raw_filepath.resolve())

                guidance = _get_study_doc_guidance({
                    "title": title, "topic": final_topic, "site_type": "feishu",
                    "url": url, "raw_filepath": raw_filepath.name,
                    "intake_dir": str(collect_dir),
                })
                return f"""✅ 飞书文档获取完成

📄 标题: {title}
🆔 文档 ID: {doc_id}
📍 主题: {final_topic}
📁 原文: {raw_filepath.name}
📂 原文完整路径: {raw_abs_path}

---
{guidance}
"""

            # ── 普通网页分支 ──────────────────────────────────────────────
            from ts.extractors import WebExtractor, ImageHandler
            from ts.extractors.sites import WechatExtractor, ZhihuExtractor

            if not html:
                try:
                    html = await _fetch_html_with_playwright(url)
                except ImportError:
                    return "⚠️ 需要 Playwright: pip install playwright && playwright install chromium"
                except Exception as e:
                    return f"❌ 抓取失败: {type(e).__name__}: {e}"

            netloc = parsed.netloc.lower()
            if "mp.weixin.qq.com" in netloc or "weixin.qq.com" in netloc:
                extractor = WechatExtractor()
            elif "zhihu.com" in netloc:
                extractor = ZhihuExtractor()
            else:
                extractor = WebExtractor()

            extracted = await extractor.extract(url, html)

            image_infos = []
            processed_content = extracted.content
            if download_images and extracted.images:
                assets_dir = raw_dir / "intake" / "assets" / "images"
                image_handler = ImageHandler(assets_dir=assets_dir)
                processed_content, image_infos = await image_handler.process_content(
                    extracted.content, source_url=url
                )

            final_topic = topic or "reading"
            mgr.ensure_topic(final_topic)

            # 保存原文到 flux/intake/
            now = datetime.now()
            safe_title = _safe_filename(extracted.title, 50)
            collect_dir = raw_dir / "intake"
            collect_dir.mkdir(parents=True, exist_ok=True)
            raw_filename = f"{extracted.site_type}_{now.strftime('%Y%m%d_%H%M%S')}_{safe_title}.md"
            raw_filepath = collect_dir / raw_filename

            # URL 去重
            is_duplicate = False
            for existing_file in collect_dir.glob("*.md"):
                try:
                    head = existing_file.read_text(encoding="utf-8")[:500]
                    if url in head:
                        is_duplicate = True
                        raw_filepath = existing_file
                        break
                except Exception:
                    continue

            if not is_duplicate:
                fm = _build_intake_frontmatter(
                    title=extracted.title, url=url,
                    site_type=extracted.site_type, topic=final_topic,
                    author=extracted.author or '',
                    publish_date=extracted.publish_date or '',
                    site_name=extracted.site_name or extracted.site_type,
                )
                raw_filepath.write_text(
                    f"{fm}\n\n# {extracted.title}\n\n{processed_content}",
                    encoding="utf-8",
                )

            raw_abs_path = str(raw_filepath.resolve())

            guidance = _get_study_doc_guidance({
                "title": extracted.title, "topic": final_topic,
                "site_type": extracted.site_type, "url": url,
                "author": extracted.author or '', "publish_date": extracted.publish_date or '',
                "site_name": extracted.site_name or extracted.site_type,
                "raw_filepath": raw_filepath.name, "intake_dir": str(collect_dir),
            })
            return f"""✅ 内容抓取完成

📄 标题: {extracted.title}
👤 作者: {extracted.author or '未知'}
🏠 来源: {extracted.site_name or extracted.site_type}
📅 发布: {extracted.publish_date or '未知'}
📊 字数: {extracted.word_count}
📍 主题: {final_topic}
📁 原文: {raw_filepath.name}
📂 原文完整路径: {raw_abs_path}

---
{guidance}
"""
        except ImportError as e:
            return f"⚠️ 缺少依赖: {e}\npip install trafilatura beautifulsoup4"
        except Exception as e:
            return f"❌ 收集失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def save_study_doc(
        title: str,
        content: str,
        topic: str = "reading",
        tags: list[str] | None = None,
        site_type: str = "web",
        url: str = "",
        author: str = "",
        publish_date: str = "",
        site_name: str = "",
        raw_filepath: str = "",
    ) -> str:
        """保存 AI 生成的学习文档到知识库.

        Args:
            title: 内容标题
            content: 学习文档正文（Markdown 格式）
            topic: 主题 key
            tags: 标签列表
            site_type: 来源站点类型
            url: 原文链接
            author: 作者
            publish_date: 发布日期
            site_name: 站点名称
            raw_filepath: 原文文件名
        """
        try:
            mgr = get_manager()

            item = Item(
                title=title,
                content=content,
                item_type="study",
                topic=topic,
                origin="found",
                source=site_type,
                tags=tags or [],
                url=url,
                author=author,
                extra={
                    "publish_date": publish_date,
                    "site_name": site_name,
                },
            )

            # 保存到 found/{topic}/study/ 子目录
            filepath = mgr.save_item(item, subdir="study")

            # 回写原文 status: raw → processed
            status_updated = False
            if raw_filepath:
                config = get_config()
                raw_dir = Path(config.sync.raw_dir)
                status_updated = _update_intake_status(raw_dir, raw_filepath)

            result = f"""✅ 学习文档已保存

📄 标题: {title}
📍 主题: {topic}
💾 位置: {filepath}
📝 类型: 学习文档（study）
🏷️ 标签: {', '.join(tags) if tags else '无'}
"""
            if status_updated:
                result += f"📌 原文状态已更新: raw → processed ({raw_filepath})\n"
            return result
        except Exception as e:
            return f"❌ 保存失败: {type(e).__name__}: {e}"
