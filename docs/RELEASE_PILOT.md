# CartPulse AI 2.0.0 – Local Pilot 1

**PRE-RELEASE / supervised local evaluation only. Not a production POS. No real sales, fiscal receipts or gate actuation.**

This release candidate consolidates the independently reconstructed Android app and Python backend, sensor-integrity checks, read-only serial scale adapter, merchant catalog import, transaction journal, opt-in Stripe test PaymentIntent preparation, non-fiscal test documents, responsive dashboard, local Android WebView pilot, inventory forecasts, store-scoped ERP snapshots, commercial enrollment registry and SQLite backup/recovery. The vision baseline is not a full-cart object detector. Synthetic and unverified input must never be treated as real sales.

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

## Publication gate

The Pilot prerelease workflow runs automatically after successful trusted main push verification workflows, or may be manually dispatched on main. It skips publication while either exact-commit check is missing, when main has advanced, or when the release tag already exists. It requires successful Android (build and emulator) and Python (API and desktop/mobile Chromium) push workflows for that exact commit. It packages the verified debug APK, verifies its signing certificate, archives the tracked sources and backend/web files, calculates asset checksums, and smoke-tests a freshly built Docker image before publishing an explicitly marked prerelease. It refuses to overwrite an existing tag. CI and workflow results must be inspected; this document alone is not evidence that the gate passed.

## Production blockers

- Real multi-camera product recognition and accuracy benchmarks on representative store data, physical scale calibration and safety acceptance.
- Authenticated merchant/device identities, full tenant isolation, systemwide entitlement enforcement, secure remote transport and independent security review.
- Authorized provider terminal registration, real payment/refund/reconciliation flow and payment acceptance.
- Certified TSE integration, applicable fiscal exports and legally reviewed receipt and tax behavior.
- Real ERP mappings, actual retailer pilot and independently measured operational benefit.
- Production signing, device acceptance and release governance.

No real merchant data or payment credentials are included. No actual sales, fees or pilot customer contracts are claimed.
