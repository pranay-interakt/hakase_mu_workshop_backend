"""A class of N students on one server for a whole compressed session: every
student asks for the live state every two seconds, saves work, votes, takes
the quiz and sends a challenge plan, while the control room and the
projector ask every two seconds too. Reports latency and errors.

    .venv/bin/python scripts/load/class.py --students 40 --seconds 90 [--base http://127.0.0.1:8040]
"""

import argparse
import asyncio
import json
import random
import re
import statistics
import time

import httpx

EMAIL, PASSWORD = "pranay@hakase.ai", "a-long-enough-passphrase"


class Stats:
    def __init__(self) -> None:
        self.times: dict[str, list[float]] = {}
        self.errors: list[str] = []

    async def call(self, client: httpx.AsyncClient, kind: str, method: str, url: str, **kwargs) -> httpx.Response | None:
        start = time.perf_counter()
        try:
            response = await client.request(method, url, **kwargs)
        except Exception as error:  # noqa: BLE001
            self.errors.append(f"{kind}: {type(error).__name__} {error}")
            return None
        self.times.setdefault(kind, []).append((time.perf_counter() - start) * 1000)
        if response.status_code >= 400 and not (kind in ("vote", "quiz", "plan") and response.status_code == 409):
            self.errors.append(f"{kind}: {response.status_code} {response.text[:120]}")
        return response


CODE = ["CL / V", "log(2) / k", "dose / V * exp(-k * t)",
        "F * dose * ka / (V * (ka - k)) * (exp(-k * t) - exp(-ka * t))", "F * dose / CL",
        "(c1 + c2) / 2 * (t2 - t1)", "F * dose / auc"]
CALLS = {1: "elimination_rate(1.2, 10)", 2: "half_life(elimination_rate(2.8, 35))",
         3: "level_after_injection(350, 35, 0.08, 24)", 4: "level_after_tablet(350, 1, 2, 35, 0.08, 12)",
         5: "exposure(1, 700, 2.8)"}


def call_for(n: int, question: str) -> str:
    """Steps 6 and 7 use the student's own volunteer, read off the question."""
    if n in CALLS:
        return CALLS[n]
    if n == 6:
        (c1, t1), (c2, t2) = re.findall(r"([\d.]+) mg/L at ([\d.]+) hours", question)
        return f"slice_area({c1}, {c2}, {t1}, {t2})"
    dose = re.search(r"took a ([\d.]+) mg", question).group(1)
    auc = re.search(r"infinity is ([\d.]+)", question).group(1)
    return f"clearance(1, {dose}, {auc})"


async def student(base: str, code: str, n: int, until: float, stats: Stats) -> None:
    async with httpx.AsyncClient(base_url=base, timeout=15) as client:
        await stats.call(client, "join-check", "GET", f"/api/join/{code}")
        joined = await stats.call(client, "join", "POST", "/api/join", json={"code": code, "name": f"Student {n:03d}"})
        if joined is None or joined.status_code != 201:
            return
        client.headers["x-student"] = joined.json()["token"]
        course = await stats.call(client, "course", "GET", "/api/me/course")
        questions = {s["n"]: s["question"]["ask"] for s in course.json()["steps"]} if course is not None else {}
        work = await stats.call(client, "work", "GET", "/api/me/work")
        reachable = work.json()["status"]["reachable"] if work is not None else []
        step, voted, quizzed, planned, last_action = 1, set(), set(), False, 0.0
        while time.time() < until:
            me = await stats.call(client, "me", "GET", "/api/me")
            if me is not None and me.status_code == 200:
                state = me.json()
                poll = state["poll"]
                if poll and not poll["revealed"] and poll["id"] not in voted and random.random() < 0.5:
                    await stats.call(client, "vote", "POST", "/api/me/vote", json={"poll": poll["id"], "choice": random.randrange(len(poll["options"]))})
                    voted.add(poll["id"])
                quiz = state["quiz"]
                if quiz and not quiz["revealed"] and not quiz["mine"] and quiz["run"] not in quizzed and random.random() < 0.3:
                    await stats.call(client, "quiz", "POST", "/api/me/quiz", json={"run": quiz["run"], "answers": [random.randrange(4) for _ in range(5)]})
                    quizzed.add(quiz["run"])
                if state["challenge"]["open"] and not planned and random.random() < 0.3:
                    await stats.call(client, "plan-check", "POST", "/api/me/challenge/check", json={"kind": "slow", "dose": 600, "every": 12})
                    await stats.call(client, "plan-send", "POST", "/api/me/challenge", json={"kind": random.choice(["quick", "slow"]),
                                                                                           "dose": random.choice(range(100, 1501, 100)), "every": random.choice([6, 8, 12, 24])})
                    planned = True
                if random.random() < 0.03:
                    await stats.call(client, "stuck", "POST", "/api/me/stuck", json={"stuck": random.random() < 0.5})
            # Every few seconds a student does something: types, runs the tests, answers, or uses the tool.
            if time.time() - last_action > random.uniform(4, 8):
                last_action = time.time()
                if step <= 7 and step in reachable:
                    await stats.call(client, "code", "PUT", "/api/me/code", json={"step": step, "code": CODE[step - 1][:5]})
                    if random.random() < 0.3:  # a wrong run first, now and then
                        await stats.call(client, "run", "POST", "/api/me/run", json={"step": step, "code": "CL * V"})
                    await stats.call(client, "run", "POST", "/api/me/run", json={"step": step, "code": CODE[step - 1]})
                    answer = await stats.call(client, "ask", "POST", "/api/me/ask", json={"question": f"q{step}", "line": call_for(step, questions.get(step, ""))})
                    if answer is not None and answer.status_code == 200:
                        reachable = answer.json()["status"]["reachable"]
                        if answer.json()["answer"]["right"]:
                            step += 1
                elif step > 7 and 8 in reachable:
                    sim = {"patient": "custom", "CL": round(random.uniform(1, 6), 2), "V": 35, "F": 1, "ka": 2, "route": "tablet",
                           "dose": 300, "every": random.choice([6, 8, 12]), "days": 3}
                    await stats.call(client, "simulate", "POST", "/api/me/tool/simulate", json={"sim": sim})
                    await stats.call(client, "analyse", "POST", "/api/me/tool/analyse", json={"analyse": {}})
                else:
                    work = await stats.call(client, "work", "GET", "/api/me/work")
                    if work is not None and work.status_code == 200:
                        reachable = work.json()["status"]["reachable"]
            await asyncio.sleep(2 * random.uniform(0.9, 1.1))


async def instructor(base: str, session_id: int, cookies, until: float, stats: Stats, seconds: float) -> None:
    async with httpx.AsyncClient(base_url=base, timeout=15, cookies=cookies) as client:
        script = [
            (0.05, "/poll", {"poll": "p0"}), (0.12, "/poll/reveal", {"revealed": True}), (0.15, "/poll", {"poll": None}),
            (0.18, "/quiz", {"run": "before"}), (0.28, "/quiz/reveal", {"revealed": True}), (0.3, "/quiz", {"run": None}),
            (0.32, "/part", {"part": 1}), (0.34, "/poll", {"poll": "p1"}), (0.42, "/poll/reveal", {"revealed": True}),
            (0.46, "/part", {"part": 2}), (0.55, "/part", {"part": 3}), (0.64, "/part", {"part": 4}),
            (0.66, "/challenge", {"open": True}), (0.82, "/challenge", {"revealed": True}), (0.86, "/part", {"part": 5}),
            (0.88, "/quiz", {"run": "after"}), (0.97, "/quiz/reveal", {"revealed": True}),
        ]
        started = time.time()
        index = 0

        async def watcher(kind: str) -> None:
            while time.time() < until:
                await stats.call(client, kind, "GET", f"/api/admin/sessions/{session_id}/live")
                await asyncio.sleep(2)

        watchers = [asyncio.create_task(watcher("live-control")), asyncio.create_task(watcher("live-projector"))]
        while time.time() < until:
            while index < len(script) and time.time() - started >= script[index][0] * seconds:
                _, path, body = script[index]
                await stats.call(client, "instructor", "POST", f"/api/admin/sessions/{session_id}{path}", json=body)
                index += 1
            await asyncio.sleep(0.5)
        await asyncio.gather(*watchers)
        csv = await stats.call(client, "results", "GET", f"/api/admin/sessions/{session_id}/results.csv")
        if csv is not None:
            print(f"Results file: {len(csv.text.splitlines()) - 1} rows")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--students", type=int, default=40)
    parser.add_argument("--seconds", type=float, default=90)
    parser.add_argument("--base", default="http://127.0.0.1:8040")
    args = parser.parse_args()
    stats = Stats()
    async with httpx.AsyncClient(base_url=args.base, timeout=15) as admin:
        assert (await admin.post("/api/admin/login", json={"email": EMAIL, "password": PASSWORD})).status_code == 200
        made = (await admin.post("/api/admin/sessions", json={"title": f"Load test, {args.students} students"})).json()
        cookies = admin.cookies
    until = time.time() + args.seconds
    # Students arrive over the first 15 seconds, as a class does.
    async def arrive(n: int) -> None:
        await asyncio.sleep(random.uniform(0, min(15, args.seconds / 4)))
        await student(args.base, made["code"], n, until, stats)
    await asyncio.gather(instructor(args.base, made["id"], cookies, until, stats, args.seconds),
                         *(arrive(n) for n in range(args.students)))

    total = sum(len(v) for v in stats.times.values())
    print(f"{args.students} students, {args.seconds:.0f} s: {total} requests, {len(stats.errors)} errors")
    print(f"{'request':<16}{'count':>7}{'median ms':>11}{'p95 ms':>9}{'max ms':>9}")
    for kind, values in sorted(stats.times.items()):
        values.sort()
        p95 = values[int(len(values) * 0.95) - 1] if len(values) > 1 else values[0]
        print(f"{kind:<16}{len(values):>7}{statistics.median(values):>11.1f}{p95:>9.1f}{max(values):>9.1f}")
    for error in stats.errors[:10]:
        print("ERROR", error)
    raise SystemExit(1 if stats.errors else 0)


asyncio.run(main())
