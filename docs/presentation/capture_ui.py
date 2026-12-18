"""Capture 2x Retina screenshots of the Qlola-inspired Buyamia Procurement OS (:8010)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from playwright.async_api import async_playwright

OUT_DIR = Path(__file__).resolve().parent / "assets"


async def capture() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page(viewport={"width": 1360, "height": 860}, device_scale_factor=2)

        # 1. Home Dashboard
        await page.goto("http://127.0.0.1:8010/", wait_until="networkidle")
        await page.evaluate("document.fonts.ready")
        await page.wait_for_selector("text=Welcome back", timeout=15000)
        await asyncio.sleep(0.35)
        await page.screenshot(path=str(OUT_DIR / "qlola_home.png"))
        print("Captured qlola_home.png")

        # 2. Buying List
        await page.goto("http://127.0.0.1:8010/buying", wait_until="networkidle")
        await page.wait_for_selector("text=My Purchase Requests", timeout=15000)
        await asyncio.sleep(0.35)
        await page.screenshot(path=str(OUT_DIR / "qlola_offeree_list.png"))
        print("Captured qlola_offeree_list.png")

        # 3. Buying Detail (Live Like-for-Like Comparison)
        await page.goto("http://127.0.0.1:8010/buying/RFQ-BALI-2041", wait_until="networkidle")
        await page.wait_for_selector("text=Estimated savings", timeout=20000)
        await asyncio.sleep(0.4)
        await page.screenshot(path=str(OUT_DIR / "ui_buyer_live.png"))
        print("Captured ui_buyer_live.png")

        # 4. Selling Hub (My Products + Open Buyer Requests)
        await page.goto("http://127.0.0.1:8010/selling", wait_until="networkidle")
        await page.wait_for_selector("text=Selling Hub", timeout=15000)
        await asyncio.sleep(0.35)
        await page.screenshot(path=str(OUT_DIR / "qlola_supplier_list.png"))
        print("Captured qlola_supplier_list.png")

        # 5. Send / Revise Quote Detail (Catalog-Bound + Commercial Terms + Pre-Check)
        await page.goto("http://127.0.0.1:8010/selling/RFQ-ULW-3012", wait_until="domcontentloaded")
        await page.wait_for_selector("button:has-text('Check Buyer Preview')", timeout=15000)
        await page.get_by_role("button", name="Check Buyer Preview").click()
        await page.wait_for_selector("text=How the buyer sees this", timeout=20000)
        await asyncio.sleep(0.4)
        await page.screenshot(path=str(OUT_DIR / "ui_seller_live.png"))
        print("Captured ui_seller_live.png")

        # 6. Settings (AI Model Registry + Runtime Engine)
        await page.goto("http://127.0.0.1:8010/settings", wait_until="networkidle")
        await page.wait_for_selector("text=Language Model Provider", timeout=15000)
        await asyncio.sleep(0.35)
        await page.screenshot(path=str(OUT_DIR / "qlola_settings.png"))
        print("Captured qlola_settings.png")

        # 7. Profile (Multi-Company Roles & Teammates)
        await page.goto("http://127.0.0.1:8010/profile", wait_until="networkidle")
        await page.wait_for_selector("text=Business Capabilities", timeout=15000)
        await asyncio.sleep(0.35)
        await page.screenshot(path=str(OUT_DIR / "qlola_profile.png"))
        print("Captured qlola_profile.png")

        await browser.close()


if __name__ == "__main__":
    asyncio.run(capture())
