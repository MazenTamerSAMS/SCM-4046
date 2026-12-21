#!/usr/bin/env bash
# Run the smoke test against the cluster through a temporary local port-forward.
set -euo pipefail
cd "$(dirname "$0")/.."
kubectl -n scm-4046 port-forward svc/loan-service 18080:8080 >/dev/null 2>&1 &
PF=$!
trap 'kill $PF 2>/dev/null || true' EXIT
for _ in $(seq 1 40); do curl -fs http://localhost:18080/health >/dev/null 2>&1 && break; sleep 0.5; done
BASE=http://localhost:18080 ./scripts/smoke.sh
