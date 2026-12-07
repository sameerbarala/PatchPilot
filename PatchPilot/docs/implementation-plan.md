# PatchPilot implementation plan

## Planning policy

```json
{
  "planning": "deep",
  "context_depth": "dependency",
  "verification_depth": "impact",
  "delegation": "none",
  "reason_codes": ["multi-phase", "security-sensitive-execution", "external-integrations"]
}
```

## Source requirements

The 14-page report defines PatchPilot as a Python 3 / pytest repair workflow for small,
well-defined GitHub issues. Its core constraints are four structured agents, LangGraph
conditional routing, a shared maximum of three Coder attempts, an eight-call upper
bound, Docker-only test execution with networking disabled, token-budget enforcement,
and a human approve/reject gate. The report explicitly excludes automatic merging
and calls out that ordinary Docker containers are not perfect security boundaries.
This implementation follows the requested React/Vite frontend in place of the
report's Streamlit prototype.

## Phased work and acceptance evidence

1. **Foundation:** inspect the existing project, preserve its modular FastAPI,
   SQLAlchemy, LangGraph and React structure, and document configuration and limits.
   Verify with backend tests and a production frontend build.
2. **Frontend:** connect every page to the API, show explicit empty/configuration/error
   states, and synchronize run status through SSE plus persisted status refresh.
   Verify with TypeScript/Vite build.
3. **GitHub:** require a real configured token, validate real issue/repository access,
   clone the selected repository, and only create a branch/PR after verification.
   Never show fixture data as live data.
4. **Agents and graph:** require valid structured model responses, maintain isolated
   role prompts, validate patches mechanically, enforce the shared retry and token
   budgets, and persist measured usage only.
5. **Sandbox:** run code only inside Docker using fresh disposable copies, no network,
   no credentials, non-root user and resource/time limits. Fail closed when Docker is
   unavailable.
6. **PR and human gate:** push the validated diff to a per-run branch and open a PR;
   approval records human acceptance, rejection closes the PR, and no merge endpoint
   is implemented.
7. **Polish and documentation:** preserve complete run/agent/test/token history and
   document remaining integration requirements and container limitations.

## Progress and remaining verification

- **Foundation:** existing modular app retained; this plan and setup/security README added.
- **Frontend:** all requested page routes retained; API errors are surfaced, fabricated
  starter values removed, repository file-tree inspection is wired to GitHub API, and
  per-run provider-measured token usage is visible in the workspace.
- **GitHub:** issue URLs are host-validated, real issue/repository access is required,
  issue/repository mismatch is rejected, clone credentials are scrubbed from local
  remotes, and the PR flow commits the validated diff on a run-specific branch.
- **Agents/graph:** malformed outputs fail closed, source context is constrained to
  small in-repository Python files, test edits/path traversal are rejected, structured
  agent events and run stages persist, retry and token-budget routing are bounded.
- **Sandbox:** source is copied into fresh disposable directories; Docker runs with
  networking disabled, no credentials, non-root UID, read-only root FS, dropped
  capabilities, process/CPU/memory/time limits. Existing baseline suite and a validated
  reproduction test are run in Docker. Missing Docker prevents analysis start.
- **Verification:** 29 backend tests pass with Docker enabled; Python compileall passes;
  frontend production build passes. Docker Desktop was started, the sandbox image built,
  and the full patch, reproduction, baseline-failure comparison and no-network test
  passed inside real containers. The Python Docker SDK resolves the active Docker context
  on macOS. GitHub authentication is verified for the configured account. The current
  Gemini SDK and structured JSON request reach the API; the selected model returned a
  temporary `503 UNAVAILABLE` during verification, so successful model generation and
  measured provider usage are still unverified. The accessible GitHub account currently
  lists a Java repository, outside the supported Python/pytest scope.
- **Outstanding:** provide access to a Python/pytest GitHub repository and its issue URL,
  then complete a full run and inspect the generated PR and human reject/approve actions.
  Retry the Gemini call once model capacity is available. Sandbox dependency installation
  remains intentionally unsupported: the image includes pytest but does not run arbitrary
  repository installation scripts.
