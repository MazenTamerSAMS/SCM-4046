#!/usr/bin/env bash
# Black-box smoke test against a running loan service. Proves Service A <-> Service B wiring:
# a REST loan must change the availability that SOAP reads from Service B over gRPC.
#   JWT_SECRET=... BASE=http://localhost:8080 ./scripts/smoke.sh
set -euo pipefail
cd "$(dirname "$0")/.."
BASE="${BASE:-http://localhost:8080}"
ADMIN="$(python3 scripts/make_token.py --role admin)"
MEMBER="$(python3 scripts/make_token.py --role member --sub smoke-user)"
fail() { echo "SMOKE FAILED: $*" >&2; exit 1; }
status() { curl -s -o /tmp/smoke.body -w '%{http_code}' "$@"; }

[ "$(status "$BASE/health")" = 200 ] || fail "health check"
[ "$(status -X POST "$BASE/admin/reset" -H "Authorization: Bearer $ADMIN")" = 200 ] || fail "reset (is service B reachable?)"

remaining() { python3 scripts/soap_client.py 4046-R1 "$BASE/soap" | grep -o '<tns:remaining>[0-9]*' | grep -o '[0-9]*$'; }
BEFORE="$(remaining)"
CODE="$(status -X POST "$BASE/loans" -H "Authorization: Bearer $MEMBER" -H 'Content-Type: application/json' \
        -d '{"borrowerId":"smoke-user","resourceId":"4046-R1","copies":2}')"
[ "$CODE" = 201 ] || fail "create loan returned $CODE: $(cat /tmp/smoke.body)"
ID="$(python3 -c 'import json; print(json.load(open("/tmp/smoke.body"))["id"])')"
AFTER="$(remaining)"
[ "$((BEFORE - AFTER))" = 2 ] || fail "availability did not drop by 2 (before=$BEFORE after=$AFTER)"
[ "$(status -X DELETE "$BASE/loans/$ID" -H "Authorization: Bearer $ADMIN")" = 204 ] || fail "cancel loan"
[ "$(remaining)" = "$BEFORE" ] || fail "capacity not released"
[ "$(status "$BASE/loans" -H "Authorization: Bearer garbage")" = 401 ] || fail "invalid token was not rejected"
status -X POST "$BASE/admin/reset" -H "Authorization: Bearer $ADMIN" >/dev/null
echo "SMOKE OK: REST -> gRPC -> SOAP wiring verified (availability $BEFORE -> $AFTER -> $BEFORE)"
