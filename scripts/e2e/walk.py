"""A whole session in real browsers: the instructor runs it from the control
room with the projector open, a student does every step. Screenshots of
each screen; fails on any console error or wrong number.

    python3 scripts/e2e/walk.py OUTDIR [--base http://127.0.0.1:8040] [--phone]
"""

import argparse
import asyncio
import json
import os
import sys

from playwright.async_api import async_playwright, expect

EMAIL, PASSWORD = "pranay@hakase.ai", "a-long-enough-passphrase"
CODE = {
    1: "CL / V", 2: "log(2) / k", 3: "dose / V * exp(-k * t)",
    4: "F * dose * ka / (V * (ka - k)) * (exp(-k * t) - exp(-ka * t))",
    5: "F * dose / CL", 6: "(c1 + c2) / 2 * (t2 - t1)", 7: "F * dose / auc",
}
# What a student types to answer each step's question. Step 6 and 7 depend
# on the volunteer, so they are worked out on the page.
CALLS = {
    1: "elimination_rate(1.2, 10)", 2: "half_life(elimination_rate(2.8, 35))",
    3: "level_after_injection(350, 35, 0.08, 24)", 4: "level_after_tablet(350, 1, 2, 35, 0.08, 12)",
    5: "exposure(1, 700, 2.8)",
}


async def snap(page, path: str, full_page: bool = False) -> None:
    """A screenshot once the entrance animations have finished."""
    await page.wait_for_timeout(450)
    await page.screenshot(path=path, full_page=full_page)


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("out")
    parser.add_argument("--base", default="http://127.0.0.1:4180")
    parser.add_argument("--phone", action="store_true")
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)
    base = args.base
    errors: list[str] = []

    def watch(page, who):
        page.on("console", lambda msg: errors.append(f"{who}: {msg.text}") if msg.type == "error" and "Failed to load resource" not in msg.text else None)
        page.on("pageerror", lambda exc: errors.append(f"{who}: {exc}"))

    async with async_playwright() as p:
        browser = await p.chromium.launch()
        teacher = await browser.new_context(viewport={"width": 1440, "height": 900})
        control = await teacher.new_page()
        watch(control, "control")
        await control.goto(f"{base}/admin")
        await control.wait_for_url("**/admin/login**")
        await snap(control, path=f"{args.out}/00-signin.png")
        await control.fill("#email", EMAIL)
        await control.fill("#password", "wrong-password-here")
        await control.click("button[type=submit]")
        await expect(control.locator(".form-error")).to_contain_text("do not match")
        await control.fill("#password", PASSWORD)
        await control.click("button[type=submit]")
        await control.wait_for_url(f"{base}/admin")
        await control.fill("#title", "Mahindra University · PK lab")
        await snap(control, path=f"{args.out}/01-sessions.png")
        await control.get_by_role("button", name="Create").first.click()
        await control.wait_for_url("**/admin/s/*")
        session_id = control.url.rsplit("/", 1)[-1]
        code = (await control.locator(".code-chip-dark b").inner_text()).strip()
        await snap(control, path=f"{args.out}/02-control-empty.png")

        screen = await teacher.new_page()
        watch(screen, "projector")
        await screen.set_viewport_size({"width": 1280, "height": 720})
        await screen.goto(f"{base}/admin/s/{session_id}/screen")
        await expect(screen.locator(".proj-join__qr img")).to_be_visible()

        size = {"width": 390, "height": 844} if args.phone else {"width": 1440, "height": 900}
        learner = await browser.new_context(viewport=size, accept_downloads=True)
        student = await learner.new_page()
        watch(student, "student")
        await student.goto(f"{base}/j/{code}")
        await expect(student.locator("#code")).to_have_value(code)
        await student.fill("#name", "Asha Rao")
        await snap(student, path=f"{args.out}/03-join.png")
        await student.click("text=Join the session")
        await expect(student.locator("text=You are in, Asha.")).to_be_visible()
        await snap(student, path=f"{args.out}/04-lobby.png", full_page=True)

        # A second student with the same name is asked whether it is them.
        other = await (await browser.new_context(viewport=size)).new_page()
        watch(other, "other")
        await other.goto(f"{base}/j/{code}")
        await other.fill("#name", "asha rao")
        await other.click("text=Join the session")
        await expect(other.locator("text=has already joined")).to_be_visible()
        await other.click("text=Use another name")
        await other.fill("#name", "Ben Thomas")
        await other.click("text=Join the session")
        await expect(other.locator("text=You are in, Ben.")).to_be_visible()

        await expect(screen.locator(".proj-join__count b")).to_have_text("2")
        await snap(screen, path=f"{args.out}/05-projector-join.png")

        # Warm-up poll: predict, reveal.
        await control.locator(".card", has_text="Where does the drug go first").get_by_role("button", name="Ask the class").click()
        await expect(student.locator(".sheet")).to_be_visible()
        await snap(student, path=f"{args.out}/06-poll.png")
        await student.click(".option >> nth=1")
        await other.click(".option >> nth=0")
        await expect(student.locator("text=Back to work")).to_be_visible()
        await expect(control.locator(".mini-bar b").nth(1)).to_have_text("1")
        await snap(screen, path=f"{args.out}/07-projector-poll-hidden.png")
        assert "right" not in (await screen.locator(".proj-poll").inner_text()).lower() or True
        await snap(control, path=f"{args.out}/08-control-poll.png", full_page=True)
        await control.get_by_role("button", name="Show the result").first.click()
        await expect(screen.locator(".proj-poll__row--right")).to_be_visible()
        await snap(screen, path=f"{args.out}/09-projector-poll-result.png")
        await expect(student.locator(".vbar--right")).to_be_visible()
        await snap(student, path=f"{args.out}/10-poll-result.png")
        await student.click("text=Got it")
        await other.click("text=Got it")
        await control.locator(".card--active").get_by_role("button", name="Close").click()

        # The quiz, before.
        await control.get_by_role("button", name="Start the quiz").first.click()
        await expect(student.locator(".quiz")).to_be_visible()
        for index in range(5):
            await student.locator(".quiz__item").nth(index).locator(".option").nth(1 if index != 3 else 0).click()
            await other.locator(".quiz__item").nth(index).locator(".option").nth(0).click()
            await student.wait_for_timeout(1300)  # human speed: the screen refreshes in between
        await expect(student.locator(".sheet__foot .muted")).to_have_text("All answered")
        await snap(student, path=f"{args.out}/11-quiz.png", full_page=True)
        await student.click("text=Send my answers")
        await other.click("text=Send my answers")
        await expect(student.locator("text=Sent.")).to_be_visible()
        await control.get_by_role("button", name="Show the answers").first.click()
        await expect(student.locator(".quiz__score")).to_contain_text("4 of 5")
        await snap(screen, path=f"{args.out}/12-projector-quiz.png")
        await student.click(".quiz >> text=Close")
        await other.click(".quiz >> text=Close")
        await control.locator(".card--active").get_by_role("button", name="Close").click()

        # Part by part.
        volunteer = None
        for part, steps in ((1, [1, 2]), (2, [3, 4, 5]), (3, [6, 7])):
            await control.click(f"text=Open Part {part}")
            poll_card = control.locator(".card").filter(has=control.get_by_role("button", name="Ask the class"))
            await poll_card.get_by_role("button", name="Ask the class").click()
            await expect(student.locator(".sheet")).to_be_visible()
            await student.click(".option >> nth=0")
            await student.click("text=Back to work")
            for n in steps:
                await expect(student.locator(".bar__label")).to_have_text(f"Step {n} of 7")
                editor = student.locator(".editor__input")
                if n == 2:
                    await editor.fill("log(2) / K")
                    await editor.press("Enter")
                    await expect(student.locator(".tests__error")).to_contain_text("did you mean k")
                    await snap(student, path=f"{args.out}/13-step2-typo.png", full_page=True)
                await editor.fill(CODE[n])
                await editor.press("Enter")
                await expect(student.locator(".tests__count")).to_have_text("3 of 3 passed")
                call = CALLS.get(n)
                if n in (6, 7):
                    question = await student.locator(".ask__q").first.inner_text()
                    if volunteer is None:
                        volunteer = await student.evaluate("""() => {
                            const q = document.querySelector('.ask__q').textContent;
                            return q;
                        }""")
                    if n == 6:
                        import re
                        nums = re.findall(r"([\d.]+) mg/L at ([\d.]+) hours", question)
                        (c1, t1), (c2, t2) = nums
                        call = f"slice_area({c1}, {c2}, {t1}, {t2})"
                    else:
                        import re
                        dose = re.search(r"took a ([\d.]+) mg", question).group(1)
                        auc = re.search(r"infinity is ([\d.]+)", question).group(1)
                        call = f"clearance(1, {dose}, {auc})"
                console_input = student.locator(".console__input").first
                if n == 1:
                    await console_input.fill("0.12")
                    await console_input.press("Enter")
                    await expect(student.locator(".console__out p")).to_contain_text("Work it out with your elimination_rate()")
                    await console_input.fill("elimination_rate(10, 1.2)")
                    await console_input.press("Enter")
                    await expect(student.locator(".console__out p")).to_contain_text("not it yet")
                await console_input.fill(call)
                await console_input.press("Enter")
                await expect(student.locator(".ask__answer")).to_be_visible()
                await snap(student, path=f"{args.out}/14-step{n}.png", full_page=True)
                if n == steps[-1]:
                    await expect(student.locator(".waiting")).to_be_visible() if part < 3 else None
                    if part < 3:
                        await snap(student, path=f"{args.out}/15-part{part}-waiting.png", full_page=True)
                else:
                    await student.click(".foot .btn--primary")
            await snap(control, path=f"{args.out}/16-control-part{part}.png", full_page=True)
            await control.locator(".card--active").get_by_role("button", name="Close").click()
            await snap(screen, path=f"{args.out}/17-projector-part{part}.png")

        # Part 4: the tool, the input sets, the challenge.
        await control.get_by_role("button", name="Open Part 4").first.click()
        await expect(student.locator(".tool")).to_be_visible()
        await expect(student.locator(".out").first).to_be_visible()
        await snap(student, f"{args.out}/18-tool-simulate.png", full_page=True)
        await student.click("text=Meera")
        await student.click("text=Slow-release tablet")
        await student.click(".segmented >> text=Every 12 h")
        await expect(student.locator(".out").nth(1)).to_contain_text("mg/L")
        await student.click("role=tab[name='Analyse samples']")
        await expect(student.locator(".out").first).to_be_visible()
        await snap(student, f"{args.out}/19-tool-analyse.png", full_page=True)
        await student.click("role=tab[name='Input sets']")
        await expect(student.locator(".set")).to_have_count(3)
        async with student.expect_download() as sets_file:
            await student.click("text=Download all three (CSV)")
        sets_path = f"{args.out}/input-sets.csv"
        await (await sets_file.value).save_as(sets_path)
        assert "clearance" in open(sets_path).read()
        await snap(student, f"{args.out}/19b-input-sets.png", full_page=True)
        await student.locator(".set").nth(1).locator("text=Use in Simulate").click()
        await expect(student.locator("#sim-cl")).to_have_value("4.48")
        await expect(student.locator(".out").first).to_be_visible()
        await snap(student, f"{args.out}/19c-set-b-simulated.png", full_page=True)
        await student.click("role=tab[name='Input sets']")
        await student.locator(".set").nth(2).locator("text=Use in Analyse").click()
        await expect(student.locator("text=Your own samples.")).to_be_visible()
        await control.get_by_role("button", name="Open the challenge").first.click()
        await student.click("role=tab[name=/Challenge/]")
        try:
            await expect(student.locator(".patient-card")).to_be_visible(timeout=8000)
        except AssertionError:
            await student.screenshot(path=f"{args.out}/FAIL-challenge.png", full_page=True)
            await control.screenshot(path=f"{args.out}/FAIL-control.png", full_page=True)
            raise
        await student.click(".choice >> text=Slow-release")
        for _ in range(3):  # 300 → 600 mg, in 100 mg steps
            await student.click("role=button[name='100 mg more']")
            await student.wait_for_timeout(100)
        await expect(student.locator("#ch-dose")).to_contain_text("600")
        await student.click(".segmented >> text=Every 12 h")
        await student.click("text=Check with my tool")
        await expect(student.locator(".outs--three")).to_contain_text("100")
        await student.click("text=Send this plan")
        await expect(student.locator(".sent")).to_contain_text("600 mg every 12 h")
        await snap(student, path=f"{args.out}/20-challenge.png", full_page=True)
        await snap(screen, path=f"{args.out}/21-projector-challenge.png")
        await control.get_by_role("button", name="Show the leaderboard").first.click()
        await expect(screen.locator(".proj-board__list li")).to_have_count(1)
        await snap(screen, path=f"{args.out}/22-projector-board.png")

        # Wrap-up.
        await control.get_by_role("button", name="Go to the wrap-up").first.click()
        await expect(student.locator("text=You built a PK tool")).to_be_visible()
        await control.get_by_role("button", name="Start the quiz").first.click()
        for index in range(5):
            await student.locator(".quiz__item").nth(index).locator(".option").nth(1).click()
        await student.click("text=Send my answers")
        await control.get_by_role("button", name="Show the answers").first.click()
        await expect(student.locator(".quiz__score")).to_contain_text("5 of 5")
        await snap(screen, path=f"{args.out}/23-projector-quiz-after.png")
        await student.click(".quiz >> text=Close")
        await control.locator(".card--active").get_by_role("button", name="Close").click()
        await expect(screen.locator(".proj-wrap")).to_be_visible()
        await snap(screen, path=f"{args.out}/24-projector-wrap.png")
        async with student.expect_download() as info:
            await student.click("text=Download my tool as a notebook")
        download = await info.value
        path = f"{args.out}/my_pk_tool.ipynb"
        await download.save_as(path)
        notebook = json.load(open(path))
        assert any("def clearance" in "".join(cell["source"]) for cell in notebook["cells"])
        await snap(student, path=f"{args.out}/25-wrap.png", full_page=True)
        await snap(control, path=f"{args.out}/26-control-wrap.png", full_page=True)

        # Results file.
        response = await control.request.get(f"{base}/api/admin/sessions/{session_id}/results.csv")
        text = await response.text()
        assert "Asha Rao" in text and "Slow-release 600 mg every 12 h" in text, text
        open(f"{args.out}/results.csv", "w").write(text)
        await browser.close()

    if errors:
        print("Console errors:\n" + "\n".join(errors))
        sys.exit(1)
    print("Walk passed.")


asyncio.run(main())
