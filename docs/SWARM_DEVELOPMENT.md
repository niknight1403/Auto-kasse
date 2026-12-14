# CartPulse Autonomous Swarm – 3.0 foundation

This is a supervised development subsystem for the existing local pilot, not a claim that 100 development sprints have already executed. The Android connected pilot shows a new Entwicklung section. The backend stores run state in SQLite; no model, GitHub token or development computer is bundled into the APK.

## Local installation (no external paid model or hosting enabled)

On an existing trusted development computer use a dedicated clean HTTPS clone of niknight1403/Auto-kasse. Install Python dependencies in a virtual environment. Install and start Ollama locally with cloud features disabled (OLLAMA_NO_CLOUD=1 on the Ollama service), and manually install a local coding model that fits the machine. Prepare a local Docker engine, preferably rootless, and build the trusted test image once from the reviewed checkout. This downloads public dependencies; no paid services are required or configured. Electricity, local storage, model availability and any provider billing remain outside the software's control.

```sh
pip install -r requirements.txt
docker build -f Dockerfile.swarm-test -t cartpulse-swarm-test:local .
mkdir -p -m 700 "$HOME/cartpulse-proposals"
export CARTPULSE_SWARM_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
export CARTPULSE_SWARM_WORKER_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
export CARTPULSE_OPERATOR_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
PYTHONPATH=src uvicorn cartpulse.api:app --host 127.0.0.1 --port 8000
```

Keep these independent tokens private; do not commit them or enter the worker token in the phone. Start the worker in a separate terminal with the same worker token and reviewed checkout. Use the actual installed local model tag from Ollama, for example qwen2.5-coder:7b if installed and suitable. No model is downloaded by the worker.

```sh
PYTHONPATH=src python -m cartpulse.swarm_worker "$PWD" "$HOME/cartpulse-proposals" --model YOUR_LOCAL_MODEL_TAG
```

Connect the debug Android app over trusted USB with adb reverse tcp:8000 tcp:8000, choose Backend-Pilot öffnen, then Entwicklung. Enter the development token, goal and sprint limit (default 100). Click Start. The app creates ten role profiles and distributes the 100 sequential sprint slots round-robin. One trusted worker holds one renewable lease at a time; the ten roles are not ten concurrent independent model processes. Use Aktualisieren for real state. Pause/Stop revoke the active lease; the next checkpoint refuses further work or publication. An already-running model request or container is bounded by its timeout, and an external GitHub request already accepted cannot be undone. A worker interruption or failed candidate pauses the run, with at most three claims per sprint and at most two generation/test attempts per claim when repair is enabled. No automatic restart after a revoked lease. Stop and independently reconcile an uncertain publication before starting another run.

## Actual execution and evidence

The worker reads tracked Git blobs from a fixed approved repository and commit. Source context and writable candidate path are role-scoped. The local model returns a bounded proposal for one to three existing role-scoped files and a summary; no agent-controlled shell commands, workflow changes, token access, Git config edits or arbitrary URLs. The worker produces a content-addressed private JSON diff. It materializes a candidate source archive in a fresh directory, rejects symlinks and traversal, and runs the fixed Python regression suite in two separate non-root, read-only, resource-limited containers without network or host credentials. This is defense in depth, not a security certification. Never run this on a sensitive host with a privileged or remote Docker daemon. Android builds, browser checks, retail hardware and independent code review are not implied by those two Python runs.

PROPOSAL_READY means two local regression runs completed successfully and a private diff exists. It is not a verified integrated sprint. BLOCKED/PAUSED means there is no success to count. MERGED is reserved for a confirmed GitHub merge with four exact-head CI run IDs and passing local checks. A run containing any private proposals ends REVIEW_REQUIRED, not completed. The worker creates single-file proposals or coordinated private bundles of up to three existing files. Unmerged proposals may overlap or be based on the same revision. Review and integrate separately before treating those sprints as done. No autonomous execution of arbitrary agent commands.

## Optional scoped GitHub publication

The user's requested auto-merge flag is recorded, but low-risk Markdown documentation changes and the narrowly scoped arithmetic refactors described below can currently be auto-published. Payment and Security roles are excluded even for docs. All other executable code, Android sources, tests, workflows, credentials and fiscal/payment changes remain private proposals requiring independent review. This is an intentional first-stage safety boundary.

For documentation auto-merge only, explicitly enable CARTPULSE_SWARM_PUBLISH_ENABLED=1 in both the API and worker environment, and give the trusted worker a repository-scoped GitHub credential with contents/pull-request write and actions read access. Set CARTPULSE_SWARM_GITHUB_TOKEN only in the worker environment, never the API, APK, model context or test container. Start the worker with --publish-documentation. The worker fetches exact current main without modifying the checkout, creates immutable objects and a new swarm feature branch, opens a PR, waits for successful Python and Android push and PR workflows on its exact head, checks the single permitted Markdown file and unchanged base/head, optionally verifies the debug APK artifact, then requests merge using the expected head SHA. No force pushes, direct main writes, branch protection changes, paid runner changes, or new release tags. Configure strict required checks on main independently; the API does not provide an atomic base-SHA merge guard. External requests may be accepted just before a stop; recorded publication intent requires reconciliation, not blind retry. Never enable the publisher on an untrusted worker.

The pilot APK option verifies the existing Android CI debug artifact for an eligible PR; it does not create a new 3.0 release for every sprint. The 3.0 pilot release is a separately reviewed control-plane package; per-sprint APK artifacts do not create new product releases. Real model inference and actual GitHub publication require the user's configured local runtime and scoped credential; CI exercises the HTTP contracts with fixtures, and executes real isolated Python candidate tests and mobile browser controls.

## Independent code review (3.0 incremental stage)

The trusted worker can now perform a deterministic, non-executing source review of src/cartpulse/economics.py, limited to Backend role proposals. Only a single integer arithmetic expression assigned to carts, staff_seconds, net or cumulative inside calculate_roi may change. The reviewer parses both complete sources, compares their ASTs outside the one expression, and proves algebraic equality using bounded exact integer polynomial normalization. Function calls, arbitrary attributes, new imports, powers, changed outputs, changed money semantics, workflow/test modifications and all other executable paths cannot pass this policy. This is not a general code reviewer or human review; the allowed expressions operate on the existing validated integer inputs. Comments are not semantically reviewed.

Two isolated Python runs include a separate Fraction-based ROI oracle over 516 deterministic scenarios and explicit escape/regression tests. CI also runs a real reviewed executable candidate in two containers. The publisher independently fetches the original source at the exact base commit and repeats the symbolic proof, binding its result to both source hashes. It requires readable strict main branch protection, required status checks and enforced administrator restrictions with force-push disabled before publishing and again before merge. The repository setting is not modified automatically. Missing protection/read permission, stale source, failed checks or missing APK cause a block. This is defense in depth; it does not establish a general proof of secure software or rule out all privileged GitHub bypasses.

To enable this narrow additional scope, set CARTPULSE_SWARM_CODE_PUBLISH_ENABLED=1 in API and worker, configure the previously described scoped publisher with read access to branch protection, and add --publish-safe-code to --publish-documentation. Without this explicit flag, the worker continues to keep executable proposals private. The user's requested auto-merge setting alone never overrides the publication scope. The controller displays configured capability, not a live attestation of GitHub protection or worker connection. Multi-file bundles can be generated and tested as a unit, but cannot be auto-merged. Independent semantic acceptance and production release remain separate work.

## Coordinated workspace and evidence memory

The 100 slots are divided into ten deterministic waves, each with a phase and role-specific objective. The worker receives up to twelve recent recorded outcomes from the same CartPulse SQLite database across development runs. Memory contains only role, sprint number, state, source and proposal digests, bounded file paths and recorded merge SHA if present. It deliberately omits free-form model messages, source bodies and credentials. It is not a new verification of remote Git state. The original source is read again for each proposal. No other repository's database is imported.

A proposal may replace one to three existing files in its supplied role context. The combined replacement limit is 60 KB, with 24 KB per file. Duplicate, unchanged, out-of-context, traversal and protected paths are rejected. All candidate changes are materialized together in one disposable workspace, then tested in two separate isolated containers. The original checkout stays unchanged. A schema-2 content-addressed JSON bundle stores the run ID, combined diff and local evidence for review. Multi-file bundles remain private even when auto-merge is requested; the publisher still accepts only the previously approved single-file scopes. No new files, arbitrary commands, merged workspace accumulation or simultaneous agents are enabled. The Android connected dashboard shows wave, phase, changed paths and local evidence history. CI includes real two-file container regression runs and tests of memory continuity and publication rejection.

## Worker runtime readiness

The worker now rechecks the local Ollama model inventory and the actual Docker image before claiming any sprint. Missing local model or sandbox blocks claims and reports the reason. The controller stores only the most recent authenticated worker report; the dashboard distinguishes no report, a stale report and recent reported prerequisites. Idle reports expire after 30 seconds; working reports expire after 240 seconds, with checkpoints refreshing presence. This does not independently attest a remote computer, test model generation or guarantee the runtime remains available between probes. The worker and controller still require a separately running local computer, and the ten roles remain sequential. The existing queue can be created without a worker, but queued work is not counted as completed.

## Inspected portfolio sources

The following sources were inspected on the user's GitHub main branches. CartPulse uses newly written Python adaptations of selected design principles, not copied whole projects or a claim that their services are deployed.

- Agentforge2, README.md and server/completion-state.mjs (blob 87c52b69d18f2a81b6a1ed1351ec9771b1fe2e21): never equate unfinished work with completed status; explicit pause and PR-only integration.
- Free-Route-hunter, README.md and route_hunter_runner.py (blob 32a51c31f9f45f02d5c37e53760bda7d0da32cc5): bounded retries and fail-closed routing principles. No external provider routes imported because zero external inference cost cannot be guaranteed.
- VillaComputer, README.md and worker/worker.py (blob adabef731c158c476d778b534af7765943c9613d): isolated worker, bounded workspace and private credentials. Separate enrollment implementation not imported.
- OpenHands-Devbox, README.md and scripts/free_route_hunter.py (blob b564ee2debbd383a43f1293f06960a841fb5becf): real phased work, approved target repo, PR-only publication and explicit route failure. No paid remote OpenHands runtime imported.
- Nexusforge README.md: local Ollama-first policy and explicit remote opt-in; no Go server duplication.
- villaforge-werkzeug-schmiede README.md: fixed project-owned gates, no execution of arbitrary declared scripts; no dependency on Node introduced.

Remaining: independent review and safe publication for substantive executable changes, dependency-aware scheduling and merged workspace accumulation, actual local model and worker run, device acceptance, live terminal integration, native Android development screens, production release gates. Do not equate this foundation or software CI with completed retail production readiness.
