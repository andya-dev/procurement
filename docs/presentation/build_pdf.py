"""
Build BUYAMIA A4 Landscape Presentation PDF from HTML + Tailwind + Chart.js
and export preview PNGs for visual QA!
"""

from __future__ import annotations

import asyncio
from pathlib import Path
import fitz
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[2]
HTML_PATH = Path(__file__).resolve().parent / "buyamia-deck.html"
PDF_OUT = ROOT / "BUYAMIA-Technical-Presentation.pdf"
PREVIEW_DIR = Path(__file__).resolve().parent / "previews"


async def build() -> None:
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page(viewport={"width": 1123, "height": 794})
        await page.goto(HTML_PATH.as_uri(), wait_until="networkidle")
        await page.wait_for_function("window.__CHARTS_READY__ === true", timeout=15000)
        await page.evaluate("document.fonts.ready")
        await asyncio.sleep(0.8)

        tmp_pdf = ROOT / ".BUYAMIA-Technical-Presentation.tmp.pdf"
        await page.pdf(
            path=str(tmp_pdf),
            width="297mm",
            height="210mm",
            print_background=True,
            prefer_css_page_size=True,
            margin={"top": "0mm", "right": "0mm", "bottom": "0mm", "left": "0mm"},
        )
        await browser.close()

    final_pdf = PDF_OUT
    try:
        tmp_pdf.replace(PDF_OUT)
    except PermissionError:
        final_pdf = ROOT / "BUYAMIA-Technical-Presentation-updated.pdf"
        tmp_pdf.replace(final_pdf)
        print(f"WARNING: {PDF_OUT.name} is open in a viewer; saved updated deck to {final_pdf.name} instead.")

    doc = fitz.open(final_pdf)
    print(f"Built PDF: {final_pdf} ({len(doc)} pages, {final_pdf.stat().st_size / 1024:.1f} KB)")
    for i, page in enumerate(doc):
        pix = page.get_pixmap(dpi=130)
        out_png = PREVIEW_DIR / f"slide_{i+1:02d}.png"
        pix.save(str(out_png))
    doc.close()
    print(f"Rendered {i+1} preview PNGs -> {PREVIEW_DIR}")


if __name__ == "__main__":
    asyncio.run(build())
