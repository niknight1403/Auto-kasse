# Auto-kasse – CartPulse Gate
## Recovery 1.1.0
Independent, maintainable Android reconstruction based on the supplied CartPulse Gate 1.0 debug APK. This is **not** the recovered original source, not a production POS and not a replacement for a certified payment/fiscal or gate controller.

- Mobile Android cart with manual item entry, integer-cent totals and weight comparison.
- Explicit test-only payment, inspection and gate decisions; any cart change invalidates test approval.
- Local test journal, no real payments, no physical gate commands and no network permissions.
- Java 17, Android SDK 35, min SDK 26, application ID com.cartpulse.gate.
- GitHub Actions compiles the domain tests and builds a debug APK; a successful CI result must be verified separately.

Build: install JDK 17, Android SDK 35 and Gradle 8.11.1, then run `gradle :app:assembleDebug`.
Run domain tests: `mkdir -p out && javac --release 17 -d out app/src/main/java/com/cartpulse/gate/Checkout.java tests/CheckoutTest.java && java -cp out com.cartpulse.gate.CheckoutTest`.

See [APK audit](docs/APK-AUDIT.md). The original binary, credentials and signing key are not published. An in-place installation over the original requires its signing key; do not uninstall a production app without backing up data. Backend contract, hardware, real payment, receipt/fiscal compliance, barcode scanning and full original feature parity remain unverified or unimplemented.

## CartPulse Python Pilot 1.2.0
Local-only dual-view pilot: sensor-fusion checkout and executive dashboard. No real payment, gate commands, TSE or camera driver. Sample prices and simulated data are not production receipts.

```sh
python -m venv .venv
# activate the environment
pip install -r requirements.txt
PYTHONPATH=src python -m pytest -q tests/test_pilot.py
PYTHONPATH=src python -m uvicorn cartpulse.api:app --host 127.0.0.1 --port 8000
```
Open http://localhost:8000 on the device running the server. Or run `docker compose up --build`. See docs/PILOT.md.
