"""Rasterize official SysForge SVG logo to PNG (Playwright Chromium)."""
from pathlib import Path

from playwright.sync_api import sync_playwright

here = Path(__file__).resolve().parent
svg = (here / "sysforge-logo.svg").read_text(encoding="utf-8")
# Dark navy plate matching slide chrome so light wordmark reads correctly
html = f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<style>
  html,body {{ margin:0; background:#081024; }}
  .wrap {{ display:flex; align-items:center; justify-content:flex-start;
           padding:18px 28px; width:620px; height:140px; box-sizing:border-box; }}
  svg {{ width:520px; height:auto; display:block; }}
</style></head><body><div class="wrap">{svg}</div></body></html>"""
out = here / "sysforge-logo.png"
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 620, "height": 140}, device_scale_factor=2)
    page.set_content(html, wait_until="load")
    page.locator(".wrap").screenshot(path=str(out), type="png")
    browser.close()
print("wrote", out, out.stat().st_size)
