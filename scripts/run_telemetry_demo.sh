#!/usr/bin/env bash
# Use the installed official OpenTelemetry Collector; run the local browser POC.
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHON_BIN="${PYTHON_BIN:-python3}"
OTELCOL_BIN="${OTELCOL_BIN:-otelcol}"
command -v "$OTELCOL_BIN" >/dev/null || { echo "Install the official OpenTelemetry Collector binary first; see README."; exit 1; }
"$PYTHON_BIN" -c 'from opentelemetry.sdk.logs import LoggerProvider' >/dev/null || { echo "Install requirements.txt first."; exit 1; }
export AURALIS_TELEMETRY_TOKEN="$("$PYTHON_BIN" -c 'import secrets;print(secrets.token_hex(24))')"
export AURALIS_OTEL_COLLECTOR=1
export PYTHONPATH=backend
log="$(mktemp)"
"$OTELCOL_BIN" --config platform/otel-collector.yaml >"$log" 2>&1 &
collector=$!
cleanup(){ kill "$collector" 2>/dev/null || true; rm -f "$log"; }
trap cleanup EXIT
for i in {1..30}; do
  if ! kill -0 "$collector" 2>/dev/null; then cat "$log"; exit 1; fi
  if grep -q 'Everything is ready' "$log"; then break; fi
  sleep 1
done
grep -q 'Everything is ready' "$log" || { echo "Collector did not become ready."; exit 1; }
echo "Open http://127.0.0.1:8000/proactive.html"
"$PYTHON_BIN" -m uvicorn app:app --host 127.0.0.1 --port 8000
