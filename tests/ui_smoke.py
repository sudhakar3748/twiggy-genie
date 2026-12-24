"""Optional Playwright smoke test for real browser UI; needs installed Chromium."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright
base=os.getenv("TEST_BASE","http://127.0.0.1:8000")
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH","/usr/bin/chromium"),headless=True,args=["--no-sandbox"])
    page=browser.new_page(viewport={"width":1440,"height":900})
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.goto(base)
    page.locator("#accountDialog").wait_for(state="visible")
    page.locator("#allergenList input[value=peanut]").check()
    page.locator("#city").select_option("Bengaluru")
    page.locator("#authSubmit").click()
    page.locator("#accountDialog").wait_for(state="hidden")
    page.screenshot(path="/tmp/twiggy_welcome.png")
    page.locator('[data-prompt]').first.click()
    page.get_by_text("Confirm order",exact=True).wait_for(timeout=30000)
    assert page.locator("#total").inner_text()!="₹0"
    page.screenshot(path="/tmp/twiggy_preview.png")
    page.locator("#checkout").click()
    page.locator("#orderTracking").wait_for(state="visible",timeout=30000)
    assert "TG-" in page.locator("#orderTracking").inner_text()
    page.screenshot(path="/tmp/twiggy_order.png")
    assert not errors,errors
    browser.close()
print("Browser smoke test passed: demo login, chat, preview, confirm and tracking.")
