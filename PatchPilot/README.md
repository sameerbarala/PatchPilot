# PatchPilot

PatchPilot turns a GitHub bug issue into a narrowly scoped, tested code change and a pull request for a human maintainer. It targets small bugs in Python 3 repositories with pytest suites. The system never merges a pull request.

## Workflow

```mermaid
flowchart LR
  I[GitHub issue] --> P[Planner: locate and plan]
  P --> C[Coder: validated unified diff]
  C --> T[Tester: baseline and patched pytest in Docker]
  T -->|Failure, attempts remain| C
  T -->|Tests pass| R[Reviewer: independent audit]
  R -->|Revise, attempts remain| C
  R -->|Approve| PR[Commit branch and open PR]
  T -->|Docker unavailable or retry limit| F[Failed run with diagnostics]
  PR --> H[Human approve or reject]
```

The shared retry budget is at most three Coder attempts. The report's design caps model use at eight calls (Planner, reproduction test, up to three Coder and three Reviewer calls). Gemini usage metadata is required to continue past each agent step so the configured token budget can be enforced; PatchPilot does not estimate or invent token counts.

## Components

- **Frontend:** React, Vite, TypeScript, Tailwind CSS, React Router, Monaco diff viewer and Lucide icons.
- **Backend:** FastAPI, Pydantic, SQLAlchemy, SQLite and LangGraph.
- **Integrations:** PyGithub, GitPython, Gemini API and Docker SDK.
- **Persistence:** repositories, runs, agent executions, patches, test reports, pull requests and token usage are stored in SQLite.

## Run locally

Requirements: Python 3.11+, Node.js/npm, and Docker Engine/Desktop. Docker must be available to the backend for repository tests. Python 3.11 is required by the supported Gemini SDK.

1. Configure the backend:

   ```bash
   cd backend
   python3.11 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   cp .env.example .env
   # Set GITHUB_TOKEN and GEMINI_API_KEY in .env
   ```

2. Build the sandbox image and start the API:

   ```bash
   docker build -f ../docker/Dockerfile.sandbox -t patchpilot-sandbox:latest ..
   python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --timeout-graceful-shutdown 5
   ```

   API documentation is at `http://localhost:8000/docs`.
   Run without automatic reload. Cloning repositories creates Python files under `backend/workspaces`, and a reload can interrupt an active analysis.

3. Start the frontend in another terminal:

   ```bash
   cd frontend
   npm install
   npm run dev
   ```

   Vite proxies `/api` to `http://localhost:8000`.

## Configuration

Copy `backend/.env.example` to `backend/.env` and set:

| Variable | Purpose |
| --- | --- |
| `GITHUB_TOKEN` | Server-side GitHub token. For upstream repositories you cannot push to, allow fork creation (Repository creation: write plus Contents: read), and grant Contents: write on the fork and Pull requests: write to open the PR. Never sent to the browser or sandbox. |
| `GEMINI_API_KEY` | Server-side Gemini credential. |
| `LLM_MODEL` | Gemini model name; settings can select the model as well. |
| `GEMINI_FALLBACK_MODEL` | Optional alternative Gemini model. The backend switches after confirmed HTTP 503 rejections exhaust retries. The same Gemini key and run budget apply. |
| `TOKEN_BUDGET` | Default per-run prompt plus completion token limit. |
| `MAX_ATTEMPTS` | Retry cap; values are bounded to three. |
| `DATABASE_URL` | SQLAlchemy URL; SQLite is the initial default and PostgreSQL can be configured. |
| `DOCKER_TIMEOUT` | Maximum test duration in seconds. |
| `DOCKER_CPU_LIMIT`, `DOCKER_MEM_LIMIT` | Container CPU and memory limits. |
| `SANDBOX_IMAGE` | Prebuilt image used to run pytest. |
| `CORS_ORIGINS` | Comma-separated frontend origins. |

If GitHub, Gemini or Docker is not configured, the UI and API report that state. There are no sample repositories, synthetic issues, fake test results or mock PRs in live integration paths.

## API overview

- `GET /api/github/status`, `GET /api/github/repos`, `POST /api/github/validate-issue`
- `POST /api/analysis/start`, `GET /api/analysis/{id}/status`, `GET /api/analysis/{id}/events` (SSE)
- `GET /api/analysis/{id}/agents`, `/patch`, `/diff`, `/tests`, `/tokens`
- `GET /api/runs/`, `GET /api/runs/stats`, `GET /api/runs/{id}`
- `GET /api/pr/{run_id}`, `POST /api/pr/{run_id}/approve`, `POST /api/pr/{run_id}/reject`
- `GET/PUT /api/settings/`

## Security and limits

Generated diffs are checked for test-file edits, unsafe paths and patch size, then applied with `git apply --check`. Repository tests run only inside a disposable Docker workspace with networking disabled, a non-root user, resource limits, a timeout, dropped Linux capabilities, and no mounted credentials. If Docker is unavailable, execution stops; PatchPilot never runs repository code on the backend host.

Docker shares the host kernel and is not a perfect security boundary. Use a dedicated machine or stronger isolation for untrusted public repositories. The sandbox image includes pytest, common pytest plugins, and Hypothesis; it does not automatically install arbitrary repository dependencies. Dependency installation scripts are untrusted code too and require a separately designed, constrained preparation phase. Runs are bounded to Python and pytest workflows; human GitHub review is still required. GitHub and Gemini credentials must be supplied by the operator.

## Development checks

```bash
(cd backend && venv/bin/python -m pytest -q)
(cd frontend && npm run build)
```

The implementation phases and acceptance evidence are tracked in [`docs/implementation-plan.md`](docs/implementation-plan.md).
