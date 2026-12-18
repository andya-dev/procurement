"""
Build BUYAMIA 2-Page A4 Portrait Write-Up PDF from HTML via Playwright Chromium
and export preview PNGs for visual verification.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
import fitz
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[2]
HTML_PATH = Path(__file__).resolve().parent / "buyamia-writeup.html"
PDF_OUT = ROOT / "BUYAMIA-WriteUp.pdf"
PREVIEW_DIR = Path(__file__).resolve().parent / "previews"


async def build() -> None:
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page(viewport={"width": 794, "height": 1123})
        await page.goto(HTML_PATH.as_uri(), wait_until="networkidle")
        await page.evaluate("document.fonts.ready")
        await asyncio.sleep(0.5)

        tmp_pdf = ROOT / ".BUYAMIA-WriteUp.tmp.pdf"
        await page.pdf(
            path=str(tmp_pdf),
            width="210mm",
            height="297mm",
            print_background=True,
            prefer_css_page_size=True,
            margin={"top": "0mm", "right": "0mm", "bottom": "0mm", "left": "0mm"},
        )
        await browser.close()

    final_pdf = PDF_OUT
    try:
        tmp_pdf.replace(PDF_OUT)
    except PermissionError:
        final_pdf = ROOT / "BUYAMIA-WriteUp-updated.pdf"
        tmp_pdf.replace(final_pdf)
        print(f"WARNING: {PDF_OUT.name} is open; saved to {final_pdf.name}")

    doc = fitz.open(final_pdf)
    print(f"Built Write-Up PDF: {final_pdf} ({len(doc)} pages, {final_pdf.stat().st_size / 1024:.1f} KB)")
    assert len(doc) == 2, f"Expected strictly 2 pages per brief, got {len(doc)}!"
    for i, pg in enumerate(doc):
        pix = pg.get_pixmap(dpi=140)
        out_png = PREVIEW_DIR / f"writeup_p{i+1}.png"
        pix.save(str(out_png))
    doc.close()
    print(f"Rendered 2 preview PNGs -> {PREVIEW_DIR}")


if __name__ == "__main__":
    asyncio.run(build())
