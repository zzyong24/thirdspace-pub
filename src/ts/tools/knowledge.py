"""笔记 & 知识卡片."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path


def register(mcp, get_config, get_manager):
    from ts.items.manager import Item
    from ts.tools._helpers import (
        _safe_filename,
        _fetch_html_with_playwright,
        _get_knowledge_card_guidance,
        _get_feishu_engine,
        _build_intake_frontmatter,
        _update_intake_status,
    )

    @mcp.tool()
    async def add_note(content: str, topic: str, title: str | None = None, publish_slug: str | None = None) -> str:
        """快速添加笔记到指定主题.

        Args:
            content: 笔记内容
            topic: 主题 key
            title: 笔记标题
            publish_slug: 发布用的英文 slug（仅 topic 为 writing 时需要，AI 根据标题自动生成 kebab-case 英文名）
        """
        try:
            mgr = get_manager()
            now = datetime.now()
            note_title = title or f"笔记 {now.strftime('%H:%M')}"

            # 构建 extra 字段：writing 主题自动生成 publish_slug
            extra: dict = {}
            if topic == "writing":
                if publish_slug:
                    extra["publish_slug"] = publish_slug
                else:
                    # 自动从标题生成 kebab-case slug
                    import re
                    slug = re.sub(r'[^\w\s-]', '', note_title)  # 移除非字母数字字符
                    slug = re.sub(r'[-\s]+', '-', slug)  # 连字符替换空格
                    extra["publish_slug"] = slug.lower()

            item = Item(
                title=note_title,
                content=f"# {note_title}\n\n{content}",
                item_type="note",
                topic=topic,
                origin="crafted",
                source="mcp",
                extra=extra,
            )
            filepath = mgr.save_item(item)

            result = f"✅ 笔记已添加到 `{topic}`\n文件: {filepath}"
            if topic == "writing":
                result += f"\n📝 publish_slug: {extra['publish_slug']}"
            return result
        except Exception as e:
            return f"添加失败: {type(e).__name__}: {e}"

    @mcp.tool()
    async def collect_content(
        url: str,
        html: str | None = None,
        topic: str | None = None,
        download_images: bool = True,
    ) -> str:
        """收集网页内容到知识库.

        第一步：抓取网页、提取正文、保存原文到 flux/intake/。
        返回正文给 AI 生成知识卡片后调用 save_knowledge_card 保存。

        支持来源：普通网页、微信文章、知乎文章、飞书文档（/wiki/ 或 /docx/ 链接）。

        Args:
            url: 网页 URL，或飞书文档/Wiki URL
            html: HTML 内容（可选，仅普通网页有效）
            topic: 目标主题（默认 reading）
            download_images: 是否下载图片（飞书文档忽略此参数）
        """
        try:
            from urllib.parse import urlparse

            config = get_config()
            raw_dir = Path(config.sync.raw_dir)
            mgr = get_manager()

            # ── 飞书文档分支 ──────────────────────────────────────────────
            parsed = urlparse(url)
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

                guidance = _get_knowledge_card_guidance({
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

            guidance = _get_knowledge_card_guidance({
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
    async def save_knowledge_card(
        title: str,
        summary: str,
        key_points: list[str],
        thinking_questions: list[str],
        tags: list[str] | None = None,
        topic: str = "reading",
        site_type: str = "web",
        url: str = "",
        author: str = "",
        publish_date: str = "",
        site_name: str = "",
        raw_filepath: str = "",
    ) -> str:
        """保存 AI 生成的知识卡片到知识库.

        Args:
            title: 文章标题
            summary: AI 生成的摘要
            key_points: 关键要点列表
            thinking_questions: 深度思考问题
            tags: 标签列表
            topic: 主题 key
            site_type: 来源站点类型
            url: 原文链接
            author: 作者
            publish_date: 发布日期
            site_name: 站点名称
            raw_filepath: 原文文件名
        """
        try:
            mgr = get_manager()

            # 构建知识卡片 Markdown 内容
            body_lines = [f"# {title}", ""]

            if raw_filepath:
                body_lines.append(f"> **原文全文**: [[flux/intake/{raw_filepath}]]")
            body_lines.extend([
                f"> **来源**: {site_name or site_type}",
                f"> **作者**: {author or '未知'}",
                f"> **发布日期**: {publish_date or '未知'}",
            ])
            if url:
                body_lines.append(f"> **原文链接**: [{url}]({url})")
            body_lines.extend(["", "---", "", "## 摘要", "", summary, "", "## 关键要点", ""])
            for i, point in enumerate(key_points, 1):
                body_lines.append(f"{i}. {point}")
            body_lines.extend(["", "## 深度思考", ""])
            for q in thinking_questions:
                body_lines.append(f"- [ ] {q}")
            body_lines.extend(["", "---", f"\n*收集于 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*"])

            item = Item(
                title=title,
                content="\n".join(body_lines),
                item_type="card",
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

            filepath = mgr.save_item(item, subdir=site_type)

            # 回写原文 status: raw → processed
            status_updated = False
            if raw_filepath:
                config = get_config()
                raw_dir = Path(config.sync.raw_dir)
                status_updated = _update_intake_status(raw_dir, raw_filepath)

            result = f"""✅ 知识卡片已保存

📄 标题: {title}
📍 主题: {topic}
💾 位置: {filepath}
📝 摘要: {summary[:80]}...
🔑 要点: {len(key_points)} 条
❓ 思考: {len(thinking_questions)} 个问题
"""
            if status_updated:
                result += f"📌 原文状态已更新: raw → processed ({raw_filepath})\n"
            return result
        except Exception as e:
            return f"❌ 保存失败: {type(e).__name__}: {e}"
