# Debugging guide

A debugger lets you pause a real request, inspect every variable, and step through the code line by line. It replaces the `print()` → reload → retry loop, and it is the fastest way to understand code you did not write.

Everything below is configured in `.vscode/` and committed to the repository.

---

## What is configured

| Configuration | What it does |
|---|---|
| **Django: runserver (debug)** | Runs Django on `127.0.0.1:8000` under the debugger (settings: `config.settings.dev`) |
| **Django: debug current test file** | Runs the test file open in the editor with pytest, `-vv -s` |
| **Django: debug all tests** | Runs the whole suite with pytest |
| **Django: management command** | Prompts for a single `manage.py` argument (`shell`, `migrate`, `createsuperuser`, …) |
| **Frontend: Chrome (Vite)** | Opens a debuggable Chrome against the Vite dev server at `127.0.0.1:5173` |
| **Full stack: Django + Chrome** | Launches the Django debugger and Chrome together |
| **Attach: debugpy (port 5678)** | Attaches to any process started with `python -m debugpy --listen 5678` (used for Celery and scripts) |

There are also tasks in `.vscode/tasks.json` (`infra: docker up`, `frontend: vite dev`, `backend: runserver`, `backend: tests`) available via **Terminal → Run Task**.

`debugpy` is a dev dependency in `backend/pyproject.toml`, and `.vscode/settings.json` points the Python extension at `backend/.venv/bin/python`.

---

## Prerequisites

1. Infrastructure running:
   ```bash
   docker compose up -d
   ```
2. Dependencies synced:
   ```bash
   cd backend && uv sync
   ```
3. VS Code extensions: **Python**, **Python Debugger**, **Pylance**. VS Code prompts to install them from `.vscode/extensions.json`.

---

## Debugging the backend

### 1. Free port 8000

The debugger starts its own server. If a normal `runserver` is already running, stop it first — otherwise you get `Address already in use`.

```bash
ss -ltnp | grep ':8000'
```

### 2. Start the debugger

Open **Run and Debug** (`Ctrl+Shift+D`), choose **Django: runserver (debug)**, press **F5**.

The terminal shows:

```text
Starting development server at http://127.0.0.1:8000/
```

The server is now under the debugger. Keep the Vite dev server running for the UI (task **frontend: vite dev** or `cd frontend && npm run dev`).

### 3. Set a breakpoint and trigger it

Click the gutter left of a line number (or press `F9`). Breakpoints work anywhere: views, serializers, services, selectors, models, tests.

Good first experiments in this codebase:

| File | Line to pause on | What you can inspect |
|---|---|---|
| `backend/apps/documents/services.py` | inside `upload_document()` | `checksum`, `validated`, duplicate lookup, storage key |
| `backend/apps/workspaces/selectors.py` | inside `workspaces_for_user()` | the annotated queryset — run `str(queryset.query)` in the debug console |
| `backend/apps/common/dashboard.py` | inside `build_dashboard()` | counts per status, storage sum |
| `backend/apps/documents/validators.py` | any validation branch | magic-byte checks and rejection reasons |

Then use the app: upload a file, open a workspace, refresh the dashboard. The request pauses at the breakpoint.

### 4. Inspect and step

When paused:

- **Variables** panel — local variables, `request`, `self`, form data.
- **Debug Console** — evaluate expressions *in the paused frame*:
  ```python
  str(queryset.query)
  document.workspace.owner.email
  [m.role for m in workspace.memberships.all()]
  ```
- **Call Stack** — walk up through DRF, Django middleware and your service layer.
- **Step Over (F10)** / **Step Into (F11)** / **Step Out (Shift+F11)** / **Continue (F5)**.
- **Just My Code** is on, so stepping skips Django/DRF internals. To step into framework code, set `"justMyCode": false` in the launch configuration or toggle it in the debugger toolbar.

### 5. Breakpoint variants

- **Conditional breakpoint** — right-click the gutter dot → *Edit Breakpoint* → expression such as `document.status == "failed"` or `user.email == "you@example.com"`. The debugger only pauses when it is true.
- **Logpoint** — right-click → *Add Logpoint* → message such as `uploaded {document.original_filename} ({document.size_bytes} bytes)`. It prints without pausing or editing code.
- **Exception breakpoints** — the *Breakpoints* panel can pause on raised/uncaught exceptions. Useful for tracing a 500.

### Why `--noreload`

Django's autoreloader starts a **child process** to run the app. The debugger attaches to the parent, so in the child breakpoints are never hit and code runs without the debugger.

`manage.py runserver --noreload` runs the app in the process the debugger owns. The trade-off: code changes do not reload automatically. Stop and press **F5** again after an edit — a small price for working breakpoints.

Your normal terminal workflow (`uv run python manage.py runserver`) still uses the reloader and is unchanged.

---

## Debugging tests

Tests are the best place to learn how a layer works, because they run without a browser.

1. Open e.g. `backend/tests/test_documents.py`.
2. Breakpoint inside the test or inside the service it calls.
3. **Run and Debug → Django: debug current test file → F5**.
4. The debugger first creates the test database, then pauses at your breakpoint.

**Django: debug all tests** runs the full suite under the debugger. `-s` is included so `print()` output is visible while paused.

Tip: a conditional breakpoint like `workspace.name == "Smoke Test"` keeps the debugger from stopping in every parametrized case.

---

## Debugging the frontend

The React app is plain TypeScript; its source maps are served by Vite in development, so breakpoints work directly in `.tsx` files.

1. Start the Vite server (task **frontend: vite dev**, or `cd frontend && npm run dev`).
2. **Run and Debug → Frontend: Chrome (Vite) → F5**.
3. VS Code launches Chrome at `http://127.0.0.1:5173`. Set breakpoints in `src/pages/*`, `src/components/*`, `src/lib/api.ts`.

Useful things to try:

- Break in `src/lib/api.ts` inside `request()` to see the CSRF header, status codes and parsed error envelopes.
- Break in `src/pages/WorkspaceDetailPage.tsx` to inspect query state and pagination.
- Use Chrome DevTools (F12) alongside: **Network** shows `/api` requests through the Vite proxy, **Application → Cookies** shows `sessionid` and `csrftoken`.

If breakpoints do not bind, open the **Sources** panel in DevTools and confirm the file path matches `frontend/src/...`. The `sourceMapPathOverrides` in `launch.json` maps Vite's `/src/*` URLs to the workspace.

---

## Full-stack debugging

**Full stack: Django + Chrome** starts the backend debugger and Chrome in one action.

It assumes Vite is already running, because the compound does not start it. Recommended flow:

1. `docker compose up -d` (once).
2. Run task **frontend: vite dev** (it stays running in a dedicated terminal).
3. Press F5 → **Full stack: Django + Chrome**.
4. Set a breakpoint in a Django service and click a button in the UI. The browser freezes, Django pauses, and you can step from the React handler through the API request into the service.

Do not run two Django servers at once. If the compound reports `Address already in use`, stop the terminal `runserver` or terminate the previous debug session.

---

## Attaching to a process (Celery, scripts)

The **Attach: debugpy (port 5678)** configuration connects to any Python process started with `debugpy`. This is how you will debug Celery workers, which run outside the HTTP server:

```bash
cd backend
uv run python -m debugpy --listen 127.0.0.1:5678 --wait-for-client \
  -m celery -A config worker -l info
```

`--wait-for-client` pauses startup until you choose **Attach: debugpy (port 5678)** and press F5. The worker registers `apps.documents.tasks.ingest_document`, `apps.conversations.refresh_conversation_summary`, `apps.research.tasks.generate_document_brief_task` and `apps.research.tasks.generate_research_report_task`, so this is how you step through extraction, chunking, embedding, summaries and map-reduce generation in a real worker. Use `--concurrency=1` when debugging so the breakpoint lands in a known process.

For research generation, useful breakpoints are `apps/research/generation.py` inside the batch loop (inspect `batch`, `marker_chunks`) and inside `EvidenceIndex.remap` (inspect the global marker assignment). To debug the async path without a worker, run the tests (`config.settings.test` uses eager Celery) — but remember that eager mode does not exercise broker delivery or retry timing.

The same pattern works for management commands and scripts that should not be launched from `manage.py`.

---

## PyCharm / other editors

The same principles apply; only the UI differs.

- **Interpreter:** `backend/.venv/bin/python`.
- **Django Server run configuration:** script `backend/manage.py`, parameters `runserver 127.0.0.1:8000 --noreload`, working directory `backend`, environment variable `DJANGO_SETTINGS_MODULE=config.settings.dev`.
- **pytest run configuration:** target `backend/tests`, working directory `backend`.
- **JavaScript debugging:** use Chrome DevTools directly, or PyCharm's JavaScript Debug configuration pointed at `http://127.0.0.1:5173` with the frontend directory as the project root.

---

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Breakpoints never hit | Server was started without the debugger, or with the autoreloader. Use **Django: runserver (debug)** (`--noreload`). |
| `Address already in use` | A terminal `runserver` is running. `ss -ltnp \| grep ':8000'`, stop it, press F5 again. |
| `ModuleNotFoundError: debugpy` | Run `cd backend && uv sync`. |
| Debugger uses the wrong Python | Command Palette → *Python: Select Interpreter* → `backend/.venv/bin/python`. Check with `import sys; sys.executable` in the debug console. |
| Pauses inside Django/DRF internals | Toggle **Just My Code**, or set `"justMyCode": false` only when you need framework internals. |
| Frontend breakpoints unbound | Ensure Vite is running and the file is under `frontend/src`. Check `sourceMapPathOverrides`. |
| Browser shows API errors while paused | Expected — Django is stopped at the breakpoint. Continue (F5) to let the response complete. |
| 403 on direct API calls | Session + CSRF. Use the SPA at `:5173`, or fetch `/api/v1/auth/csrf/` and send `X-CSRFToken`. |
| Test database errors | PostgreSQL must be healthy: `docker compose ps`, port `5436`. |
| Attach times out | The process was started with `--wait-for-client` before you attached. Start the Attach configuration first, then the process. |
| Brief/report stuck on `queued` | No worker is consuming the queue. Start `uv run celery -A config worker -l info` and check it connects to Redis on port 6382. |
| Research generation fails with a rate-limit message | The free-tier provider throttled a map/reduce call after bounded retries. Wait for the window and regenerate; the failure is persisted with a safe message, not hidden. |
| Chat turn returns `409` | The previous user question has no answer yet (a turn is still in flight, or a worker failed between persistence steps). Reload the thread; the failed assistant message is stored. |
| A citation marker is not clickable | It was removed by server-side validation, or it belongs to an older artifact whose evidence list changed. Only markers present in the citation list are interactive. |
| Summary tab never appears in chat | Summaries trigger after the unsummarized count exceeds the recent window plus `CONVERSATION_SUMMARY_TRIGGER_EXTRA` (default 12). Short threads use the recent window only. |

---

## A short debugging workflow

A repeatable loop for this project:

1. Reproduce the problem in the UI (or a failing test).
2. Set one breakpoint where you *believe* the bug lives.
3. Inspect inputs, then step until an assumption is wrong.
4. Fix it.
5. Turn the reproduction into a test (`backend/tests/`) so it cannot regress.
6. Re-run `uv run pytest` and the smoke script.
