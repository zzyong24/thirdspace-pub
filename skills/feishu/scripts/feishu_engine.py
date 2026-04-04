"""飞书文档引擎.

提供飞书云文档的读取、写入、图片上传等能力。
优先使用 user_access_token（代表用户身份，支持个人版飞书文档写入），
未配置时回退到 tenant_access_token。
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any


class FeishuEngine:
    """飞书文档引擎."""

    def __init__(
        self,
        app_id: str,
        app_secret: str,
        user_access_token: str = "",
        refresh_token: str = "",
        token_expire_at: int = 0,
        config_path: str = "",
    ):
        self.app_id = app_id
        self.app_secret = app_secret
        self._user_token = user_access_token
        self._refresh_token = refresh_token
        self._user_token_expire = float(token_expire_at)
        self._config_path = config_path  # 用于自动回写刷新后的 token

        # tenant token 缓存（fallback 用）
        self._tenant_token: str | None = None
        self._tenant_token_expire: float = 0

    # ──────────────────────────────────────────────
    # 认证
    # ──────────────────────────────────────────────

    def _get_token(self) -> str:
        """获取可用 token：优先 user_access_token，否则 tenant_access_token."""
        if self._user_token:
            return self._get_user_token()
        return self._get_tenant_token()

    def _get_user_token(self) -> str:
        """获取 user_access_token，过期时自动用 refresh_token 续期."""
        # token 还有效
        if self._user_token and time.time() < self._user_token_expire - 60:
            return self._user_token

        # 尝试用 refresh_token 刷新
        if self._refresh_token:
            try:
                self._do_refresh_token()
                return self._user_token
            except Exception as e:
                raise RuntimeError(
                    f"user_access_token 已过期，刷新失败：{e}\n"
                    "请重新运行 python scripts/feishu_auth.py 授权。"
                )

        raise RuntimeError(
            "user_access_token 已过期且无 refresh_token。\n"
            "请运行 python scripts/feishu_auth.py 重新授权。"
        )

    def _do_refresh_token(self) -> None:
        """用 refresh_token 刷新 user_access_token，并回写配置文件."""
        import urllib.request

        # 先拿 app_access_token
        resp = urllib.request.urlopen(urllib.request.Request(
            "https://open.feishu.cn/open-apis/auth/v3/app_access_token/internal",
            data=json.dumps({"app_id": self.app_id, "app_secret": self.app_secret}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        ))
        app_data = json.loads(resp.read().decode())
        app_access_token = app_data["app_access_token"]

        # 刷新
        resp = urllib.request.urlopen(urllib.request.Request(
            "https://open.feishu.cn/open-apis/authen/v1/oidc/refresh_access_token",
            data=json.dumps({
                "grant_type": "refresh_token",
                "refresh_token": self._refresh_token,
            }).encode(),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {app_access_token}",
            },
            method="POST",
        ))
        data = json.loads(resp.read().decode())
        if data.get("code") != 0:
            raise RuntimeError(f"刷新失败: {data.get('msg')}")

        token_data = data.get("data", {})
        self._user_token = token_data["access_token"]
        self._refresh_token = token_data.get("refresh_token", self._refresh_token)
        self._user_token_expire = time.time() + token_data.get("expires_in", 7200)

        # 回写 config.local.yaml
        if self._config_path:
            self._save_tokens_to_config()

    def _save_tokens_to_config(self) -> None:
        """将刷新后的 token 回写到 config.local.yaml."""
        try:
            import yaml
            config_file = Path(self._config_path)
            if config_file.exists():
                with open(config_file, "r", encoding="utf-8") as f:
                    cfg = yaml.safe_load(f) or {}
            else:
                cfg = {}
            cfg.setdefault("feishu", {})
            cfg["feishu"]["user_access_token"] = self._user_token
            cfg["feishu"]["refresh_token"] = self._refresh_token
            cfg["feishu"]["token_expire_at"] = int(self._user_token_expire)
            with open(config_file, "w", encoding="utf-8") as f:
                yaml.dump(cfg, f, allow_unicode=True, default_flow_style=False)
        except Exception:
            pass  # 回写失败不影响主流程

    def _get_tenant_token(self) -> str:
        """获取 tenant_access_token（fallback）."""
        import urllib.request

        if self._tenant_token and time.time() < self._tenant_token_expire - 60:
            return self._tenant_token

        url = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
        payload = json.dumps({"app_id": self.app_id, "app_secret": self.app_secret}).encode()
        req = urllib.request.Request(
            url, data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode())

        if data.get("code") != 0:
            raise RuntimeError(f"飞书认证失败: {data.get('msg')}")

        self._tenant_token = data["tenant_access_token"]
        self._tenant_token_expire = time.time() + data.get("expire", 7200)
        return self._tenant_token

    def _request(
        self,
        method: str,
        path: str,
        payload: dict | None = None,
        binary: bytes | None = None,
        content_type: str = "application/json; charset=utf-8",
        params: dict | None = None,
    ) -> dict[str, Any]:
        """统一 HTTP 请求."""
        import urllib.parse
        import urllib.request

        token = self._get_token()

        # 拼接 query string
        if params:
            query_string = urllib.parse.urlencode(params)
            url = f"https://open.feishu.cn/open-apis{path}?{query_string}"
        else:
            url = f"https://open.feishu.cn/open-apis{path}"

        headers = {"Authorization": f"Bearer {token}"}

        if binary is not None:
            body = binary
            headers["Content-Type"] = content_type
        elif payload is not None:
            body = json.dumps(payload).encode()
            headers["Content-Type"] = "application/json; charset=utf-8"
        else:
            body = None

        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode())

        if data.get("code") != 0:
            raise RuntimeError(f"飞书 API 错误 [{path}]: code={data.get('code')} msg={data.get('msg')}")
        return data

    # ──────────────────────────────────────────────
    # 文档读取
    # ──────────────────────────────────────────────

    def get_doc_content(self, doc_url_or_token: str) -> dict[str, Any]:
        """获取飞书文档内容（返回纯文本 + 原始块结构）.

        Args:
            doc_url_or_token: 文档 URL 或 document_id

        Returns:
            {"document_id": str, "title": str, "plain_text": str, "blocks": list}
        """
        if self._is_wiki_url(doc_url_or_token):
            doc_id = self.resolve_wiki_to_doc_id(doc_url_or_token)
        else:
            doc_id = self._extract_doc_id(doc_url_or_token)

        # 获取文档元信息
        meta = self._request("GET", f"/docx/v1/documents/{doc_id}")
        title = meta.get("data", {}).get("document", {}).get("title", "")

        # 获取块内容
        blocks_data = self._request("GET", f"/docx/v1/documents/{doc_id}/blocks", params={"page_size": "500"})
        blocks = blocks_data.get("data", {}).get("items", [])

        plain_text = self._blocks_to_text(blocks)

        return {
            "document_id": doc_id,
            "title": title,
            "plain_text": plain_text,
            "blocks": blocks,
        }

    def _blocks_to_text(self, blocks: list[dict]) -> str:
        """将块结构转换为纯文本."""
        lines: list[str] = []
        for block in blocks:
            block_type = block.get("block_type", 0)
            text = self._extract_block_text(block)
            if not text:
                continue
            # 标题块加 # 前缀
            if block_type in (2, 3, 4, 5, 6, 7, 8, 9):  # heading1~heading9
                level = block_type - 1
                lines.append(f"{'#' * level} {text}")
            elif block_type == 12:  # code
                lines.append(f"```\n{text}\n```")
            else:
                lines.append(text)
        return "\n\n".join(lines)

    def _extract_block_text(self, block: dict) -> str:
        """从块中提取文本内容."""
        result: list[str] = []
        for key, val in block.items():
            if not isinstance(val, dict):
                continue
            elements = val.get("elements", [])
            for elem in elements:
                text_run = elem.get("text_run", {})
                content = text_run.get("content", "")
                if content:
                    result.append(content)
        return "".join(result)

    # ──────────────────────────────────────────────
    # Wiki 支持
    # ──────────────────────────────────────────────

    def resolve_wiki_to_doc_id(self, wiki_url_or_token: str) -> str:
        """将 Wiki URL 或 wiki token 解析为对应的 docx document_id.

        飞书 Wiki 节点底层是一个 docx 文档，需要通过 wiki API 拿到
        obj_token 后才能调用 docx 相关 API。

        Args:
            wiki_url_or_token: Wiki 页面 URL 或 wiki node token

        Returns:
            对应的 docx document_id (obj_token)
        """
        # 提取 wiki token
        wiki_token = self._extract_wiki_token(wiki_url_or_token)

        data = self._request("GET", "/wiki/v2/spaces/get_node", params={"token": wiki_token})
        node = data.get("data", {}).get("node", {})
        obj_token = node.get("obj_token", "")
        obj_type = node.get("obj_type", "")

        if not obj_token:
            raise RuntimeError(f"无法从 Wiki 节点获取文档 token，响应: {node}")
        if obj_type != "docx":
            raise RuntimeError(f"Wiki 节点类型为 {obj_type}，当前仅支持 docx 类型")

        return obj_token

    def _extract_wiki_token(self, wiki_url_or_token: str) -> str:
        """从 Wiki URL 中提取 node token."""
        # 形如 https://xxx.feishu.cn/wiki/AbCdEfGh 或 https://my.feishu.cn/wiki/AbCdEfGh
        match = re.search(r"/wiki/([A-Za-z0-9_-]+)", wiki_url_or_token)
        if match:
            return match.group(1)
        # 直接就是 token
        if re.match(r"^[A-Za-z0-9_-]{10,}$", wiki_url_or_token):
            return wiki_url_or_token
        raise ValueError(f"无法识别的 Wiki URL 或 token: {wiki_url_or_token}")

    def _is_wiki_url(self, url: str) -> bool:
        """判断是否是 Wiki 链接."""
        return "/wiki/" in url

    # ──────────────────────────────────────────────
    # 文档写入
    # ──────────────────────────────────────────────

    def append_content(
        self,
        doc_url_or_token: str,
        markdown_text: str,
        assets_dir: str = "",
    ) -> dict[str, Any]:
        """在文档末尾追加内容（Markdown 转块）.支持 Wiki URL 和 docx URL。

        Args:
            doc_url_or_token: 文档 URL（/wiki/ 或 /docx/）或 document_id
            markdown_text: 要追加的 Markdown 文本
            assets_dir: 图片所在目录（用于上传 Obsidian ![[]] 引用的图片）

        Returns:
            {"document_id": str, "appended_blocks": int, "images_uploaded": int}
        """
        if self._is_wiki_url(doc_url_or_token):
            doc_id = self.resolve_wiki_to_doc_id(doc_url_or_token)
        else:
            doc_id = self._extract_doc_id(doc_url_or_token)

        # 获取文档根块 ID
        blocks_data = self._request("GET", f"/docx/v1/documents/{doc_id}/blocks", params={"page_size": "1"})
        items = blocks_data.get("data", {}).get("items", [])
        if not items:
            raise RuntimeError("无法获取文档根块")
        root_block_id = items[0]["block_id"]

        # 转换 Markdown 为块（图片引用先保留为 _IMAGE_ 占位）
        blocks = self._markdown_to_blocks(markdown_text)
        if not blocks:
            return {"document_id": doc_id, "appended_blocks": 0, "images_uploaded": 0}

        # 处理图片：找到占位块，上传图片后替换为真实图片块
        images_uploaded = 0
        processed: list[dict] = []
        for block in blocks:
            if block.get("_image_ref"):
                img_name = block["_image_ref"]
                if assets_dir:
                    assets_path = Path(assets_dir)
                    img_path = assets_path / img_name
                    if img_path.exists():
                        try:
                            file_token = self._upload_image_to_drive(str(img_path), doc_id)
                            processed.append({
                                "block_type": 27,
                                "image": {"file_token": file_token},
                            })
                            images_uploaded += 1
                        except Exception as e:
                            processed.append(self._make_text_block(f"[图片：{img_name}（上传失败：{e}）]"))
                    else:
                        processed.append(self._make_text_block(f"[图片：{img_name}]"))
                else:
                    # 无 assets_dir，写文字占位
                    processed.append(self._make_text_block(f"[图片：{img_name}]"))
            else:
                processed.append(block)
        blocks = processed

        # 分批追加（飞书 API 每次最多 50 个子块）
        BATCH_SIZE = 50
        total = len(blocks)
        for start in range(0, total, BATCH_SIZE):
            batch = blocks[start: start + BATCH_SIZE]
            payload = {"children": batch, "index": -1}
            self._request(
                "POST",
                f"/docx/v1/documents/{doc_id}/blocks/{root_block_id}/children",
                payload,
            )

        return {"document_id": doc_id, "appended_blocks": total, "images_uploaded": images_uploaded}

    def update_doc_title(self, doc_url_or_token: str, new_title: str) -> dict[str, Any]:
        """更新文档标题.

        Args:
            doc_url_or_token: 文档 URL 或 document_id
            new_title: 新标题

        Returns:
            {"document_id": str, "title": str}
        """
        doc_id = self._extract_doc_id(doc_url_or_token)
        payload = {
            "title": {
                "elements": [{"text_run": {"content": new_title}}],
                "style": {},
            }
        }
        self._request("PATCH", f"/docx/v1/documents/{doc_id}/blocks/{doc_id}", payload)
        return {"document_id": doc_id, "title": new_title}

    # ──────────────────────────────────────────────
    # 图片上传
    # ──────────────────────────────────────────────

    def _upload_image_to_drive(self, image_path: str, doc_id: str) -> str:
        """上传图片到飞书云空间，返回可嵌入文档的 file_token.

        飞书文档图片块（block_type=27）需要 file_token，
        通过 /drive/v1/medias/upload_all 接口上传。
        """
        import mimetypes

        path = Path(image_path)
        if not path.exists():
            raise FileNotFoundError(f"图片不存在: {image_path}")

        mime_type = mimetypes.guess_type(str(path))[0] or "image/png"
        image_data = path.read_bytes()
        file_size = len(image_data)

        # 构造 multipart/form-data
        boundary = "----FeishuDriveUpload"
        body_parts: list[bytes] = []

        def add_field(name: str, value: str) -> None:
            body_parts.append(
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode()
            )

        add_field("file_name", path.name)
        add_field("parent_type", "docx_image")
        add_field("parent_node", doc_id)
        add_field("size", str(file_size))

        body_parts.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{path.name}\"\r\nContent-Type: {mime_type}\r\n\r\n".encode()
        )
        body_parts.append(image_data)
        body_parts.append(b"\r\n")
        body_parts.append(f"--{boundary}--\r\n".encode())

        body = b"".join(body_parts)
        content_type = f"multipart/form-data; boundary={boundary}"

        data = self._request(
            "POST",
            "/drive/v1/medias/upload_all",
            binary=body,
            content_type=content_type,
        )
        file_token = data.get("data", {}).get("file_token", "")
        if not file_token:
            raise RuntimeError(f"上传图片失败，未获取到 file_token：{data}")
        return file_token

    def upload_image(self, image_path: str, doc_url_or_token: str = "") -> dict[str, Any]:
        """上传图片到飞书，返回 file_token 和可嵌入的飞书图片 URL.

        Args:
            image_path: 本地图片路径
            doc_url_or_token: 关联的文档（可选，用于权限绑定）

        Returns:
            {"file_token": str, "image_key": str}
        """
        import mimetypes
        import urllib.parse

        path = Path(image_path)
        if not path.exists():
            raise FileNotFoundError(f"图片不存在: {image_path}")

        mime_type = mimetypes.guess_type(str(path))[0] or "image/png"
        image_data = path.read_bytes()

        # 构造 multipart/form-data
        boundary = "----FeishuUploadBoundary"
        body_parts: list[bytes] = []

        def add_field(name: str, value: str) -> None:
            body_parts.append(
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode()
            )

        add_field("image_type", "message")

        # 图片文件 part
        body_parts.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{path.name}\"\r\nContent-Type: {mime_type}\r\n\r\n".encode()
        )
        body_parts.append(image_data)
        body_parts.append(b"\r\n")
        body_parts.append(f"--{boundary}--\r\n".encode())

        body = b"".join(body_parts)
        content_type = f"multipart/form-data; boundary={boundary}"

        data = self._request("POST", "/im/v1/images", binary=body, content_type=content_type)
        image_key = data.get("data", {}).get("image_key", "")

        return {"image_key": image_key}

    def insert_image_to_doc(self, doc_url_or_token: str, image_path: str) -> dict[str, Any]:
        """上传图片并插入到文档末尾。支持 Wiki URL 和 docx URL。

        Args:
            doc_url_or_token: 文档 URL（/wiki/ 或 /docx/）或 document_id
            image_path: 本地图片路径

        Returns:
            {"document_id": str, "image_key": str}
        """
        if self._is_wiki_url(doc_url_or_token):
            doc_id = self.resolve_wiki_to_doc_id(doc_url_or_token)
        else:
            doc_id = self._extract_doc_id(doc_url_or_token)

        # 1. 上传图片
        upload_result = self.upload_image(image_path, doc_url_or_token)
        image_key = upload_result["image_key"]

        # 2. 获取根块 ID
        blocks_data = self._request("GET", f"/docx/v1/documents/{doc_id}/blocks", params={"page_size": "1"})
        items = blocks_data.get("data", {}).get("items", [])
        root_block_id = items[0]["block_id"]

        # 3. 插入图片块
        image_block = {
            "block_type": 27,  # 图片块
            "image": {"file_token": image_key},
        }
        payload = {"children": [image_block], "index": -1}
        self._request("POST", f"/docx/v1/documents/{doc_id}/blocks/{root_block_id}/children", payload)

        return {"document_id": doc_id, "image_key": image_key}

    # ──────────────────────────────────────────────
    # 工具方法
    # ──────────────────────────────────────────────

    def _extract_doc_id(self, doc_url_or_token: str) -> str:
        """从 URL 或直接 token 中提取 document_id."""
        # 形如 https://xxx.feishu.cn/docx/AbCdEfGh
        match = re.search(r"/docx/([A-Za-z0-9_-]+)", doc_url_or_token)
        if match:
            return match.group(1)
        # 形如 https://xxx.feishu.cn/docs/AbCdEfGh
        match = re.search(r"/docs/([A-Za-z0-9_-]+)", doc_url_or_token)
        if match:
            return match.group(1)
        # 直接就是 token
        if re.match(r"^[A-Za-z0-9_-]{10,}$", doc_url_or_token):
            return doc_url_or_token
        raise ValueError(f"无法识别的文档 URL 或 token: {doc_url_or_token}")

    def _markdown_to_blocks(self, text: str) -> list[dict]:
        """将 Markdown 文本转换为飞书文档块列表."""
        blocks: list[dict] = []
        lines = text.split("\n")
        total = len(lines)

        # ── 1. 跳过 frontmatter（开头的 ---...--- 块）──────────────────
        i = 0
        if lines and lines[0].strip() == "---":
            i = 1
            while i < total and lines[i].strip() != "---":
                i += 1
            i += 1  # 跳过结束的 ---

        # ── 2. 逐行解析 ─────────────────────────────────────────────────
        while i < total:
            line = lines[i]

            # ── 行内 frontmatter 块（正文里出现的 ---title:... --- 形式）
            if line.strip() == "---":
                # 判断后续是否是 frontmatter 字段（key: value）
                j = i + 1
                looks_like_fm = False
                while j < total and lines[j].strip() != "---":
                    if re.match(r"^\w[\w\s]*:.*", lines[j].strip()):
                        looks_like_fm = True
                    j += 1
                if looks_like_fm and j < total:
                    # 跳过整个块
                    i = j + 1
                    continue
                else:
                    # 普通分割线
                    blocks.append({"block_type": 22, "divider": {}})
                    i += 1
                    continue

            # ── 代码块 ──────────────────────────────────────────────────
            if line.startswith("```"):
                code_lines: list[str] = []
                lang = line[3:].strip()
                i += 1
                while i < total and not lines[i].startswith("```"):
                    code_lines.append(lines[i])
                    i += 1
                code_text = "\n".join(code_lines)
                # 每行作为一个段落（个人版不支持 code 块）
                if code_text.strip():
                    blocks.append(self._make_text_block(f"[{lang or 'code'}]"))
                    for cl in code_lines:
                        if cl.strip():
                            blocks.append(self._make_text_block(f"    {cl}"))
                i += 1
                continue

            # ── 标题 ────────────────────────────────────────────────────
            heading_match = re.match(r"^(#{1,9})\s+(.*)", line)
            if heading_match:
                level = len(heading_match.group(1))
                content = heading_match.group(2).strip()
                blocks.append(self._make_heading_block(content, level))
                i += 1
                continue

            # ── 表格 ────────────────────────────────────────────────────
            if re.match(r"^\|", line):
                # 收集整个表格
                table_lines = []
                while i < total and re.match(r"^\|", lines[i]):
                    table_lines.append(lines[i])
                    i += 1
                # 解析行：过滤分隔行（只含 |, -, :, 空格）
                rows = []
                for tl in table_lines:
                    if re.match(r"^[\|\-\:\s]+$", tl):
                        continue
                    cells = [c.strip() for c in tl.strip().strip("|").split("|")]
                    rows.append(cells)
                if rows:
                    header = rows[0]
                    # 表头：每列用 " | " 分隔，加粗
                    header_elements: list[dict] = []
                    for ci, h in enumerate(header):
                        if ci > 0:
                            header_elements.append({"text_run": {"content": "  |  "}})
                        header_elements.append({"text_run": {"content": h,
                                                              "text_element_style": {"bold": True}}})
                    blocks.append({"block_type": 2, "text": {"elements": header_elements}})
                    # 数据行：每列用 " | " 分隔，保留行内格式
                    for row in rows[1:]:
                        while len(row) < len(header):
                            row.append("")
                        row_elements: list[dict] = []
                        for ci, cell in enumerate(row):
                            if ci > 0:
                                row_elements.append({"text_run": {"content": "  |  "}})
                            row_elements.extend(self._parse_inline_elements(cell))
                        if row_elements:
                            blocks.append({"block_type": 2, "text": {"elements": row_elements}})
                continue

            # ── 有序列表 ────────────────────────────────────────────────
            ol_match = re.match(r"^(\d+)\.\s+(.*)", line)
            if ol_match:
                num = ol_match.group(1)
                content = ol_match.group(2)
                blocks.append(self._make_ordered_list_block(f"{num}. {content}"))
                i += 1
                continue

            # ── 无序列表 ────────────────────────────────────────────────
            if re.match(r"^[-*]\s+", line):
                content = re.sub(r"^[-*]\s+", "", line)
                blocks.append(self._make_bullet_block(content))
                i += 1
                continue

            # ── 引用块（blockquote）────────────────────────────────────
            if line.startswith(">"):
                content = re.sub(r"^>\s*", "", line)
                # Obsidian 图片嵌入 ![[xxx]] → 图片占位块
                img_match = re.search(r"!\[\[([^\]]+)\]\]", content)
                if img_match:
                    img_name = img_match.group(1)
                    blocks.append({"block_type": 27, "_image_ref": img_name})
                    i += 1
                    continue
                if content.strip():
                    blocks.append(self._make_text_block(f"💬 {content}"))
                i += 1
                continue

            # ── Obsidian 图片嵌入 ![[xxx]] → 图片占位块 ───────────────
            if re.match(r"^!\[\[.*\]\]", line.strip()):
                img_match = re.search(r"!\[\[([^\]]+)\]\]", line)
                if img_match:
                    img_name = img_match.group(1)
                    blocks.append({"block_type": 27, "_image_ref": img_name})
                i += 1
                continue

            # ── 纯分割线 ────────────────────────────────────────────────
            if re.match(r"^---+$", line.strip()):
                blocks.append({"block_type": 22, "divider": {}})
                i += 1
                continue

            # ── 空行跳过 ────────────────────────────────────────────────
            if not line.strip():
                i += 1
                continue

            # ── 普通段落 ────────────────────────────────────────────────
            blocks.append(self._make_text_block(line))
            i += 1

        return blocks

    def _strip_inline_md(self, text: str) -> str:
        """将内联 Markdown 转为纯文本（链接、加粗、斜体、行内代码）."""
        # [link text](url) → link text
        text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
        # **bold** or __bold__ → bold
        text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
        text = re.sub(r"__(.+?)__", r"\1", text)
        # *italic* or _italic_ → italic
        text = re.sub(r"\*(.+?)\*", r"\1", text)
        text = re.sub(r"_(.+?)_", r"\1", text)
        # `code` → code
        text = re.sub(r"`([^`]+)`", r"\1", text)
        return text

    def _parse_inline_elements(self, text: str) -> list[dict]:
        """将内联 Markdown 解析为飞书 text_run elements，保留加粗/代码/链接样式."""
        elements: list[dict] = []

        # 分段解析：**bold**, `code`, [link](url), 其余为普通文本
        pattern = re.compile(
            r"(\*\*(?P<bold>.+?)\*\*"
            r"|`(?P<code>[^`]+)`"
            r"|\[(?P<link_text>[^\]]+)\]\((?P<link_url>[^)]+)\)"
            r"|__(?P<bold2>.+?)__)"
        )

        pos = 0
        for m in pattern.finditer(text):
            # 普通文本段
            if m.start() > pos:
                plain = text[pos:m.start()]
                if plain:
                    elements.append({"text_run": {"content": plain}})
            # 匹配段
            if m.group("bold") or m.group("bold2"):
                content = m.group("bold") or m.group("bold2")
                elements.append({"text_run": {"content": content,
                                               "text_element_style": {"bold": True}}})
            elif m.group("code"):
                elements.append({"text_run": {"content": m.group("code"),
                                               "text_element_style": {"inline_code": True}}})
            elif m.group("link_text"):
                elements.append({"text_run": {"content": m.group("link_text")}})
            pos = m.end()

        # 尾部普通文本
        if pos < len(text):
            tail = text[pos:]
            if tail:
                elements.append({"text_run": {"content": tail}})

        return elements or [{"text_run": {"content": text}}]

    def _make_text_run(self, text: str) -> dict:
        return {"text_run": {"content": self._strip_inline_md(text)}}

    def _make_text_block(self, text: str) -> dict:
        return {
            "block_type": 2,  # paragraph
            "text": {"elements": self._parse_inline_elements(text)},
        }

    def _make_heading_block(self, text: str, level: int = 1) -> dict:
        # block_type: heading1=3, heading2=4 ... heading9=11
        block_type = min(level + 2, 11)
        return {
            "block_type": block_type,
            f"heading{level}": {"elements": self._parse_inline_elements(text)},
        }

    def _make_bullet_block(self, text: str) -> dict:
        # 飞书个人版创建 bullet(13) 块有限制，退化为带前缀的段落块
        elements = self._parse_inline_elements(text)
        # 在第一个 element 前加 "• " 前缀
        if elements and "text_run" in elements[0]:
            elements[0]["text_run"]["content"] = "• " + elements[0]["text_run"]["content"]
        else:
            elements.insert(0, {"text_run": {"content": "• "}})
        return {
            "block_type": 2,
            "text": {"elements": elements},
        }

    def _make_ordered_list_block(self, text: str) -> dict:
        # 飞书个人版创建 ordered(14) 块有限制，退化为段落块（编号由调用方保留在文本里）
        return {
            "block_type": 2,
            "text": {"elements": self._parse_inline_elements(text)},
        }

    def _make_code_block(self, code: str, language: str = "") -> dict:
        # 飞书个人版 code(12) 块写入有限制，退化为段落块（每行一个块）
        # 调用方通过 _markdown_to_blocks 已处理，此处将多行代码合并为一段
        return self._make_text_block(code)
