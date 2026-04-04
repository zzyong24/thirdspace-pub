"""飞书 OAuth 授权脚本.

运行此脚本，完成一次浏览器授权，自动将 user_access_token 和
refresh_token 写入 config.local.yaml。

用法：
    python scripts/feishu_auth.py
"""

from __future__ import annotations

import http.server
import json
import os
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

import yaml

# ──────────────────────────────────────────────
# 配置
# ──────────────────────────────────────────────

CALLBACK_PORT = 9721
REDIRECT_URI = f"http://localhost:{CALLBACK_PORT}/callback"

# 个人版飞书 OAuth 不需要声明 scope
# user_access_token 天然携带用户自身的文档操作权限
SCOPES = ""

CONFIG_LOCAL = Path(__file__).parent.parent / "config.local.yaml"


# ──────────────────────────────────────────────
# 读取配置
# ──────────────────────────────────────────────

def load_local_config() -> dict:
    if CONFIG_LOCAL.exists():
        with open(CONFIG_LOCAL, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    return {}


def save_local_config(data: dict) -> None:
    with open(CONFIG_LOCAL, "w", encoding="utf-8") as f:
        yaml.dump(data, f, allow_unicode=True, default_flow_style=False)


# ──────────────────────────────────────────────
# OAuth 流程
# ──────────────────────────────────────────────

def get_auth_url(app_id: str) -> str:
    # 根据实际开通的用户授权范围填写
    scopes = [
        "wiki:wiki",
        "docx:document",
        "docx:document:write_only",
        "drive:drive",
    ]
    params: dict[str, str] = {
        "app_id": app_id,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "state": "feishu_auth",
        "scope": " ".join(scopes),
    }
    query_string = urllib.parse.urlencode(params)
    return f"https://open.feishu.cn/open-apis/authen/v1/authorize?{query_string}"


def exchange_code_for_token(code: str, app_id: str, app_secret: str) -> dict:
    """用授权码换取 user_access_token 和 refresh_token."""
    # Step 1: 获取 app_access_token
    resp = urllib.request.urlopen(urllib.request.Request(
        "https://open.feishu.cn/open-apis/auth/v3/app_access_token/internal",
        data=json.dumps({"app_id": app_id, "app_secret": app_secret}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    ))
    app_token_data = json.loads(resp.read().decode())
    if app_token_data.get("code") != 0:
        raise RuntimeError(f"获取 app_access_token 失败: {app_token_data.get('msg')}")
    app_access_token = app_token_data["app_access_token"]

    # Step 2: 用 code 换 user_access_token
    resp = urllib.request.urlopen(urllib.request.Request(
        "https://open.feishu.cn/open-apis/authen/v1/oidc/access_token",
        data=json.dumps({
            "grant_type": "authorization_code",
            "code": code,
        }).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {app_access_token}",
        },
        method="POST",
    ))
    token_data = json.loads(resp.read().decode())
    if token_data.get("code") != 0:
        raise RuntimeError(f"换取 user_access_token 失败: {token_data.get('msg')}")

    return token_data.get("data", {})


def refresh_user_token(refresh_token: str, app_id: str, app_secret: str) -> dict:
    """用 refresh_token 刷新 user_access_token."""
    # 先拿 app_access_token
    resp = urllib.request.urlopen(urllib.request.Request(
        "https://open.feishu.cn/open-apis/auth/v3/app_access_token/internal",
        data=json.dumps({"app_id": app_id, "app_secret": app_secret}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    ))
    app_token_data = json.loads(resp.read().decode())
    app_access_token = app_token_data["app_access_token"]

    resp = urllib.request.urlopen(urllib.request.Request(
        "https://open.feishu.cn/open-apis/authen/v1/oidc/refresh_access_token",
        data=json.dumps({
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        }).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {app_access_token}",
        },
        method="POST",
    ))
    data = json.loads(resp.read().decode())
    if data.get("code") != 0:
        raise RuntimeError(f"刷新 token 失败: {data.get('msg')}")
    return data.get("data", {})


# ──────────────────────────────────────────────
# 本地 HTTP 回调服务
# ──────────────────────────────────────────────

class CallbackHandler(http.server.BaseHTTPRequestHandler):
    code: str | None = None
    error: str | None = None

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)

        if "code" in params:
            CallbackHandler.code = params["code"][0]
            body = b"<h2>\u6388\u6743\u6210\u529f\uff01\u53ef\u4ee5\u5173\u95ed\u6b64\u9875\u9762\u4e86\u3002</h2>"
        elif "error" in params:
            CallbackHandler.error = params.get("error_description", ["Unknown error"])[0]
            body = f"<h2>\u6388\u6743\u5931\u8d25\uff1a{CallbackHandler.error}</h2>".encode()
        else:
            body = b"<h2>Waiting...</h2>"

        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass  # 静默日志


def wait_for_callback(timeout: int = 120) -> str:
    """启动本地回调服务，等待授权码."""
    server = http.server.HTTPServer(("localhost", CALLBACK_PORT), CallbackHandler)
    server.timeout = 1

    deadline = time.time() + timeout
    while time.time() < deadline:
        server.handle_request()
        if CallbackHandler.code:
            server.server_close()
            return CallbackHandler.code
        if CallbackHandler.error:
            server.server_close()
            raise RuntimeError(f"授权失败: {CallbackHandler.error}")

    server.server_close()
    raise TimeoutError("等待授权超时（2分钟），请重试。")


# ──────────────────────────────────────────────
# 主流程
# ──────────────────────────────────────────────

def main():
    print("=" * 50)
    print("飞书 OAuth 授权")
    print("=" * 50)

    # 读取凭证
    cfg = load_local_config()
    feishu_cfg = cfg.get("feishu", {})
    app_id = feishu_cfg.get("app_id", "")
    app_secret = feishu_cfg.get("app_secret", "")

    if not app_id or not app_secret:
        print("❌ 未找到 app_id / app_secret，请先填写 config.local.yaml")
        return

    print(f"\n📱 App ID: {app_id}")
    print(f"\n⚠️  请确认飞书开放平台已配置重定向 URL：")
    print(f"   {REDIRECT_URI}")
    print(f"\n   配置路径：开放平台 → 你的应用 → 安全设置 → 重定向 URL")
    input("\n按回车键继续，浏览器将打开授权页面...")

    # 打开浏览器授权
    auth_url = get_auth_url(app_id)
    print(f"\n🌐 正在打开浏览器...")
    webbrowser.open(auth_url)
    print(f"   如果浏览器未自动打开，请手动访问：\n   {auth_url}")

    # 等待回调
    print(f"\n⏳ 等待授权完成（最多 2 分钟）...")
    code = wait_for_callback()
    print(f"✅ 收到授权码")

    # 换取 token
    print(f"\n🔄 正在换取 user_access_token...")
    token_data = exchange_code_for_token(code, app_id, app_secret)

    user_access_token = token_data.get("access_token", "")
    refresh_token = token_data.get("refresh_token", "")
    expires_in = token_data.get("expires_in", 7200)
    token_expire_at = int(time.time()) + expires_in

    if not user_access_token:
        print(f"❌ 获取 token 失败，响应：{token_data}")
        return

    # 保存到 config.local.yaml
    cfg["feishu"]["user_access_token"] = user_access_token
    cfg["feishu"]["refresh_token"] = refresh_token
    cfg["feishu"]["token_expire_at"] = token_expire_at
    save_local_config(cfg)

    print(f"\n✅ 授权成功！")
    print(f"   user_access_token 已保存到 config.local.yaml")
    print(f"   有效期：{expires_in // 3600} 小时（过期后自动用 refresh_token 续期）")
    print(f"\n现在可以正常读写你的飞书文档了 🎉")


if __name__ == "__main__":
    main()
