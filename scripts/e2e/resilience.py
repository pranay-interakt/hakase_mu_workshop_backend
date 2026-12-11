"""What happens when things go wrong: a student reloads, moves to another
laptop, and the server goes down mid-step and comes back.

    python3 scripts/e2e/resilience.py OUTDIR --restart "command that restarts the server"
"""

import argparse
import asyncio
import json
import subprocess
import sys
import urllib.request

from playwright.async_api import async_playwright, expect

EMAIL, PASSWORD = "pranay@hakase.ai", "a-long-enough-passphrase"


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("out")
    parser.add_argument("--base", default="http://127.0.0.1:4180")
    parser.add_argument("--stop", required=True)
    parser.add_argument("--start", required=True)
    args = parser.parse_args()
    base = args.base
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        teacher = await (await browser.new_context()).new_page()
        await teacher.goto(f"{base}/admin/login")
        await teacher.fill("#email", EMAIL)
        await teacher.fill("#password", PASSWORD)
        await teacher.click("button[type=submit]")
        await teacher.wait_for_url(f"{base}/admin")
        await teacher.fill("#title", "Resilience test")
        await teacher.click("text=Create")
        await teacher.wait_for_url("**/admin/s/*")
        sid = teacher.url.rsplit("/", 1)[-1]
        code = (await teacher.locator(".code-chip-dark b").inner_text()).strip()
        await teacher.click("text=Open Part 1")

        laptop = await browser.new_context(viewport={"width": 1280, "height": 800})
        page = await laptop.new_page()
        await page.goto(f"{base}/j/{code}")
        await page.fill("#name", "Ravi Kumar")
        await page.click("text=Join the session")
        await page.locator(".editor__input").fill("CL / V")
        await page.locator(".editor__input").press("Enter")
        await page.locator(".console__input").first.fill("elimination_rate(1.2, 10)")
        await page.locator(".console__input").first.press("Enter")
        await expect(page.locator(".ask__answer")).to_be_visible()
        await page.wait_for_timeout(2000)  # the save goes a moment after the last change

        # 1. Reload: same place, same work.
        await page.reload()
        await expect(page.locator(".ask__answer")).to_be_visible()
        print("PASS  reload keeps the work")

        # 2. Another laptop, same name: carries on from the server's copy.
        other = await (await browser.new_context(viewport={"width": 1280, "height": 800})).new_page()
        await other.goto(f"{base}/j/{code}")
        await other.fill("#name", "ravi kumar")
        await other.click("text=Join the session")
        await other.click("text=Yes, that is me")
        await expect(other.locator(".editor__input")).to_have_value("CL / V")
        await expect(other.locator(".ask__answer")).to_be_visible()
        print("PASS  another laptop picks up the work")
        await expect(page.locator("text=You are signed out here")).to_be_visible(timeout=10000)
        print("PASS  the first laptop is signed out (one device per student)")

        # 3. The API goes down mid-step: typing is kept, Run says what happened,
        #    and everything goes through once it is back.
        subprocess.run(args.stop, shell=True, check=False)
        await other.click(".foot .btn--primary")
        await other.locator(".editor__input").fill("log(2) / k")
        await other.locator(".editor__input").press("Enter")
        await expect(other.locator(".form-error")).to_contain_text("Cannot reach the workshop", timeout=15000)
        await expect(other.locator(".pill--warn").first).to_be_visible(timeout=20000)
        await other.screenshot(path=f"{args.out}/offline.png")
        await other.reload()  # even a reload keeps what was typed
        await expect(other.locator(".page-loading, .editor__input").first).to_be_visible()
        print("PASS  with the API down, Run says so and the page says it is reconnecting")
        subprocess.Popen(args.start, shell=True)
        await expect(other.locator(".editor__input")).to_have_value("log(2) / k", timeout=30000)
        await other.locator(".editor__input").press("Enter")
        await expect(other.locator(".tests__count")).to_have_text("3 of 3 passed", timeout=15000)
        token = await other.evaluate("JSON.parse(localStorage.getItem('hw:student')).token")
        request = urllib.request.Request(f"{base}/api/me/work", headers={"x-student": token})
        saved = json.loads(urllib.request.urlopen(request).read())
        assert saved["work"]["code"].get("half_life") == "log(2) / k", saved
        print("PASS  the line typed while the API was down was kept, ran and was saved once it was back")
        await browser.close()


asyncio.run(main())
sys.exit(0)
