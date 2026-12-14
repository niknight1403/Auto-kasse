# CartPulse AI / Auto-kasse

## 2.0.0-pilot.1 – local retail pilot release candidate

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

### Verification and releases

GitHub Actions verifies Python regressions, Chromium browser flows, Android build/lint and Android emulator integration. The automated (also manually dispatchable) Pilot prerelease workflow verifies successful checks on the exact main commit, packages tested artifacts, verifies APK signature and checksums, and runs an actual Docker smoke test. Only a local pilot prerelease is supported. See the release checklist for remaining production blockers; a candidate version or successful software CI is not production certification.

All pilot prices, plans and synthetic metrics are illustrative. No live payment, certified fiscal receipt, real full-cart recognition, certified hardware or physical gate control is provided.
