from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from workshop.config import Settings
from workshop.db import now
from workshop.main import create_app
from workshop.security import hash_password

EMAIL, PASSWORD = "pranay@hakase.ai", "a-long-enough-passphrase"


@pytest.fixture()
def app(tmp_path: Path):
    settings = Settings(db_path=str(tmp_path / "test.db"))
    application = create_app(settings)
    with application.state.db.write() as dbx:
        dbx.execute(
            "INSERT INTO admins (email, name, password_hash, created_at) VALUES (?, ?, ?, ?)",
            (EMAIL, "Pranay", hash_password(PASSWORD), now()),
        )
    return application


@pytest.fixture()
def admin(app) -> Iterator[TestClient]:
    with TestClient(app) as client:
        assert client.post("/api/admin/login", json={"email": EMAIL, "password": PASSWORD}).status_code == 200
        yield client


@pytest.fixture()
def session(admin: TestClient) -> dict:
    return admin.post("/api/admin/sessions", json={"title": "Mahindra University PK lab"}).json()


def call_for(question_id: str, vid: int) -> str:
    """What a student types to answer a question correctly."""
    from workshop.content.drug import volunteer
    from workshop.pk.model import auc_to_infinity, slice_samples

    v = volunteer(vid)
    if question_id == "q6":
        (t1, c1), (t2, c2) = slice_samples(v)
        return f"slice_area({c1}, {c2}, {t1}, {t2})"
    if question_id == "q7":
        return f"clearance(1, {v['dose']}, {auc_to_infinity(v)})"
    return {
        "q1": "elimination_rate(1.2, 10)",
        "q2": "half_life(elimination_rate(2.8, 35))",
        "q3": "level_after_injection(350, 35, 0.08, 24)",
        "q4": "level_after_tablet(350, 1, 2, 35, 0.08, 12)",
        "q5": "exposure(1, 700, 2.8)",
        "b1": "half_life(elimination_rate(4.48, 35))",
        "b2": "exposure(1, 350, 1.4)",
        "b3": "clearance(1, 350, 250)",
    }[question_id]


def finish_steps(client: TestClient, upto: int) -> dict:
    """Run every step's line and answer its question, as a student does."""
    from workshop.content.course import STEPS

    vid = client.get("/api/me").json()["me"]["volunteer"]
    status = {}
    for step in STEPS[:upto]:
        assert client.post("/api/me/run", json={"step": step.n, "code": step.code}).json()["run"]["passed"]
        answer = client.post("/api/me/ask", json={"question": step.question.id, "line": call_for(step.question.id, vid)}).json()
        assert answer["answer"]["right"], answer
        status = answer["status"]
    return status


def join(app, code: str, name: str) -> TestClient:
    client = TestClient(app)
    response = client.post("/api/join", json={"code": code, "name": name})
    assert response.status_code == 201, response.text
    client.headers["x-student"] = response.json()["token"]
    return client
