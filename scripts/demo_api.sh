#!/usr/bin/env bash
# Exercises every interface against a RUNNING pair of services and prints labelled evidence.
#   export JWT_SECRET=...   (same value the services were started with)
#   BASE=http://localhost:8080 ./scripts/demo_api.sh
set -u
cd "$(dirname "$0")/.."
BASE="${BASE:-http://localhost:8080}"
ADMIN="$(python3 scripts/make_token.py --role admin)"
MEMBER="$(python3 scripts/make_token.py --role member --sub alice)"
EXPIRED="$(python3 scripts/make_token.py --role admin --ttl -60)"
BADSIG="$(JWT_SECRET=a-different-secret-for-the-negative-test python3 scripts/make_token.py --role admin)"

step() { printf '\n=== %s ===\n' "$1"; }
call() { # call <label> <curl args...>; prints status line and body
  local out; out="$(curl -s -o /tmp/body.$$ -w '%{http_code}' "$@")"
  printf 'HTTP %s  %s\n' "$out" "$(cat /tmp/body.$$)"; rm -f /tmp/body.$$
}
json() { printf '{"borrowerId":"%s","resourceId":"%s","copies":%s}' "$1" "$2" "$3"; }

step "0. Reset to seeded data (admin)"
call -X POST "$BASE/admin/reset" -H "Authorization: Bearer $ADMIN"

step "1. REST: POST create loan (alice, 2 copies of 4046-R1) -> 201"
RESP="$(curl -s -X POST "$BASE/loans" -H "Authorization: Bearer $MEMBER" -H 'Content-Type: application/json' -d "$(json alice 4046-R1 2)")"
echo "$RESP"
ID="$(python3 -c 'import json,sys; print(json.loads(sys.argv[1])["id"])' "$RESP")"

step "2. REST: GET by id -> 200"
call "$BASE/loans/$ID" -H "Authorization: Bearer $MEMBER"

step "3. Business rule: alice asks for 2 more (2+2=4 > 3) -> 422"
call -X POST "$BASE/loans" -H "Authorization: Bearer $MEMBER" -H 'Content-Type: application/json' -d "$(json alice 4046-R2 2)"

step "4. Business rule boundary: 1 more copy of a different title (total 3) -> 201"
call -X POST "$BASE/loans" -H "Authorization: Bearer $MEMBER" -H 'Content-Type: application/json' -d "$(json alice 4046-R2 1)"

step "5. Validation: copies=0 -> 422, unknown resource -> 404"
call -X POST "$BASE/loans" -H "Authorization: Bearer $MEMBER" -H 'Content-Type: application/json' -d "$(json bob 4046-R1 0)"
call -X POST "$BASE/loans" -H "Authorization: Bearer $MEMBER" -H 'Content-Type: application/json' -d "$(json bob 4046-R9 1)"

step "6. Security: missing / invalid-signature / expired token -> 401"
call "$BASE/loans"
call "$BASE/loans" -H "Authorization: Bearer $BADSIG"
call "$BASE/loans" -H "Authorization: Bearer $EXPIRED"

step "7. Security: valid NON-admin token on PUT and DELETE -> 403"
call -X PUT "$BASE/loans/$ID" -H "Authorization: Bearer $MEMBER" -H 'Content-Type: application/json' -d '{"copies":1}'
call -X DELETE "$BASE/loans/$ID" -H "Authorization: Bearer $MEMBER"

step "8. Admin PUT (2 -> 1 copy) -> 200"
call -X PUT "$BASE/loans/$ID" -H "Authorization: Bearer $ADMIN" -H 'Content-Type: application/json' -d '{"copies":1}'

step "9. SOAP: valid availability request reflects the REST loans -> 200"
python3 scripts/soap_client.py 4046-R1 "$BASE/soap"

step "10. SOAP: invalid resource id -> SOAP Fault (HTTP 500)"
python3 scripts/soap_client.py BAD-ID "$BASE/soap"

step "11. Admin DELETE (cancel + release) -> 204, then duplicate cancel -> 409"
call -X DELETE "$BASE/loans/$ID" -H "Authorization: Bearer $ADMIN"
call -X DELETE "$BASE/loans/$ID" -H "Authorization: Bearer $ADMIN"

step "12. SOAP after cancel: R1 fully available again"
python3 scripts/soap_client.py 4046-R1 "$BASE/soap" | grep -E "HTTP|capacity|reserved|remaining"
