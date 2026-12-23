# Latest Updates

## Layering Cleanup: Server-Side Data, Client-Side Rendering

- **Report ledger authorization moved server-side.** New `get_current_employee` dependency in `database.py` resolves the signed-in employee from `X-Employee-Id` and rejects anonymous requests (no fallback account). `GET /reports/ledger` now scopes rows to reports the employee authored plus reports on tasks they are assigned to, and `DELETE /reports/ledger/{report_id}` requires CEO authorization via `get_acting_ceo`. `frontend/script.js` no longer filters the ledger client-side (`getReportsForAssignedTasks` removed).
- **PERT rendering moved to the browser.** `pert.py` no longer builds SVG markup — `compute_pert_network` returns structured `nodes`, `edges`, `critical_path`, and `project_duration_days` only. `frontend/script.js` now renders the precedence diagram from that data (including skip-edge channel routing and the `data-step-*` attributes consumed by the zoom/dependency dialogs). Diagram chrome (canvas, title, Start/Finish boxes, legend) uses themed CSS classes (`.pert-canvas-bg`, `.pert-node-text`, `.pert-terminal-box`, …) so diagrams follow light/dark mode; `.chart-scroll-wrapper` no longer hardcodes a white background.
- **Canonical status tokens.** `main.py` serializes step statuses through `_canonical_activity_status` as `COMPLETED` / `IN_PROGRESS` / `SCHEDULED` (mapping stored `Completed`, `Done`, `In Progress`, `Pending`, …) instead of raw DB casing; the frontend's `"IN PROGRESS"` string shims were removed.
- **ISO dates everywhere.** The report ledger returns ISO 8601 timestamps; `frontend/script.js` formats them for display and CSV export via the new `formatReportDateTime` helper.
- **Dead code removed.** The unregistered legacy module `frontend_api.py` was deleted, along with `script.js` compatibility fallbacks for its response shapes (`EMP_ID`, `Job_Title`, `blueprint_id`, `duration`, `step.name`). The `sequential_generator.py` consolidation was completed: `main.py`, `activity.py`, and `blueprints.py` import `compute_pert_network` from `pert`, and the obsolete `pert.router` include was dropped from `main.py` (the `/pert/{task_id}` route remains).

## Step Dependencies Loaded From the Database

- The normalized **`Step_Dependency`** table (`Step_Id`, `Depends_On_Step_Id`, composite primary key, no-self-dependency check, and CASCADE foreign keys to `Step`) is defined in `db.sql`, but `database.py` had no ORM model for it, so `pert.py` and `frontend_api.py` could not import `StepDependencyModel` and the live features only read the legacy `Step.Dependencies` text column.
- Added `StepDependencyModel` to `database.py` together with the shared helpers `_resolve_dependency_edges` and `sync_step_dependency_rows`. The resolver accepts `STP-xx` codes, step names, or numeric positions — matching the legacy text fallback — and never writes self-dependencies.
- Added the `ensure_step_dependency_backfill()` startup migration, which inserts missing `Step_Dependency` rows derived from the legacy `Step.Dependencies` text without overwriting existing rows and without ever blocking startup.
- Write paths now keep the table in sync: `blueprints.py` (blueprint create and update), `activity.py` (launching a task from a blueprint), and `main.py` (`PUT /tasks/{task_id}` edits and RAG-approved step changes).
- Read paths now prefer the table: `main.py::_build_live_tasks_list` derives each step's `dependency` payload from `Step_Dependency` rows when they exist and falls back to the text column otherwise, so the PERT diagrams, critical paths, and finish dates shown in Overview, Tasks & Steps, My Tasks, and Activity Monitor use the stored step dependencies.
- Registered `pert.router` in `main.py`, exposing the table-driven `GET /pert/task/{task_id}` analytics endpoint next to the existing `GET /pert/{task_id}` route.
- `frontend_api.py` remains an unregistered legacy module; its `StepDependencyModel` import now resolves.
- Validation: `python -m py_compile` passed for every backend module, and a SQLite smoke test exercised blueprint create/update, task launch, task edit, backfill, PERT edge computation (table rows taking precedence over corrupted text), live task payloads, and both PERT routes; all checks passed.

## Task Status Filters Across Workspace Views

- Added the **Completed / In Progress / All Tasks** filter group to the **Overview**, **Tasks & Steps**, and **Activity Monitor** views in `frontend/index.html`, matching the existing **My Tasks** filter.
- Each view keeps an independent filter state (`overviewTasksFilter`, `tasksStepsFilter`, `activityMonitorFilter`) and defaults to **In Progress**, the same default as My Tasks.
- Filter groups are tagged with `data-filter-scope` attributes (`overview`, `tasks-steps`, `activity`, `my-tasks`) so the shared `.task-filter-btn` click handler in `frontend/script.js` updates and re-renders only the selected view.
- Extracted the My Tasks filter logic into shared helpers in `frontend/script.js`: `getTaskStatus` normalizes statuses such as `In Progress` to `IN_PROGRESS`, `filterTasksByStatus` applies the selected filter, and `syncTaskFilterButtons` maintains the `selected` class and `aria-pressed` state per group.
- `renderOverview`, `renderTasksAndPert`, and `renderActivityMonitor` now render only the filtered tasks and show filter-aware empty messages such as "No completed workflows found." when no tasks match.
- `renderMyTasks` was refactored to use the shared helpers; its filtering, badge count, and behavior are unchanged.
- The Overview filter applies to the Live Workflow Pipeline table; the KPI cards and Team Utilization panel remain unfiltered server-side aggregates.
- No CSS changes were needed; the existing `.task-filter-buttons` and `.task-filter-btn.selected` styles apply to the new groups. The `style.css` and `script.js` cache-busting version was bumped from `?v=34` to `?v=35`.
- Validation: `node --check frontend/script.js` passed, isolated tests of the extracted `getTaskStatus` and `filterTasksByStatus` functions passed, and the filter markup in `frontend/index.html` was verified (12 buttons across 4 scoped filter groups).

## NVIDIA RAG Advisor and CEO-Approved Workflow Improvements

- Added the CEO-only **RAG Advisor** sidebar view in `frontend/index.html`, `frontend/script.js`, and `frontend/style.css`.
- `POST /rag/query` analyzes task and blueprint definitions, activity statuses, and recent report context. The OpenAI-compatible NVIDIA client uses `NVIDIA_API_KEY` from the process environment or private `.env`; the service URL is configured in `main.py`.
- Report text and task/blueprint data are sent to NVIDIA for response generation. The RAG view discloses this to the CEO.
- The model may suggest changes only to process names, descriptions, step names, durations, and dependencies. It cannot add, remove, or reorder steps, or change assignments, activity status, or report history.
- New, non-duplicate suggestions are stored in the `rag_recommendations` table with before/after snapshots and generate an in-app `RAG_PROPOSAL` notification for the requesting CEO.
- Pending suggestions appear in the RAG Advisor with a summary and a before/after description for every field. **Accept & Apply** updates the workflow; **Reject** records the rejection. No workflow data changes before approval.
- RAG endpoints require the CEO identity header. Accepting a proposal checks that its target has not changed since analysis; stale suggestions are not applied. Existing activity and report history is preserved.
- `Base.metadata.create_all` creates the recommendation table on startup. Python compilation, JavaScript syntax checking, and isolated SQLite persistence checks passed; no live NVIDIA request was made.

## Database Compatibility Updates

- Renamed the task-name database column mapping from `Name` to `task_name` in `database.py` and `db.sql`.
- Updated task and blueprint persistence, report queries, notifications, and PERT serialization to read and write `task_name`.
- Extended login verification to accept legacy MD5 hashes and PBKDF2-SHA256 hashes with hexadecimal or Base64-encoded digests. Existing stored hashes are verified without being rewritten.
- Validated correct and incorrect passwords for both PBKDF2 digest encodings, retained MD5 verification, and rejected malformed hashes and excessive iteration counts.

## JavaScript Readability Improvements

The following updates were made to `frontend/script.js`:

- Replaced the short `$` DOM helper with the descriptive `getElementById` function.
- Removed the remaining `$` alias to avoid terse function names and improve documentation readability.
- Added a module overview at the start of the script describing the main areas:
  - Authentication
  - Navigation and theme
  - API data loading and rendering
  - Tasks, blueprints, reports, and notifications
- Renamed unclear variables and callback parameters to descriptive names.
- Replaced short API-response variable names such as `res` with `response`.
- Replaced short employee variables such as `e` with `employee`.
- Replaced short task variables such as `t` with `task`.
- Replaced short blueprint variables such as `b` and `bp` with `blueprint` or `blueprintSelect`.
- Replaced short step variables such as `s` with `step`.
- Replaced short report variables such as `r` with `report`.
- Replaced short dependency variables such as `t` with `token`.
- Replaced short select variables such as `sel` with `blueprintSelect` or `taskSelect`.
- Replaced short value variables such as `val` and `v` with `value`.
- Renamed `taskStatus` callbacks to `getTaskStatus`.
- Renamed `depWrap` to a clearer dependency-wrapper variable where dependencies are managed.
- Renamed dependency dropdown variables to `dependencySelect` where the code creates or retrieves the underlying select element.

## JSDoc Documentation Added

JSDoc-style documentation was added to the following major functions and utilities:

- `getElementById`
- `extractErrorText`
- `formatApiError`
- `showAlert`
- `apiFetch`
- `applyRoleVisibility`
- `enterWorkspace`
- `exitToLoginGate`
- `refreshAllData`
- `renderTasksAndPert`
- `renderMyTasks`
- `openStepCompletionReport`
- `addBlueprintStepRowToContainer`
- `collectStepsFromContainer`
- `saveBlueprintPayload`
- `ensureEmployeesLoaded`
- `escapeHtml`
- `getInitials`

The documentation identifies parameters, return values, and the purpose of each documented function where applicable.

## Preserved Behavior

The readability updates kept existing DOM element IDs, core workflow routes, and task, blueprint, report, PERT, and notification behavior intact.

## Validation

The JavaScript syntax check passes after the local-only updates:

```text
node --check frontend/script.js
```

The frontend assets live in `frontend/`.

## Local Runtime and Simplified Authentication

The core application runs locally without external tunnels, signed session cookies, session persistence, or CORS middleware. The NVIDIA RAG Advisor described above is an optional external AI integration.

### Removed Web, Session, and Online AI Components

- Removed ngrok process management (`_start_ngrok_tunnel`, `_stop_ngrok_process`, `NGROK_URL`) from `main.py`. Running `python main.py` now starts `uvicorn` directly on `127.0.0.1` using `PORT` (default `8090`).
- Removed `CORSMiddleware` and `WF_ALLOWED_ORIGINS` from `main.py`; the UI is served on the same origin by FastAPI.
- Removed `auth.py`, `wf_session` HTTP-only cookies, `WF_SESSION_SECRET`, `WF_COOKIE_SECURE`, `/auth/logout`, and `/auth/session`.
- Removed browser session persistence (`SESSION_KEY`, `saveSession`, `loadSavedSession`, `clearSession`, the `"Keep me signed in"` checkbox, `credentials: "same-origin"`, and the 15-minute session-restore timeout / `"Connection Time Out"` flow) from `frontend/script.js` and `frontend/index.html`.
- The earlier Hugging Face-based `rag_dss.py`, `/rag/ask`, offline environment flags, and AI Advisor view were removed. The current NVIDIA-backed `/rag/query` and CEO-approved RAG Advisor replace that implementation.

### Local Login and Acting CEO Resolution

- `POST /auth/login` in `main.py` validates the submitted email and password with `verify_password` (legacy MD5 or PBKDF2-SHA256 with hexadecimal or Base64 digests) and returns the employee profile JSON without setting any cookies.
- `frontend/script.js` holds `currentUser` in memory for the active page load and clears it on sign-out (`exitToLoginGate`).
- `apiFetch` sends the `X-Employee-Id` request header when `currentUser.emp_id` is present.
- `database.py` provides `get_acting_ceo`, which resolves the acting CEO from `X-Employee-Id` (checking `create_task=True`) or falls back to the first `create_task=True` employee in PostgreSQL when no header is supplied.
- CEO-scoped endpoints in `main.py`, `blueprints.py`, `activity.py`, `assignments.py`, and `reports.py` use `Depends(get_acting_ceo)`.

### Role Visibility

- The frontend `create_task` / `role` values control CEO-only UI visibility (`data-ceo-only="true"`).
- The demo accounts use MD5 hashes, while the login verifier also accepts PBKDF2-SHA256 hashes from existing databases.

## Database Password Hashing Update

The login verifier supports legacy MD5 and PBKDF2-SHA256 password hashes with hexadecimal or Base64-encoded digests.

### Password Hash Functions

The `database.py` module provides:

- `hash_password(plain_password)` — computes the 32-character hexadecimal MD5 digest (`hashlib.md5`) of the trimmed UTF-8 password.
- `verify_password(plain_password, stored_password)` — checks legacy MD5 digests or PBKDF2-SHA256 hashes with hexadecimal or Base64 digests using `hmac.compare_digest`.

### Login Changes

The `/auth/login` endpoint validates submitted credentials with `verify_password` and no longer rewrites stored hashes on login.

## Delete and Removal Confirmation Alerts

A reusable native confirmation dialog was added to `frontend/index.html` for destructive actions.

The confirmation dialog displays:

```text
Are You Sure You Want To Delete [item name]?
```

It includes a Cancel button and a specific confirmation button such as Delete, Remove, or Clear All.

The new `confirmDelete(itemName, details, actionLabel)` JavaScript helper returns a Promise that is resolved only after the user confirms the action.

Confirmation alerts now cover:

- Deleting a task.
- Deleting a blueprint.
- Deleting a report record.
- Clearing all notifications.
- Removing a step in a blueprint or task editor.
- Removing an assignee from a task or step assignment.

The existing task-delete dialog now uses the same clear confirmation wording.

Each destructive operation continues only after the user selects Delete or Remove. Closing or canceling the dialog prevents the operation.

## Project Readability and Documentation Pass

The project-owned Python modules were reviewed to improve readability and make the code easier to document:

- Added or improved module, class, and function docstrings across the backend modules.
- Replaced ambiguous local names with descriptive names in data processing, task summaries, dependency handling, and PERT scheduling.
- Clarified the PERT forward-pass and backward-pass comments, including the meanings of the schedule calculations.
- Renamed exception variables where needed without changing the existing error responses.
- Kept database columns, API response fields, request contracts, and frontend element identifiers unchanged during that readability pass.
- Fixed `test_queries.py` to use the shared `database.engine` rather than an undefined `engine` name.

The updates aim to improve maintainability without changing the existing application behavior.

## Secret and Static-File Exposure Mitigation

- Added a `.gitignore` file to exclude `.env` files, Python virtual environments and caches, logs, and common local editor/OS files.
- Moved `index.html`, `script.js`, and `style.css` into the dedicated `frontend/` directory as `frontend/index.html`, `frontend/script.js`, and `frontend/style.css`.
- Updated `main.py` to serve static files only from `frontend/`, rather than the project root. This prevents project-root files such as `.env` and backend Python modules from being served as frontend assets.

Python compilation and `node --check frontend/script.js` passed for the latest RAG changes. The workflow proposal and notification persistence was checked against an isolated SQLite database. No live NVIDIA request was made. Rotate any credentials that may have been exposed previously; `.gitignore` does not remove files already tracked or erase secrets from Git history.
