"""用 Playwright 截取 Streamlit 首页，供设计评审使用。

依赖：pip install playwright；使用本机 Edge，无需下载额外浏览器。
用法：
    python scripts/capture_homepage.py output.png [--url http://localhost:8502]
"""

from __future__ import annotations

import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path, help="截图保存路径")
    parser.add_argument("--url", default="http://localhost:8502")
    parser.add_argument("--width", type=int, default=1440)
    parser.add_argument("--height", type=int, default=960)
    parser.add_argument("--full", action="store_true", help="截整页")
    parser.add_argument("--click", default="", help="截图前点击的文本（可选）")
    args = parser.parse_args()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=EDGE,
            headless=True,
        )
        page = browser.new_page(
            viewport={"width": args.width, "height": args.height},
            device_scale_factor=1,
        )
        page.goto(args.url, wait_until="networkidle")
        page.wait_for_selector("h1", timeout=20000)
        page.wait_for_timeout(1200)
        if args.click:
            page.get_by_text(args.click, exact=True).first.click()
            page.wait_for_timeout(800)
        page.screenshot(path=str(args.output), full_page=args.full)
        browser.close()
    print(f"saved {args.output}")


if __name__ == "__main__":
    main()
