# CartPulse AI / Auto-kasse

## 3.0.0-pilot.1 – autonomous swarm pilot release candidate

Independent reconstruction of the supplied CartPulse Gate APK plus a local Python backend. This is not the recovered original source, not a production POS, and not authorized to charge customers or operate physical barriers.

### Quick start

```sh
python -m venv .venv
# Activate the virtual environment before installing dependencies.
pip install -r requirements.txt
export CARTPULSE_OPERATOR_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
PYTHONPATH=src python -m uvicorn cartpulse.api:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000. Alternatively run `docker compose up --build` with private environment variables. Keep the service on a trusted local machine. No public deployment is supported.

Android: Java 17, Android SDK 35, Gradle 8.11.1; `gradle :app:assembleDebug`. See [Android pilot](docs/ANDROID_PILOT.md) for the debug-only backend connection over adb reverse. The native offline test checkout remains available. The app uses a network permission for the local debug pilot. The original signing key is not available; installing over the original APK may fail.

### Documentation

- [Pilot scope](docs/PILOT.md) and [original APK audit](docs/APK-AUDIT.md)
- [Release candidate and installation](docs/RELEASE_PILOT.md)
- [Vision baseline](docs/VISION.md), [sensor integrity](docs/SENSOR_INTEGRITY.md), [serial scale](docs/HARDWARE_SCALE.md)
- [Merchant catalog](docs/MERCHANT_CATALOG.md), [transactions](docs/TRANSACTIONS.md), [Stripe test adapter](docs/STRIPE_TEST.md), [test documents](docs/PILOT_RECEIPTS.md)
- [Checkout interface](docs/CHECKOUT_UI.md), [retail planning](docs/RETAIL_INTELLIGENCE.md), [ERP interchange](docs/ENTERPRISE.md), [commercial pilot](docs/COMMERCIAL.md), [recovery](docs/RECOVERY.md)

### Local hardware evaluation (optional)

Install the additional CPU-only dependencies with `pip install -r requirements-camera.txt` on a trusted local pilot computer. Hardware modules are standalone CLIs, not an Android camera SDK or public service.

- [Camera capture](docs/CAMERA_CAPTURE.md), [camera geometry](docs/CAMERA_GEOMETRY.md), [local object detector](docs/LOCAL_DETECTOR.md)
- [Cross-camera association](docs/CROSS_CAMERA_ASSOCIATION.md), [dataset and evaluation](docs/DATASET_EVALUATION.md)
- [Stationary sensor fusion](docs/LIVE_SENSOR_FUSION.md), [hardware preflight](docs/HARDWARE_DIAGNOSTICS.md), [non-fiscal audit](docs/FISCAL_AUDIT.md)

### Autonomous Swarm development (optional local worker)

The connected Android/WebView dashboard now has a development tab with ten role profiles, a persistent 100-sprint queue and start/pause/resume/stop. A separately launched local Ollama worker generates bounded candidate changes, tests them twice in an isolated prebuilt container and optionally merges documentation and explicitly enabled algebraically equivalent ROI arithmetic refactors after independent review and exact-head GitHub checks. All other executable changes require independent review. Project memory records previous evidence, bounded multi-file proposals are tested together, and runtime status shows recent worker preflight reports. This pilot does not include an active model runtime, unrestricted code auto-merge or 100 completed development sprints. See [Swarm operation](docs/SWARM_DEVELOPMENT.md).

### Verification and releases

GitHub Actions verifies Python regressions, Chromium browser flows, Android build/lint and Android emulator integration. The automated (also manually dispatchable) Pilot prerelease workflow verifies successful checks on the exact main commit, packages tested artifacts, verifies APK signature and checksums, and runs an actual Docker smoke test. Only a local pilot prerelease is supported. See the release checklist for remaining production blockers; a candidate version or successful software CI is not production certification.

All pilot prices, plans and synthetic metrics are illustrative. No live payment, certified fiscal receipt, real full-cart recognition, certified hardware or physical gate control is provided.
