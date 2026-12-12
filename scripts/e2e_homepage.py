"""首页交互回归：示例载入、单篇降级分析、批量降级分析，并截图。

前置：Streamlit 已在 8502 端口启动。
用法：python scripts/e2e_homepage.py
"""

from __future__ import annotations

from pathlib import Path

from playwright.sync_api import sync_playwright

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
OUT = Path("artifacts/homepage-redesign")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=EDGE, headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 960})
        errors: list[str] = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto("http://localhost:8502", wait_until="networkidle")
        page.wait_for_selector("h1", timeout=20000)
        page.wait_for_timeout(800)

        # 首屏 CTA 应跳到试用区
        page.get_by_text("用示例文本试用", exact=False).first.click()
        page.wait_for_timeout(700)
        anchor_top = page.evaluate(
            "document.getElementById('try')?.getBoundingClientRect().top"
        )
        assert anchor_top is not None and anchor_top < 200, anchor_top

        # 关闭模型，走可离线验证的降级路径
        page.get_by_text("使用模型分析", exact=True).click()
        page.wait_for_timeout(900)

        # 载入示例文本
        page.get_by_text("载入示例文本", exact=True).click()
        page.wait_for_timeout(900)
        textareas = page.locator("textarea")
        assert textareas.count() >= 2
        assert textareas.nth(0).input_value().strip()
        assert textareas.nth(1).input_value().strip()

        # 单篇分析
        page.get_by_text("开始分析", exact=True).click()
        page.wait_for_timeout(1200)
        result_title = page.get_by_text("保真度评估", exact=True)
        result_title.wait_for(timeout=60000)
        result_title.scroll_into_view_if_needed()
        page.wait_for_timeout(400)
        page.screenshot(
            path=str(OUT / "after-single-result.png"), full_page=False
        )

        # 批量分析
        page.get_by_text("CSV 批量", exact=True).click()
        page.wait_for_timeout(600)
        page.locator('input[type="file"]').set_input_files("data/sample.csv")
        page.wait_for_timeout(1200)
        page.get_by_text("开始批量分析", exact=True).click()
        batch_title = page.get_by_text("统计概览", exact=True)
        batch_title.wait_for(timeout=120000)
        batch_title.scroll_into_view_if_needed()
        page.wait_for_timeout(500)
        page.screenshot(path=str(OUT / "after-batch-result.png"), full_page=False)

        assert not errors, errors
        print("e2e ok; no page errors")
        browser.close()


if __name__ == "__main__":
    main()
