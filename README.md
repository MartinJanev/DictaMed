# ДиктаМед Guard

Live app: https://team22--ajhak.reporun.finki.net.mk (RepoRun team22). Only `master` is used: every push to `master` redeploys via webhook; nobody redeploys by hand.

Solution and measured results: [`SOLUTION.md`](SOLUTION.md), [`eval/RESULTS.md`](eval/RESULTS.md). Current tasks per member: `docs/задачи-*.md`. The kickoff plan (`docs/ДиктаМед Guard — документација за почеток (AJ HACK 2026).md`) is kept as history.

## Run locally

```sh
# Keys go in a repo-root .env (gitignored): VEZILKA_API_KEY=... — app/vezilka.py loads it
python -m venv .venv && .venv/bin/pip install -r backend/requirements.txt
cd backend && ../.venv/bin/uvicorn app.main:app --reload   # :8000
cd frontend && npm install && npm run dev                  # :5173, proxies the API to :8000
cd backend && ../.venv/bin/pytest
```

## Who owns what

| Member | Slice | Backend | Frontend | Test |
|---|---|---|---|---|
| 1 Lamp | audio → transcript | `routers/transcribe.py` | `panels/RecorderPanel.tsx` | `tests/test_transcribe.py` |
| 2 MakyBoss | transcript → report | `routers/report.py` | `panels/ReportPanel.tsx` | `tests/test_report.py` |
| 3 Martanac | report → evidence, `/export` | `routers/verify.py` | `panels/EvidencePanel.tsx` | `tests/test_verify.py` |

**Shared** (change only after agreeing in the team channel): `backend/app/schema.py` + `frontend/src/api.ts` (same contract, keep in sync), `backend/app/vezilka.py`, `backend/app/samples.py`, `frontend/src/App.tsx`, `samples/fixtures/`.

Before every push: `cd backend && pytest` green and `cd frontend && npm run build` succeeds. `master` must always deploy.
