"""使用 Playwright 抓取动态网页内容."""

import asyncio
import sys

async def fetch(url: str) -> str:
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(url, wait_until="networkidle", timeout=30000)
        # 额外等待确保动态内容加载完成
        await page.wait_for_timeout(3000)
        html = await page.content()
        await browser.close()
        return html

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python fetch_page.py <url>", file=sys.stderr)
        sys.exit(1)
    
    url = sys.argv[1]
    html = asyncio.run(fetch(url))
    # 输出到 stdout
    sys.stdout.write(html)
