# CartPulse AI 3.0.0 – Autonomous Swarm Pilot 1

**PRE-RELEASE / supervised local evaluation only. Not a production POS. No real sales, fiscal receipts or gate actuation.**

This release candidate consolidates the independently reconstructed Android app and Python backend, sensor-integrity checks, read-only serial scale adapter, merchant catalog import, transaction journal, opt-in Stripe test PaymentIntent preparation, non-fiscal test documents, responsive dashboard, local Android WebView pilot, inventory forecasts, store-scoped ERP snapshots, commercial enrollment registry and SQLite backup/recovery. The 2.1 increment adds local multi-camera crop acquisition, pose calibration and triangulation, trainable CPU-based HOG/color localization, cross-camera candidate association, session-disjoint dataset evaluation, stationary cart camera/scale reconciliation, read-only hardware preflight, Stripe test reader status and provider-confirmed test cancellation, and a non-fiscal audit export. These are pilot software components, not a validated full-cart retail detector. Synthetic and unverified input must never be treated as real sales.

## Installation

1. Download the source or backend archive and verify SHA256SUMS against the downloaded files. The APK is debug-signed, not production-signed; do not overwrite or uninstall an existing production app.
2. On a trusted computer with Python 3.11, install requirements in a virtual environment and run:

```sh
export CARTPULSE_OPERATOR_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
PYTHONPATH=src uvicorn cartpulse.api:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000. Alternatively use the included Docker Compose configuration with the private token exported. Do not expose this service publicly. For the Android debug app use a trusted USB-debugging connection and adb reverse as described in ANDROID_PILOT.md. The APK does not contain a standalone backend.

3. Select a synthetic cart, inspect the result, enter the local operator token, create an unpaid pilot transaction and retrieve its test document. Test flagged carts in the operator queue. Never use these documents for accounting.
4. Consult MERCHANT_CATALOG.md, HARDWARE_SCALE.md, RETAIL_INTELLIGENCE.md, ENTERPRISE.md, COMMERCIAL.md and RECOVERY.md for optional local workflows.

## New 2.1 hardware evaluation

The source and backend archives include requirements-camera.txt. Install it separately on the local pilot computer to use the hardware CLIs; the default Docker API remains lightweight and does not access cameras or serial devices. Read CAMERA_CAPTURE.md, CAMERA_GEOMETRY.md, LOCAL_DETECTOR.md, CROSS_CAMERA_ASSOCIATION.md, DATASET_EVALUATION.md, LIVE_SENSOR_FUSION.md and HARDWARE_DIAGNOSTICS.md. Use actual measured intrinsics, poses, reference loads and independently labeled product data. Capture only authorized controlled areas without people. The stationary fusion output always requires operator review; it cannot create a payable transaction. Hardware CLI output is not integrated into the Android UI. STRIPE_TEST.md documents optional reader diagnostics and test cancellation; FISCAL_AUDIT.md documents the protected non-fiscal export. No merchant hardware, provider credentials or real retail training set is included.

## Autonomous Swarm (3.0)

The connected Android WebView and responsive dashboard include the Entwicklung development center, with ten sequential specialist roles, a persistent queue of up to 100 sprints, start/pause/resume/stop, project evidence memory, bounded one-to-three-file proposals, two isolated Python regression runs, limited repair, optional documentation and narrowly reviewed ROI arithmetic publication, and local worker readiness reports. See SWARM_DEVELOPMENT.md for the actual runtime setup. The APK contains neither the backend nor a running Ollama model or Docker engine.

For development execution, use a dedicated trusted Git checkout at the released tag, not merely an unpacked source archive. Install and start local Ollama with cloud disabled, install an appropriate local model, build Dockerfile.swarm-test and start the separately configured worker. Separate development and worker tokens are required. No cloud model, paid hosting, concurrent ten-agent execution, general executable auto-merge or completed 100-sprint run is supplied. The backend archive includes the sandbox build definition and tests; the source archive does not contain Git history.

The release CI additionally exercises the actual Android WebView development controls and actual backend container control lifecycle. Neither these tests nor a recent worker readiness report establishes successful local model inference or physical retail acceptance.

## Publication gate

The Pilot prerelease workflow runs automatically after successful trusted main push verification workflows, or may be manually dispatched on main. It skips publication while either exact-commit check is missing, when main has advanced, or when the release tag already exists. It requires successful Android (build and emulator) and Python (API and desktop/mobile Chromium) push workflows for that exact commit. It packages the verified debug APK, verifies its signing certificate and Android package/version metadata, archives the tracked sources and backend/web files, calculates asset checksums, and smoke-tests a freshly built Docker image before publishing an explicitly marked prerelease. It refuses to overwrite an existing tag. CI and workflow results must be inspected; this document alone is not evidence that the gate passed.

## Production blockers

- Representative retail training/holdout data and measured full-cart accuracy, physical camera/scale calibration, synchronized exposures and independent safety acceptance.
- Authenticated merchant/device identities, full tenant isolation, systemwide entitlement enforcement, secure remote transport and independent security review.
- Authorized test reader and test-key verification, card collection, actual payment/refund/reconciliation flow and payment acceptance.
- Certified TSE integration, applicable fiscal exports and legally reviewed receipt and tax behavior.
- Real ERP mappings, actual retailer pilot and independently measured operational benefit.
- Production signing, device acceptance and release governance.

No real merchant data or payment credentials are included. No actual sales, fees or pilot customer contracts are claimed.
