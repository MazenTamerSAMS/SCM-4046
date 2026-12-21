#!/usr/bin/env bash
# Start both services as local processes, run the full API demo (with a live WebSocket
# watcher on the same connection), then stop everything. Development use only.
#   ./scripts/e2e_local.sh
set -u
cd "$(dirname "$0")/.."
export JWT_SECRET="${JWT_SECRET:-$(python3 -c 'import secrets; print(secrets.token_hex(32))')}"
LOGS="${LOGS:-$(mktemp -d)}"
PIDS=()
cleanup() { for p in "${PIDS[@]}"; do kill "$p" 2>/dev/null; done; wait 2>/dev/null; }
trap cleanup EXIT

(cd availability-service && GRPC_LISTEN=127.0.0.1:50051 exec python3 -m availability_service.server) \
  >"$LOGS/availability.log" 2>&1 </dev/null & PIDS+=($!)
(cd loan-service && AVAILABILITY_ADDR=127.0.0.1:50051 exec python3 -m uvicorn loan_service.main:create_app \
  --factory --host 127.0.0.1 --port 8080) >"$LOGS/loan.log" 2>&1 </dev/null & PIDS+=($!)

for _ in $(seq 1 40); do curl -fs http://127.0.0.1:8080/health >/dev/null 2>&1 && break; sleep 0.25; done
curl -fs http://127.0.0.1:8080/health >/dev/null || { echo "loan service failed to start"; cat "$LOGS/loan.log"; exit 1; }
echo "services up; logs in $LOGS"

WS_TOKEN="$(python3 scripts/make_token.py --role member --sub ws-watcher)"
timeout 20 python3 scripts/ws_client.py --token "$WS_TOKEN" --resource 4046-R1 --events 3 >"$LOGS/ws.out" 2>&1 </dev/null &
WS_PID=$!
sleep 1

BASE=http://127.0.0.1:8080 ./scripts/demo_api.sh
wait "$WS_PID" 2>/dev/null
printf '\n=== WebSocket console client (one open connection, subscribed to 4046-R1) ===\n'
cat "$LOGS/ws.out"

# ---- Task 2b evidence: stop Service B and prove Service A refuses to report success
ADMIN="$(python3 scripts/make_token.py --role admin)"
MEMBER="$(python3 scripts/make_token.py --role member --sub carol)"
COUNT_BEFORE="$(curl -s http://127.0.0.1:8080/loans -H "Authorization: Bearer $MEMBER" | python3 -c 'import json,sys; print(len(json.load(sys.stdin)))')"
printf '\n=== 13. gRPC failure: stop the availability service, then try to create a loan ===\n'
printf 'loans stored before: %s\n' "$COUNT_BEFORE"
kill "${PIDS[0]}"; wait "${PIDS[0]}" 2>/dev/null; sleep 1
printf 'POST /loans -> '
curl -s -w '  [HTTP %{http_code}]\n' -X POST http://127.0.0.1:8080/loans -H "Authorization: Bearer $MEMBER" \
  -H 'Content-Type: application/json' -d '{"borrowerId":"carol","resourceId":"4046-R1","copies":1}'
COUNT_AFTER="$(curl -s http://127.0.0.1:8080/loans -H "Authorization: Bearer $MEMBER" | python3 -c 'import json,sys; print(len(json.load(sys.stdin)))')"
printf 'loans stored after : %s (unchanged)\n' "$COUNT_AFTER"
printf 'SOAP while B is down -> '
python3 scripts/soap_client.py 4046-R1 http://127.0.0.1:8080/soap | grep -E "HTTP|faultcode|faultstring" | tr -s ' ' | tr '\n' ' '; echo
