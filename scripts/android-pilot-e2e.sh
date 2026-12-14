#!/usr/bin/env bash
set -euo pipefail
tmp="$(mktemp -d)"
export CARTPULSE_DB="$tmp/android.sqlite3"
export CARTPULSE_OPERATOR_TOKEN="android-ci-test-only-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
export CARTPULSE_ENABLE_STRIPE_TEST=0
export CARTPULSE_SWARM_TOKEN="android-ci-swarm-only-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
export PYTHONPATH=src
unset CARTPULSE_CATALOG_FILE
python -m uvicorn cartpulse.api:app --host 127.0.0.1 --port 8000 >"$tmp/server.log" 2>&1 &
server=$!
cleanup(){
  adb reverse --remove tcp:8000 || true
  kill "$server" 2>/dev/null || true
  wait "$server" 2>/dev/null || true
  cat "$tmp/server.log"
  rm -rf "$tmp"
}
trap cleanup EXIT
for i in $(seq 1 50); do
  if curl --fail --silent http://127.0.0.1:8000/api/health; then break; fi
  kill -0 "$server"
  sleep 0.2
done
curl --fail --silent http://127.0.0.1:8000/api/health
adb reverse tcp:8000 tcp:8000
gradle --no-daemon :app:connectedDebugAndroidTest
