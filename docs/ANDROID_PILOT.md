# Sprint 10 – Android connected pilot

Android 3.0.0-pilot.1 (versionCode 6) retains the native offline test checkout and adds a debug-only backend pilot screen. The screen runs the actual local responsive CartPulse dashboard in a restricted Android WebView, not a mock backend. Release builds cannot launch the connected screen. No new production native payment, barcode scanner, fiscal or hardware adapter is claimed.

Start the backend on a trusted development computer:

```sh
pip install -r requirements.txt
export CARTPULSE_OPERATOR_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
PYTHONPATH=src uvicorn cartpulse.api:app --host 127.0.0.1 --port 8000
```

With a trusted USB-debugging connection, run `adb reverse tcp:8000 tcp:8000`, install the debug APK, and select Backend-Pilot öffnen. Enter the locally configured operator token only in the trusted local dashboard. Do not expose port 8000 to public networks. Remove the reverse mapping with `adb reverse --remove tcp:8000` after testing.

The debug network configuration permits cleartext loopback only. The WebView restricts navigation and requested resources to http://127.0.0.1:8000, disables file/content access and mixed content, uses no JavaScript-native bridge, and disables cookies and DOM storage. A trusted local backend is required; this is not authenticated TLS or a hardened production device management solution. No production merchant credentials should be used. The existing offline test payment is still a simulation and never a real payment.

CI adds Android instrumentation tests on an API 35 emulator with a real Uvicorn process, isolated SQLite storage and adb reverse. The tests exercise backend health, a synthetic cart, transaction creation, test receipt retrieval, flagged cart blocking and URL restrictions. The Swarm test additionally exercises 100-slot queue creation, ten role profiles, pause/resume/stop, persistent state and honest disconnected-worker status using a separate test-only token. The UI tests operate on WebView DOM elements via evaluateJavascript; they are not physical touchscreen, hardware or payment acceptance. Browser CI remains independent. Debug APK build and emulator success must both be verified before merge. Production signing, native connected experience, secure remote backend and real store acceptance remain open.
