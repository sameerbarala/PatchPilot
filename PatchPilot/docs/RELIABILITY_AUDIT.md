# PatchPilot reliability audit

## Architecture map

The current execution path is:

1. `POST /analysis/start` validates the GitHub issue and the configured GitHub, Gemini, and Docker integrations.
2. `WorkflowService` clones the repository into a run-specific workspace, detects the supported repository profile, retrieves the issue comments, and builds compact file-tree and Python-signature context.
3. The LangGraph workflow runs Planner → Coder → Tester → Reviewer. Tester creates a reproduction test once per run, runs the untouched baseline, applies each candidate to a fresh copy, and runs the tests. Test or review feedback is passed to Coder within the bounded attempt budget.
4. Only a passing test result and an approved review can reach PR creation. GitHub writes a dedicated branch and opens a PR; PatchPilot does not merge it.
5. Agent runs, patches, test summaries, token measurements, and PR state are persisted through SQLAlchemy. SSE broadcasts live events.

## Confirmed reliability and security problems

- The old pytest classifier inferred counts and failures from stdout text. Exception text in a passing test could be confused with a failure, and dots in logs were not reliable test counts. This also obscured actual assertion differences.
- Baseline and candidate outcomes were not compared by test identifier. Pre-existing failures could be repeatedly sent to Coder as new regressions.
- Docker/setup failures could enter the same retry edge as source-code failures and consume Coder attempts.
- JUnit XML used the host temporary directory in its container command. With the read-only container root, pytest could finish executing tests but fail while writing its report. This was reproduced in the Docker integration test and fixed by writing to `/workspace/.patchpilot-junit.xml`.
- Attempt copies followed repository symlinks, potentially copying files outside the checkout into the mounted sandbox. Attempt copies now preserve symlinks, and source-context capture rejects resolved paths outside the checkout.
- An exception before an agent recorded its result could leave the run with no failed-agent record or useful SSE failure event. Workflow exceptions now persist a stage-specific failed execution and broadcast a redacted error.
- Agent outputs were indexed directly in several agents. Missing fields could cause unhelpful `KeyError`s. Planner, Coder, Tester, and Reviewer outputs are now validated against Pydantic models before use.
- The GitHub-client fallback branch in `WorkflowService` referenced the client before initializing it. Client initialization now precedes URL fallback parsing.
- The test-results page showed sample counts and a fabricated passing log when a run had no report. Missing results now display as unavailable, never as success.
- Prior Issue #124 artifacts included actual candidate regressions, including a closure over Python's cleared exception variable, and malformed reproduction tests. These were not just exception words in output. The Tester now uses structured reports and the prompts require tests to be grounded in repository behavior rather than issue-specific assumptions.

## Implemented changes

- Pytest test status and counts now come from JUnit XML plus the process exit code. Failure node IDs, error node IDs, and assertion details are preserved. Arbitrary stdout/stderr words do not mark a test failed.
- Baseline test failures are compared against candidate test IDs. New failures and new errors are passed to Coder as actionable feedback; unchanged baseline failures do not count as regressions.
- Docker availability, execution timeout, missing report, no-tests, runner/setup, and baseline dependency failures stop as test-environment outcomes instead of consuming Coder retries.
- Docker output is capped at 500 KB per stream while retaining the tail, and a truncation flag is recorded. Docker exceptions include bounded diagnostics with configured credentials redacted.
- Candidate attempts use fresh copies with symlinks preserved. Reviewer receives bounded original and modified source context, the exact diff, baseline results, and candidate test IDs.
- Agent outputs are schema-validated. Workflow-level failures are associated with the failing stage, recorded in `AgentExecution`, redacted, and broadcast to SSE.
- Gemini transient errors use bounded exponential backoff with jitter. Malformed, truncated, or schema-invalid JSON gets one correction request, and provider-reported token usage and LLM call counts are accumulated across both calls.
- Reviewer outcomes now distinguish APPROVE, REVISE, and UNABLE_TO_VERIFY. Only findings marked blocking are sent as mandatory Coder feedback; contradictory or non-actionable revisions stop safely instead of looping.
- Static repository detection records language, dependency manifests, package manager, pytest configuration, test files, likely instruction files, and CI workflows. Current supported execution remains Python plus pytest; unsupported profiles fail before agent calls with an explicit reason.
- Frontend test-result states no longer invent counts or a successful terminal log.
- Issue-specific configuration assumptions were removed from shared agent prompts. Expected behavior must come from the issue and the repository's existing contract.

## Verification evidence

- Initial backend baseline before changes: 62 passed, 1 skipped.
- Focused structured-result, retry-routing, schema-validation, symlink, and repository-profile tests passed.
- Docker end-to-end integration passed with local Docker access. Its fixture includes an intentional baseline failure and a network-disabled assertion; the patched run correctly passed the reproduction test while retaining the pre-existing failure.
- Final complete backend suite with Docker available: 94 passed.
- Frontend `npm run build` passed (`tsc -b` and Vite production build).
- `python -m compileall -q app` passed.

## Remaining limits

- The sandbox currently supports Python 3.11 and pytest. It does not install arbitrary repository dependencies because test containers have networking disabled. A project requiring packages absent from the sandbox image will be reported as an environment/dependency failure; there is no dependency-preparation image flow yet.
- Detection records `README.md`, `CONTRIBUTING.md`, `AGENTS.md`, and CI workflow paths, but does not yet read and enforce all repository-specific instructions or reproduce CI setup commands.
- Non-Python repositories, non-pytest test runners, multi-language changes, and build-only projects are not supported by the execution pipeline.
- SSE events are in-memory and do not replay after reconnect. Persistent database state remains available through the run APIs, but durable event replay is not implemented.
- Successful intermediate LangGraph nodes are stored in the database, but there is no checkpoint-based resume after process restart.
- No 18-case before/after benchmark has been run. There is no checked-in baseline benchmark corpus yet; the deterministic tests added here cover confirmed regressions and core failure classifications only. No issue-resolution rate or cost improvement is claimed.
- Live Gemini and GitHub end-to-end tests were not run; they require configured external credentials. The Docker test did not contact GitHub or create a pull request.
