"""A whole session with a real class: 38 students working through the API at
different speeds (some fast, some stuck, some behind), plus one student, the
control room and the projector in real browsers. Screenshots of what the
room and the instructor see at every stage.

    python3 scripts/e2e/full_class.py OUTDIR [--base http://127.0.0.1:4180]
"""

import argparse
import asyncio
import random
import re
import sys

import httpx
from playwright.async_api import async_playwright, expect

EMAIL, PASSWORD = "pranay@hakase.ai", "a-long-enough-passphrase"
NAMES = ["Aarav Shah", "Aditi Kulkarni", "Ananya Rao", "Arjun Patel", "Ayaan Mehta", "Diya Nair", "Farhan Ali", "Gauri Tiwari",
         "Ishaan Verma", "Jiya Desai", "Kabir Joshi", "Karthik Bhat", "Kavya Lal", "Krish Gupta", "Meera Sinha", "Mihir Chandra",
         "Myra Hegde", "Neha Wagh", "Nikhil Oberoi", "Pooja Yadav", "Pranav Eswar", "Riya Fernandes", "Rohan Menon", "Saanvi Qureshi",
         "Sahil Zaveri", "Sara Iyer", "Shreya Unni", "Siddharth Xavier", "Sneha Agarwal", "Tanvi Bose", "Varun Chopra", "Vedant Dutta",
         "Vihaan Edwin", "Yash Fadnis", "Zara Ghosh", "Om Kapoor", "Isha Pillai", "Dev Malhotra"]
CODE = ["CL / V", "log(2) / k", "dose / V * exp(-k * t)", "F * dose * ka / (V * (ka - k)) * (exp(-k * t) - exp(-ka * t))",
        "F * dose / CL", "(c1 + c2) / 2 * (t2 - t1)", "F * dose / auc"]
CALLS = {1: "elimination_rate(1.2, 10)", 2: "half_life(elimination_rate(2.8, 35))", 3: "level_after_injection(350, 35, 0.08, 24)",
         4: "level_after_tablet(350, 1, 2, 35, 0.08, 12)", 5: "exposure(1, 700, 2.8)"}


def call_for(n: int, question: str) -> str:
    if n in CALLS:
        return CALLS[n]
    if n == 6:
        (c1, t1), (c2, t2) = re.findall(r"([\d.]+) mg/L at ([\d.]+) hours", question)
        return f"slice_area({c1}, {c2}, {t1}, {t2})"
    dose = re.search(r"took a ([\d.]+) mg", question).group(1)
    auc = re.search(r"infinity is ([\d.]+)", question).group(1)
    return f"clearance(1, {dose}, {auc})"


class Bot:
    def __init__(self, client: httpx.AsyncClient, token: str, speed: float):
        self.client, self.speed = client, speed
        self.headers = {"x-student": token}
        self.step = 1
        self.questions: dict[int, str] = {}

    async def get(self, path):
        return (await self.client.get(path, headers=self.headers)).json()

    async def post(self, path, body):
        return await self.client.post(path, json=body, headers=self.headers)

    async def work_until(self, last_step: int) -> None:
        """Do steps up to last_step, if this student is quick enough this time."""
        if not self.questions:
            course = await self.get("/api/me/course")
            self.questions = {s["n"]: s["question"]["ask"] for s in course["steps"]}
        while self.step <= last_step and random.random() < self.speed:
            if random.random() < 0.3:
                await self.post("/api/me/run", {"step": self.step, "code": "CL * V"})
            await self.post("/api/me/run", {"step": self.step, "code": CODE[self.step - 1]})
            answer = (await self.post("/api/me/ask", {"question": f"q{self.step}", "line": call_for(self.step, self.questions[self.step])})).json()
            if answer["answer"]["right"]:
                self.step += 1


async def snap(page, path):
    await page.wait_for_timeout(2600)  # a poll cycle, then the animations
    await page.screenshot(path=path)


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("out")
    parser.add_argument("--base", default="http://127.0.0.1:4180")
    args = parser.parse_args()
    base, out = args.base, args.out
    random.seed(7)
    errors: list[str] = []

    async with async_playwright() as p, httpx.AsyncClient(base_url=base, timeout=20) as client:
        browser = await p.chromium.launch()
        teacher = await browser.new_context(viewport={"width": 1440, "height": 900})
        control = await teacher.new_page()
        control.on("pageerror", lambda exc: errors.append(f"control: {exc}"))
        await control.goto(f"{base}/admin/login")
        await control.fill("#email", EMAIL)
        await control.fill("#password", PASSWORD)
        await control.click("button[type=submit]")
        await control.wait_for_url(f"{base}/admin")
        await control.fill("#title", "Mahindra University · PK lab · 18 Dec")
        await control.click("text=Create")
        await control.wait_for_url("**/admin/s/*")
        sid = control.url.rsplit("/", 1)[-1]
        code = (await control.locator(".code-chip-dark b").inner_text()).strip()
        screen = await teacher.new_page()
        screen.on("pageerror", lambda exc: errors.append(f"projector: {exc}"))
        await screen.set_viewport_size({"width": 1280, "height": 720})
        await screen.goto(f"{base}/admin/s/{sid}/screen")

        async def act(path: str, body: dict, method: str = "POST") -> None:
            response = await control.request.fetch(f"{base}/api/admin/sessions/{sid}{path}", method=method, data=body)
            assert response.ok, await response.text()

        # The class arrives.
        bots: list[Bot] = []
        for index, name in enumerate(NAMES):
            joined = (await client.post("/api/join", json={"code": code, "name": name})).json()
            bots.append(Bot(client, joined["token"], speed=random.choice([0.95, 0.9, 0.8, 0.6, 0.4])))
            if index == 20:
                await snap(screen, f"{out}/01-projector-joining.png")
        student_ctx = await browser.new_context(viewport={"width": 1440, "height": 900})
        student = await student_ctx.new_page()
        student.on("pageerror", lambda exc: errors.append(f"student: {exc}"))
        await student.goto(f"{base}/j/{code}")
        await student.fill("#name", "Asha Rao")
        await student.click("text=Join the session")
        await expect(student.locator("text=You are in, Asha.")).to_be_visible()
        token = await student.evaluate("JSON.parse(localStorage.getItem('hw:student')).token")
        me = Bot(client, token, speed=1.0)
        await snap(screen, f"{out}/02-projector-lobby-39.png")
        await snap(control, f"{out}/03-control-lobby.png")

        # Warm-up poll.
        await act("/poll", {"poll": "p0"})
        for bot in bots:
            if random.random() < 0.92:
                await bot.post("/api/me/vote", {"poll": "p0", "choice": random.choices([0, 1, 2], [5, 8, 3])[0]})
        await student.click(".option >> nth=1")
        await snap(control, f"{out}/04-control-poll.png")
        await snap(screen, f"{out}/05-projector-poll-waiting.png")
        await act("/poll/reveal", {"revealed": True})
        await snap(screen, f"{out}/06-projector-poll-result.png")
        await snap(student, f"{out}/07-student-poll-result.png")
        await act("/poll", {"poll": None})

        # The quiz, before.
        await act("/quiz", {"run": "before"})
        for bot in bots:
            await bot.post("/api/me/quiz", {"run": "before", "answers": [random.choices([1, 0, 2, 3], [4, 3, 2, 1])[0] for _ in range(5)]})
        await act("/quiz/reveal", {"revealed": True})
        await snap(screen, f"{out}/08-projector-quiz-before.png")
        await act("/quiz", {"run": None})

        # Parts 1 to 3, with polls, stragglers and students asking for help.
        polls = {1: "p1", 2: "p2", 3: "p3"}
        for part, last in ((1, 2), (2, 5), (3, 7)):
            await act("/part", {"part": part})
            await act("/poll", {"poll": polls[part]})
            for bot in bots:
                if random.random() < 0.9:
                    await bot.post("/api/me/vote", {"poll": polls[part], "choice": random.choices([0, 1, 2], [3, 6, 2])[0]})
            await act("/poll/reveal", {"revealed": True})
            if part == 1:
                await snap(screen, f"{out}/09-projector-poll-part1.png")
            await act("/poll", {"poll": None})
            for bot in bots:
                await bot.work_until(last)
            await me.work_until(last)
            for bot in random.sample(bots, 3):
                await bot.post("/api/me/stuck", {"stuck": True})
            await snap(control, f"{out}/1{part}-control-part{part}.png")
            await snap(screen, f"{out}/1{part}-projector-part{part}.png")
            for bot in bots:  # most catch up before the next part
                await bot.work_until(last)
        await client.put("/api/me/screen", json={"screen": 7}, headers=me.headers)
        await student.reload()
        await expect(student.locator(".ask__answer")).to_be_visible(timeout=10000)
        await snap(student, f"{out}/14-student-step7.png")

        # Part 4: the tool and the challenge.
        for bot in bots:
            bot.speed = 1.0
            await bot.work_until(7)
        await act("/part", {"part": 4})
        await act("/challenge", {"open": True})
        plans = [("slow", 600, 12), ("slow", 500, 12), ("slow", 400, 8), ("quick", 300, 6), ("quick", 500, 12), ("slow", 700, 12),
                 ("quick", 400, 8), ("slow", 900, 24), ("quick", 200, 6), ("slow", 300, 8)]
        for bot in bots:
            kind, dose, every = random.choice(plans)
            await bot.post("/api/me/challenge/check", {"kind": kind, "dose": dose, "every": every})
            await bot.post("/api/me/challenge", {"kind": kind, "dose": dose, "every": every})
        await snap(screen, f"{out}/15-projector-challenge.png")
        await expect(student.locator(".tool")).to_be_visible(timeout=15000)
        await student.click("role=tab[name=/Challenge/]")
        await student.click(".choice >> text=Slow-release")
        for _ in range(3):
            await student.click("role=button[name='100 mg more']")
        await student.click(".segmented >> text=Every 12 h")
        await student.click("text=Check with my tool")
        await expect(student.locator(".outs--three")).to_be_visible()
        await student.click("text=Send this plan")
        await expect(student.locator(".sent")).to_be_visible()
        await act("/challenge", {"revealed": True})
        await snap(screen, f"{out}/16-projector-leaderboard.png")
        await snap(student, f"{out}/17-student-leaderboard.png")
        await snap(control, f"{out}/18-control-part4.png")

        # Wrap-up.
        await act("/part", {"part": 5})
        await act("/quiz", {"run": "after"})
        for bot in bots:
            await bot.post("/api/me/quiz", {"run": "after", "answers": [random.choices([1, 0, 2, 3], [9, 1, 1, 1])[0] for _ in range(5)]})
        await act("/quiz/reveal", {"revealed": True})
        await snap(screen, f"{out}/19-projector-quiz-after.png")
        await act("/quiz", {"run": None})
        await snap(screen, f"{out}/20-projector-wrap.png")
        await snap(control, f"{out}/21-control-wrap.png")
        student_wrap = await student.locator(".quiz").count()
        if student_wrap:
            await student.click(".quiz >> text=Close")
        await snap(student, f"{out}/22-student-wrap.png")
        await browser.close()
    if errors:
        print("\n".join(errors))
        sys.exit(1)
    print("Full class passed.")


asyncio.run(main())
