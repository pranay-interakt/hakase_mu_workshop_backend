from __future__ import annotations

import csv
import io
import json

from fastapi.testclient import TestClient

from workshop.config import Settings
from workshop.content import course
from workshop.content.drug import INTERVALS, VOLUNTEER_IDS
from workshop.main import create_app
from workshop.pk.tool import rank_key, score_plan
from workshop.security import CODE_ALPHABET, check_password, clean_code, clean_name, hash_password

from .conftest import EMAIL, PASSWORD, finish_steps, join

# -- the instructor -----------------------------------------------------------------------


def test_admin_pages_need_signing_in(app) -> None:
    client = TestClient(app)
    for path in ("/api/admin/me", "/api/admin/sessions", "/api/admin/content"):
        assert client.get(path).status_code == 401
    assert client.post("/api/admin/sessions", json={"title": "x"}).status_code == 401


def test_a_wrong_password_is_refused_and_tries_are_limited(app) -> None:
    client = TestClient(app)
    response = client.post("/api/admin/login", json={"email": EMAIL, "password": "wrong-wrong-wrong"})
    assert response.status_code == 401
    assert response.json()["message"] == "That email and password do not match."
    for _ in range(9):
        client.post("/api/admin/login", json={"email": "nobody@x.y", "password": "nope"})
    assert client.post("/api/admin/login", json={"email": EMAIL, "password": PASSWORD}).status_code == 429


def test_signing_in_sets_a_private_cookie_and_signing_out_ends_it(app) -> None:
    client = TestClient(app)
    response = client.post("/api/admin/login", json={"email": EMAIL.upper(), "password": PASSWORD})
    assert response.status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert "secure" not in cookie  # plain http: the cookie must still work
    assert client.get("/api/admin/me").json()["name"] == "Pranay"
    client.post("/api/admin/logout")
    assert client.get("/api/admin/me").status_code == 401


def test_passwords_are_stored_hashed() -> None:
    stored = hash_password("correct horse battery")
    assert "correct" not in stored and stored.startswith("scrypt$")
    assert check_password("correct horse battery", stored)
    assert not check_password("correct horse batterz", stored)
    assert not check_password("x", "garbage")


def test_a_new_session_gets_a_code_that_is_easy_to_read(admin: TestClient) -> None:
    codes = {admin.post("/api/admin/sessions", json={"title": f"Lab {n}"}).json()["code"] for n in range(20)}
    assert len(codes) == 20
    for code in codes:
        assert len(code) == 6 and set(code) <= set(CODE_ALPHABET)
        assert not set(code) & set("O0I1L5S8B")
    assert len(admin.get("/api/admin/sessions").json()["sessions"]) == 20


def test_a_new_code_retires_the_old_one(app, admin: TestClient, session: dict) -> None:
    old = session["code"]
    new = admin.post(f"/api/admin/sessions/{session['id']}/new-code").json()["code"]
    assert new != old
    client = TestClient(app)
    assert client.get(f"/api/join/{old}").status_code == 404
    assert client.get(f"/api/join/{new}").json()["title"] == "Mahindra University PK lab"


def test_requests_from_another_site_are_refused(tmp_path) -> None:
    application = create_app(Settings(db_path=str(tmp_path / "x.db"), origins=["https://workshop.hakase.ai"]))
    with application.state.db.write() as dbx:
        dbx.execute(
            "INSERT INTO admins (email, name, password_hash, created_at) VALUES (?, ?, ?, 0)",
            (EMAIL, "P", hash_password(PASSWORD)),
        )
    client = TestClient(application, base_url="https://testserver")
    signed_in = client.post("/api/admin/login", json={"email": EMAIL, "password": PASSWORD})
    assert signed_in.status_code == 200 and "secure" in signed_in.headers["set-cookie"].lower()
    assert client.post("/api/admin/sessions", json={"title": "A"}, headers={"origin": "https://evil.example"}).status_code == 403
    assert client.post("/api/admin/sessions", json={"title": "A"}, headers={"origin": "https://testserver"}).status_code == 201
    # The pages' own address, when they are served apart from the API.
    assert (
        client.post("/api/admin/sessions", json={"title": "B"}, headers={"origin": "https://workshop.hakase.ai"}).status_code
        == 201
    )


def test_the_pages_on_another_address_may_call_the_api(tmp_path) -> None:
    application = create_app(Settings(db_path=str(tmp_path / "c.db"), origins=["http://127.0.0.1:5180"]))
    client = TestClient(application)
    allowed = client.options(
        "/api/me",
        headers={
            "origin": "http://127.0.0.1:5180",
            "access-control-request-method": "GET",
            "access-control-request-headers": "x-student",
        },
    )
    assert allowed.headers.get("access-control-allow-origin") == "http://127.0.0.1:5180"
    refused = client.options("/api/me", headers={"origin": "https://evil.example", "access-control-request-method": "GET"})
    assert "access-control-allow-origin" not in refused.headers


# -- joining ------------------------------------------------------------------------------


def test_codes_and_names_are_cleaned_up() -> None:
    assert clean_code(" k7q-m4p ") == "K7QM4P"
    assert clean_name("  Asha \t  Rao\n") == "Asha Rao"
    assert len(clean_name("x" * 100)) == 40


def test_joining_with_a_code_typed_loosely(app, session: dict) -> None:
    client = TestClient(app)
    loose = session["code"].lower()[:3] + " " + session["code"].lower()[3:]
    response = client.post("/api/join", json={"code": loose, "name": "  Asha  Rao "})
    assert response.status_code == 201
    assert response.json()["me"]["name"] == "Asha Rao"


def test_joining_problems_are_explained(app, session: dict) -> None:
    client = TestClient(app)
    bad = client.post("/api/join", json={"code": "ZZZZZZ", "name": "Asha"})
    assert bad.status_code == 404 and bad.json()["field"] == "code"
    blank = client.post("/api/join", json={"code": session["code"], "name": "   "})
    assert blank.status_code == 422 and blank.json()["field"] == "name"
    assert client.post("/api/join", json={"code": session["code"]}).status_code == 422


def test_a_taken_name_is_refused_unless_it_is_you_coming_back(app, session: dict) -> None:
    first = join(app, session["code"], "Asha")
    first_id = first.get("/api/me").json()["me"]["id"]
    client = TestClient(app)
    taken = client.post("/api/join", json={"code": session["code"], "name": "asha"})
    assert taken.status_code == 409
    back = client.post("/api/join", json={"code": session["code"], "name": "Asha", "resume": True})
    assert back.status_code == 201
    assert back.json()["me"]["id"] == first_id
    # the old device is signed out; the new one is the same person
    assert first.get("/api/me").status_code == 401
    client.headers["x-student"] = back.json()["token"]
    assert client.get("/api/me").json()["me"]["name"] == "Asha"


def test_closing_joining_keeps_people_already_in(app, admin: TestClient, session: dict) -> None:
    join(app, session["code"], "Asha")
    admin.patch(f"/api/admin/sessions/{session['id']}", json={"joining_open": False})
    client = TestClient(app)
    closed = client.post("/api/join", json={"code": session["code"], "name": "Late"})
    assert closed.status_code == 403
    again = client.post("/api/join", json={"code": session["code"], "name": "Asha", "resume": True})
    assert again.status_code == 201


def test_volunteers_are_shared_out_in_turn(app, session: dict) -> None:
    seen = [join(app, session["code"], f"Student {n}").get("/api/me").json()["me"]["volunteer"] for n in range(13)]
    assert seen[:11] == VOLUNTEER_IDS
    assert seen[11:] == VOLUNTEER_IDS[:2]


def test_a_student_token_only_works_while_the_session_lasts(app, admin: TestClient, session: dict) -> None:
    student = join(app, session["code"], "Asha")
    assert student.get("/api/me").status_code == 200
    admin.post(f"/api/admin/sessions/{session['id']}/end")
    assert student.get("/api/me").status_code == 401
    assert TestClient(app).get(f"/api/join/{session['code']}").status_code == 404
    admin.post(f"/api/admin/sessions/{session['id']}/reopen")
    assert student.get("/api/me").status_code == 200
    admin.delete(f"/api/admin/sessions/{session['id']}")
    assert student.get("/api/me").status_code == 401


def test_a_bad_token_is_refused(app) -> None:
    client = TestClient(app)
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers={"x-student": "nope"}).status_code == 401


# -- pacing and progress -------------------------------------------------------------------


def test_the_instructor_opens_parts_and_students_see_it(app, admin: TestClient, session: dict) -> None:
    student = join(app, session["code"], "Asha")
    assert student.get("/api/me").json()["session"]["part"] == 0
    admin.post(f"/api/admin/sessions/{session['id']}/part", json={"part": 2})
    assert student.get("/api/me").json()["session"]["part"] == 2
    assert admin.post(f"/api/admin/sessions/{session['id']}/part", json={"part": 9}).status_code == 422


def test_steps_are_graded_on_the_server_and_counted_per_part(app, admin: TestClient, session: dict) -> None:
    sid = session["id"]
    asha, ben = join(app, session["code"], "Asha"), join(app, session["code"], "Ben")
    admin.post(f"/api/admin/sessions/{sid}/part", json={"part": 1})
    status = finish_steps(asha, 2)
    assert status["done"] == [1, 2] and status["reachable"] == [1, 2]
    assert status["steps"]["2"]["answer"]["output"] == "8.6643"
    ben.post("/api/me/run", json={"step": 1, "code": "CL / V"})
    live = admin.get(f"/api/admin/sessions/{sid}/live").json()
    assert live["counts"]["done"] == 1 and live["counts"]["working"] == 1
    by_name = {r["name"]: r for r in live["roster"]}
    assert by_name["Asha"]["finished"] and not by_name["Ben"]["finished"]
    # Typing is kept as it goes, and comes back on another visit.
    ben.put("/api/me/code", json={"step": 2, "code": "log(2) /"})
    assert ben.get("/api/me/work").json()["work"]["code"]["half_life"] == "log(2) /"


def test_a_part_that_is_not_open_cannot_be_reached(app, admin: TestClient, session: dict) -> None:
    sid = session["id"]
    asha = join(app, session["code"], "Asha")
    admin.post(f"/api/admin/sessions/{sid}/part", json={"part": 1})
    status = finish_steps(asha, 2)
    assert 3 not in status["reachable"]
    admin.post(f"/api/admin/sessions/{sid}/part", json={"part": 2})
    assert 3 in asha.get("/api/me/work").json()["status"]["reachable"]


def test_run_shows_each_test_and_explains_mistakes(app, session: dict) -> None:
    asha = join(app, session["code"], "Asha")
    wrong = asha.post("/api/me/run", json={"step": 2, "code": "log(2) / K"}).json()["run"]
    assert not wrong["passed"] and "did you mean k" in wrong["error"]
    off = asha.post("/api/me/run", json={"step": 1, "code": "V / CL"}).json()["run"]
    assert off["error"] is None and not off["passed"]
    assert off["results"][0] == {
        "call": "elimination_rate(2.8, 35)",
        "note": "a 70 kg adult",
        "expected": "0.08",
        "got": "12.5",
        "pass": False,
    }
    good = asha.post("/api/me/run", json={"step": 1, "code": "return CL / V  # k"}).json()["run"]
    assert good["passed"]


def test_an_answer_counts_only_from_the_students_own_function(app, session: dict) -> None:
    asha = join(app, session["code"], "Asha")
    asha.post("/api/me/run", json={"step": 1, "code": "CL / V"})
    number = asha.post("/api/me/ask", json={"question": "q1", "line": "0.12"}).json()["answer"]
    assert not number["right"] and "elimination_rate()" in number["message"]
    swapped = asha.post("/api/me/ask", json={"question": "q1", "line": "elimination_rate(10, 1.2)"}).json()["answer"]
    assert not swapped["right"] and "not it yet" in swapped["message"]
    error = asha.post("/api/me/ask", json={"question": "q1", "line": "elimination_rate(1.2, 10"}).json()["answer"]
    assert error["error"] and "not closed" in error["output"]
    right = asha.post("/api/me/ask", json={"question": "q1", "line": "elimination_rate(1.2, 10)"}).json()
    assert right["answer"]["right"] and right["answer"]["output"] == "0.12" and right["answer"]["lesson"]
    assert right["status"]["done"] == [1]
    assert asha.post("/api/me/ask", json={"question": "zz", "line": "1"}).status_code == 404


def test_breaking_a_function_later_undoes_the_step(app, session: dict) -> None:
    asha = join(app, session["code"], "Asha")
    finish_steps(asha, 1)
    status = asha.post("/api/me/run", json={"step": 1, "code": "CL * V"}).json()["status"]
    assert status["done"] == []


def test_step_6_shows_every_slice_of_the_volunteer(app, admin: TestClient, session: dict) -> None:
    from workshop.content.drug import volunteer
    from workshop.pk.model import area_to_last

    admin.post(f"/api/admin/sessions/{session['id']}/part", json={"part": 3})
    asha = join(app, session["code"], "Asha")
    status = finish_steps(asha, 7)
    vid = asha.get("/api/me").json()["me"]["volunteer"]
    assert len(status["slices"]["rows"]) == 10
    assert status["slices"]["total"] == round(area_to_last(volunteer(vid)["samples"]), 1)
    assert 1.5 < status["clearance"] < 4.5
    live = admin.get(f"/api/admin/sessions/{session['id']}/live").json()
    assert live["clearances"]["count"] == 1


def test_the_tool_runs_on_the_students_functions(app, admin: TestClient, session: dict) -> None:
    admin.post(f"/api/admin/sessions/{session['id']}/part", json={"part": 4})
    asha = join(app, session["code"], "Asha")
    early = asha.post("/api/me/tool/simulate", json={"sim": {}}).json()
    assert "Finish that step first" in early["error"]
    status = finish_steps(asha, 7)
    assert 8 in status["reachable"]
    sim = {"patient": "custom", "CL": 10, "V": 100, "F": 0.8, "ka": 1.5, "route": "tablet", "dose": 500, "every": 0, "days": 7}
    result = asha.post("/api/me/tool/simulate", json={"sim": sim}).json()
    out = {row["label"]: row["value"] for row in result["out"]}
    assert abs(out["Half-life"] - 6.931) < 0.001 and abs(out["Total exposure (AUC)"] - 40) < 1e-9
    assert len(result["points"]) == 721
    analysed = asha.post("/api/me/tool/analyse", json={"analyse": {}}).json()
    assert analysed["clearance"] is not None and len(analysed["slices"]) == 10
    # Their inputs are kept.
    assert asha.get("/api/me/work").json()["work"]["tool"]["sim"]["CL"] == 10


def test_the_tool_reads_inputs_carefully(app, admin: TestClient, session: dict) -> None:
    admin.post(f"/api/admin/sessions/{session['id']}/part", json={"part": 4})
    asha = join(app, session["code"], "Asha")
    finish_steps(asha, 7)
    weird = asha.post("/api/me/tool/simulate", json={"sim": {"CL": "x", "V": -5, "every": 7, "days": 99}}).json()
    assert weird["sim"]["V"] == 0.1 and weird["sim"]["every"] == 8 and weird["sim"]["days"] == 7
    few = asha.post("/api/me/tool/analyse", json={"analyse": {"dose": 300, "samples": [[0, 1], [1, 2]]}}).json()
    assert "at least four samples" in few["error"]


def test_the_challenge_check_uses_the_students_functions_and_matches_the_score(app, admin: TestClient, session: dict) -> None:
    admin.post(f"/api/admin/sessions/{session['id']}/part", json={"part": 4})
    asha = join(app, session["code"], "Asha")
    finish_steps(asha, 7)
    check = asha.post("/api/me/challenge/check", json={"kind": "slow", "dose": 600, "every": 12}).json()
    assert check["percent"] == 100.0 and check["peak"] <= 15 and len(check["points"]) == 433
    assert check["percent"] == score_plan("slow", 600, 12)["percent"]
    assert asha.post("/api/me/challenge/check", json={"kind": "slow", "dose": 650, "every": 12}).status_code == 422


def test_the_notebook_has_the_students_own_code(app, admin: TestClient, session: dict) -> None:
    asha = join(app, session["code"], "Asha Rao")
    asha.post("/api/me/run", json={"step": 1, "code": "CL/V"})
    response = asha.get("/api/me/notebook")
    notebook = response.json()
    source = "".join("".join(cell["source"]) for cell in notebook["cells"])
    assert "return CL/V" in source and "def clearance(F, dose, auc)" in source and "Asha Rao" in source
    assert "attachment" in response.headers["content-disposition"]


def test_the_input_sets_can_be_listed_and_downloaded(app) -> None:
    client = TestClient(app)
    sets = client.get("/api/input-sets").json()["sets"]
    assert [one["id"] for one in sets] == ["A", "B", "C"]
    for one in sets:
        assert set(one["simulate"]) == {"CL", "V", "F", "ka", "route", "dose", "every", "days"}
        assert len(one["analyse"]["samples"]) == 11
    file = client.get("/api/input-sets.csv")
    assert "attachment" in file.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(file.text)))
    assert rows[0] == ["set", "what", "value", "units"] and ["A", "clearance", "2.8", "L/h"] in rows


def test_the_projector_gets_a_qr_code_for_the_join_link(app, admin: TestClient, session: dict) -> None:
    svg = admin.get(f"/api/admin/sessions/{session['id']}/qr.svg", params={"base": "https://workshop.hakase.ai"})
    assert svg.status_code == 200 and svg.text.lstrip().startswith("<svg")
    assert admin.get(f"/api/admin/sessions/{session['id']}/qr.svg", params={"base": "javascript:alert(1)"}).status_code == 422
    assert TestClient(app).get(f"/api/admin/sessions/{session['id']}/qr.svg").status_code == 401


def test_im_stuck_reaches_the_help_list_in_order(app, admin: TestClient, session: dict) -> None:
    sid = session["id"]
    asha, ben = join(app, session["code"], "Asha"), join(app, session["code"], "Ben")
    ben.post("/api/me/stuck", json={"stuck": True})
    asha.post("/api/me/stuck", json={"stuck": True})
    live = admin.get(f"/api/admin/sessions/{sid}/live").json()
    assert [h["name"] for h in live["help"]] == ["Ben", "Asha"]
    assert live["counts"]["stuck"] == 2
    ben_id = live["help"][0]["id"]
    admin.post(f"/api/admin/sessions/{sid}/help/{ben_id}/done")
    assert [h["name"] for h in admin.get(f"/api/admin/sessions/{sid}/live").json()["help"]] == ["Asha"]
    assert ben.get("/api/me").json()["me"]["stuck"] is False
    asha.post("/api/me/stuck", json={"stuck": False})
    assert admin.get(f"/api/admin/sessions/{sid}/live").json()["help"] == []


# -- polls ------------------------------------------------------------------------------


def _text(value: object) -> str:
    return json.dumps(value)


def test_a_poll_never_shows_the_answer_before_it_is_revealed(app, admin: TestClient, session: dict) -> None:
    sid = session["id"]
    student = join(app, session["code"], "Asha")
    admin.post(f"/api/admin/sessions/{sid}/poll", json={"poll": "p1"})
    poll = student.get("/api/me").json()["poll"]
    assert poll["question"] == course.POLLS["p1"]["question"]
    for secret in ("correct", "explain", "counts"):
        assert secret not in poll
    assert course.POLLS["p1"]["explain"] not in _text(student.get("/api/me").json())


def test_voting_counting_changing_and_revealing(app, admin: TestClient, session: dict) -> None:
    sid = session["id"]
    students = [join(app, session["code"], f"S{n}") for n in range(5)]
    admin.post(f"/api/admin/sessions/{sid}/poll", json={"poll": "p2"})
    for n, student in enumerate(students):
        assert student.post("/api/me/vote", json={"poll": "p2", "choice": n % 2}).status_code == 200
    students[0].post("/api/me/vote", json={"poll": "p2", "choice": 2})
    assert students[0].get("/api/me").json()["poll"]["mine"] == 2
    live = admin.get(f"/api/admin/sessions/{sid}/live").json()
    assert live["poll"]["counts"] == [2, 2, 1] and live["poll"]["answered"] == 5
    assert students[0].post("/api/me/vote", json={"poll": "p1", "choice": 0}).status_code == 409
    assert students[0].post("/api/me/vote", json={"poll": "p2", "choice": 7}).status_code == 422
    admin.post(f"/api/admin/sessions/{sid}/poll/reveal", json={"revealed": True})
    shown = students[1].get("/api/me").json()["poll"]
    assert shown["correct"] == 0 and shown["counts"] == [2, 2, 1] and shown["explain"]
    assert students[1].post("/api/me/vote", json={"poll": "p2", "choice": 0}).status_code == 409


def test_an_unknown_poll_is_refused(admin: TestClient, session: dict) -> None:
    assert admin.post(f"/api/admin/sessions/{session['id']}/poll", json={"poll": "p9"}).status_code == 422


def test_opening_a_part_closes_the_poll(app, admin: TestClient, session: dict) -> None:
    sid = session["id"]
    student = join(app, session["code"], "Asha")
    admin.post(f"/api/admin/sessions/{sid}/poll", json={"poll": "p0"})
    admin.post(f"/api/admin/sessions/{sid}/part", json={"part": 1})
    assert student.get("/api/me").json()["poll"] is None


# -- the quiz -------------------------------------------------------------------------

RIGHT = [q["correct"] for q in course.QUIZ]


def test_the_quiz_is_answered_once_and_scored_on_the_server(app, admin: TestClient, session: dict) -> None:
    sid = session["id"]
    asha, ben = join(app, session["code"], "Asha"), join(app, session["code"], "Ben")
    admin.post(f"/api/admin/sessions/{sid}/quiz", json={"run": "before"})
    quiz = asha.get("/api/me").json()["quiz"]
    assert len(quiz["questions"]) == 5 and "correct" not in _text(quiz["questions"])
    assert "correct" not in quiz
    assert asha.post("/api/me/quiz", json={"run": "before", "answers": [1, 1]}).status_code == 422
    assert asha.post("/api/me/quiz", json={"run": "before", "answers": [0, 9, 0, 0, 0]}).status_code == 422
    assert asha.post("/api/me/quiz", json={"run": "before", "answers": RIGHT}).status_code == 200
    assert asha.post("/api/me/quiz", json={"run": "before", "answers": RIGHT}).status_code == 409
    ben.post("/api/me/quiz", json={"run": "before", "answers": [0, 0, 0, 0, 0]})
    results = admin.get(f"/api/admin/sessions/{sid}/live").json()["quizzes"]["before"]
    assert results["answered"] == 2 and results["percent"] == 50.0
    assert results["per_question"] == [50.0] * 5
    admin.post(f"/api/admin/sessions/{sid}/quiz/reveal", json={"revealed": True})
    shown = ben.get("/api/me").json()["quiz"]
    assert shown["correct"] == RIGHT and shown["mine"]["score"] == 0
    assert asha.post("/api/me/quiz", json={"run": "before", "answers": RIGHT}).status_code == 409


def test_the_quiz_after_is_kept_apart_from_before(app, admin: TestClient, session: dict) -> None:
    sid = session["id"]
    asha = join(app, session["code"], "Asha")
    admin.post(f"/api/admin/sessions/{sid}/quiz", json={"run": "before"})
    asha.post("/api/me/quiz", json={"run": "before", "answers": [0, 0, 0, 0, 0]})
    admin.post(f"/api/admin/sessions/{sid}/quiz", json={"run": "after"})
    assert asha.get("/api/me").json()["quiz"]["mine"] is None
    assert asha.post("/api/me/quiz", json={"run": "before", "answers": RIGHT}).status_code == 409
    assert asha.post("/api/me/quiz", json={"run": "after", "answers": RIGHT}).status_code == 200
    quizzes = admin.get(f"/api/admin/sessions/{sid}/live").json()["quizzes"]
    assert quizzes["before"]["percent"] == 0.0 and quizzes["after"]["percent"] == 100.0


# -- the challenge -----------------------------------------------------------------------


def test_the_known_good_plans_score_three_stars() -> None:
    best = score_plan("slow", 600, 12)
    assert best["percent"] == 100.0 and best["stars"] == 3 and best["lowest"] >= 5 and best["peak"] <= 15
    assert score_plan("quick", 300, 6)["percent"] == 100.0
    # Quick-release twice a day swings out of the range: her half-life is 5.4 h.
    assert score_plan("quick", 500, 12)["percent"] < 90
    # A little too much: out of the range for part of the time, never shown as 100.
    over = score_plan("slow", 700, 12)
    assert over["percent"] < 100 and over["margin"] < 0
    weak = score_plan("quick", 300, 24)
    assert weak["stars"] == 0 and weak["lowest"] < 5


def test_the_best_plan_is_a_dose_a_pharmacist_would_recognise() -> None:
    """Ranked by the server's own rules, the winner is slow-release 600 mg
    twice a day (two 300 mg tablets): 1200 mg a day for a heavy smoker."""
    plans = []
    for kind in ("quick", "slow"):
        for every in INTERVALS:
            for dose in range(100, 1501, 100):
                plans.append({"kind": kind, "dose": dose, "every": every, "at": 0, **score_plan(kind, dose, every)})
    plans.sort(key=rank_key)
    assert (plans[0]["kind"], plans[0]["dose"], plans[0]["every"]) == ("slow", 600, 12)


def test_the_challenge_is_scored_on_the_server_and_ranked(app, admin: TestClient, session: dict) -> None:
    sid = session["id"]
    a, b, c, d = (join(app, session["code"], n) for n in ("Asha Rao", "Ben", "Chitra", "Dev"))
    plan = {"kind": "slow", "dose": 600, "every": 12}
    assert a.post("/api/me/challenge", json=plan).status_code == 409
    admin.post(f"/api/admin/sessions/{sid}/challenge", json={"open": True})
    for bad in (
        {"kind": "fast", "dose": 300, "every": 8},
        {"kind": "slow", "dose": 5000, "every": 8},
        {"kind": "slow", "dose": 300, "every": 7},
        {"kind": "slow", "dose": 850, "every": 12},
    ):
        assert a.post("/api/me/challenge", json=bad).status_code == 422
    scored = a.post("/api/me/challenge", json=plan).json()
    assert scored["percent"] == 100.0 and scored["stars"] == 3
    b.post("/api/me/challenge", json={"kind": "quick", "dose": 300, "every": 6})
    c.post("/api/me/challenge", json={"kind": "quick", "dose": 300, "every": 24})
    d.post("/api/me/challenge", json={"kind": "slow", "dose": 500, "every": 12})
    me = a.get("/api/me").json()["challenge"]
    assert me["mine"]["dose"] == 600 and "board" not in me
    admin.post(f"/api/admin/sessions/{sid}/challenge", json={"revealed": True})
    me = a.get("/api/me").json()["challenge"]
    names = [row["name"] for row in me["board"]]
    # three at 100 %: twice a day beats four times; the wider margin wins the tie
    assert names == ["Asha R.", "Dev", "Ben", "Chitra"]
    assert me["rank"] == 1 and me["entries"] == 4


def test_the_board_can_hide_names(app, admin: TestClient, session: dict) -> None:
    sid = session["id"]
    a = join(app, session["code"], "Asha")
    admin.post(f"/api/admin/sessions/{sid}/challenge", json={"open": True, "revealed": True})
    admin.patch(f"/api/admin/sessions/{sid}", json={"names_on_board": False})
    a.post("/api/me/challenge", json={"kind": "slow", "dose": 600, "every": 12})
    board = admin.get(f"/api/admin/sessions/{sid}/live").json()["challenge"]["board"]
    assert board[0]["name"] == "Student 1"


# -- results ---------------------------------------------------------------------------


def test_the_results_file_has_a_row_per_student(app, admin: TestClient, session: dict) -> None:
    sid = session["id"]
    admin.post(f"/api/admin/sessions/{sid}/part", json={"part": 4})
    asha, ben = join(app, session["code"], "Asha"), join(app, session["code"], "=Ben")
    clearance = finish_steps(asha, 7)["clearance"]
    admin.post(f"/api/admin/sessions/{sid}/quiz", json={"run": "before"})
    asha.post("/api/me/quiz", json={"run": "before", "answers": RIGHT})
    admin.post(f"/api/admin/sessions/{sid}/challenge", json={"open": True})
    asha.post("/api/me/challenge", json={"kind": "slow", "dose": 600, "every": 12})
    response = admin.get(f"/api/admin/sessions/{sid}/results.csv")
    assert response.status_code == 200 and "attachment" in response.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(response.text)))
    assert rows[0][0] == "Name" and len(rows) == 3
    asha_row = next(r for r in rows if r[0] == "Asha")
    assert asha_row[2] == "7" and asha_row[4] == str(round(clearance, 2)) and asha_row[5] == "5"
    assert asha_row[7] == "Slow-release 600 mg every 12 h" and asha_row[8] == "100.0"
    assert ben.get("/api/me").status_code == 200


def test_admin_content_holds_the_answers_and_students_never_get_it(app, admin: TestClient, session: dict) -> None:
    everything = admin.get("/api/admin/content").json()
    assert everything["parts"][0]["answers"]
    student = join(app, session["code"], "Asha")
    assert student.get("/api/admin/content").status_code == 401


def test_health(app) -> None:
    assert TestClient(app).get("/api/health").json() == {"ok": True}


def test_finishing_a_step_takes_a_student_off_the_help_list(app, admin: TestClient, session: dict) -> None:
    sid = session["id"]
    admin.post(f"/api/admin/sessions/{sid}/part", json={"part": 1})
    asha = join(app, session["code"], "Asha")
    asha.post("/api/me/stuck", json={"stuck": True})
    help_list = admin.get(f"/api/admin/sessions/{sid}/live").json()["help"]
    assert help_list[0]["name"] == "Asha" and help_list[0]["step"] == 1
    asha.post("/api/me/run", json={"step": 1, "code": "CL / V"})  # tests green, not done yet
    assert admin.get(f"/api/admin/sessions/{sid}/live").json()["help"]
    finish_steps(asha, 1)
    assert admin.get(f"/api/admin/sessions/{sid}/live").json()["help"] == []
    assert asha.get("/api/me").json()["me"]["stuck"] is False
    roster = admin.get(f"/api/admin/sessions/{sid}/live").json()["roster"]
    assert roster[0]["on_step"] == 2
