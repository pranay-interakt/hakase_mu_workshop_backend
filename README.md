# Hakase Workshop: backend (the API)

Python 3.11+, FastAPI, SQLite. It does every calculation: the students' Python (read safely, never run as real code), the tests, the answers, the tool, the challenge, the notebook, the QR code. It does not serve the pages: that is the frontend, in its own repo: [hakase_mu_workshop](https://github.com/pranay-interakt/hakase_mu_workshop).

## Set up

Python 3.11 or newer (3.12+ recommended).

```bash
git clone https://github.com/pranay-interakt/hakase_mu_workshop_backend.git
cd hakase_mu_workshop_backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env                                          # the defaults work
.venv/bin/python -m workshop add-admin you@hakase.ai "Your Name"   # asks for a password (12+ characters)
```

The database is one file (`data/workshop.db` by default). It is created on first start and updated in place; back it up to keep results.

## Run

| | Command |
|---|---|
| On your laptop | `.venv/bin/python -m workshop serve` → http://127.0.0.1:8040 |
| On a server, with **pm2** | `cp .env.example .env`, then `pm2 start ecosystem.config.cjs && pm2 save` |
| Restart after an update | `git pull && .venv/bin/pip install -r requirements.txt && pm2 restart hakase-workshop-api` |
| Logs | `pm2 logs hakase-workshop-api` (also `logs/api.out.log`, `logs/api.err.log`) |
| Check it is up | `curl http://127.0.0.1:8040/api/health` → `{"ok":true}` |

`ecosystem.config.cjs` is the workshop's own pm2 app (`hakase-workshop-api`); it does not touch any other pm2 app. To start pm2 on boot: `pm2 startup` once, then `pm2 save`.

## Settings (`.env`)

| Variable | Default | What |
|---|---|---|
| `WORKSHOP_HOST` | `127.0.0.1` | Where the API listens. Keep it on 127.0.0.1 behind Caddy or nginx. |
| `WORKSHOP_PORT` | `8040` | |
| `WORKSHOP_DB` | `./data/workshop.db` | The database file (relative to this folder). |
| `WORKSHOP_ORIGINS` | empty | Only if the pages are on a different address from the API: that address, e.g. `https://workshop.hakase.ai`. |
| `WORKSHOP_PUBLIC_URL` | empty | The pages' address, for the QR code if the projector cannot tell. |

## Instructors

```bash
.venv/bin/python -m workshop add-admin email@example.com "Name"   # another instructor
.venv/bin/python -m workshop password email@example.com           # change a password (signs out everywhere)
```

## Tests

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest        # 106 tests
.venv/bin/ruff check workshop tests && .venv/bin/mypy workshop
```

End-to-end and load scripts (run against a live API and frontend; the e2e ones need `.venv/bin/pip install playwright && .venv/bin/playwright install chromium`, and an instructor `pranay@hakase.ai` with password `a-long-enough-passphrase` in a **test** database):

```bash
.venv/bin/python scripts/e2e/walk.py out/            # a whole session in Chrome, laptop or --phone
.venv/bin/python scripts/e2e/resilience.py out/ --stop "…" --start "…"   # reload, new laptop, API down
.venv/bin/python scripts/load/class.py --students 100 --seconds 120
```

`tests/test_published_values.py` checks every number against its published source (FDA label, Ogilvie 1978, Jusko 1976, the published fit of the Theoph data). `tests/test_expr.py` checks that students' Python is read safely: only arithmetic and maths functions get through.

## The API, in short

| | |
|---|---|
| `GET /api/health` | Up or not |
| `POST /api/join`, `GET /api/join/{code}` | Students join with a code and a name; they get a token (`x-student` header) |
| `GET /api/me`, `/api/me/course`, `/api/me/work` | A student's live state, their course text, their work and progress |
| `PUT /api/me/code`, `POST /api/me/run`, `POST /api/me/ask` | Typing, running the tests, answering a question |
| `POST /api/me/tool/simulate`, `/tool/analyse`, `/challenge/check`, `/challenge` | The finished tool and the challenge |
| `GET /api/me/notebook`, `GET /api/input-sets`, `/api/input-sets.csv` | Downloads |
| `POST /api/admin/login` … `/api/admin/sessions/{id}/…` | The instructor (cookie): sessions, parts, polls, quiz, challenge, live state, QR code, results CSV |

## Layout

```
workshop/
  main.py          the app
  config.py        settings from .env
  api/             routes: public.py, student.py, admin.py, deps.py (auth, rate limits)
  content/         course.py (steps, questions, polls, quiz), drug.py (theophylline, volunteers, input sets, sources)
  pk/              expr.py (safe Python), model.py (right answers), grading.py, tool.py
  db.py, security.py, work.py, results.py, notebook.py
tests/             pytest
scripts/           e2e (Playwright) and load tests
ecosystem.config.cjs   pm2
```
