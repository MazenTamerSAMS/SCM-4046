#!/usr/bin/env bash
# Task 6a: build version-tagged images, run both containers on one network, verify inter-service calls.
#   export JWT_SECRET=$(openssl rand -hex 32)
#   ./scripts/docker_demo.sh up | down        (CONTAINER_RUNTIME=podman works too)
set -euo pipefail
cd "$(dirname "$0")/.."
RT="${CONTAINER_RUNTIME:-docker}"; TAG="${TAG:-1.0.0}"; NET=scm-4046-net
LOAN_IMG="scm-4046-loan-service:$TAG"; AVAIL_IMG="scm-4046-availability-service:$TAG"

case "${1:-up}" in
  up)
    : "${JWT_SECRET:?set JWT_SECRET first}"
    $RT build -f availability-service/Dockerfile -t "$AVAIL_IMG" .
    $RT build -f loan-service/Dockerfile -t "$LOAN_IMG" .
    $RT network create "$NET" >/dev/null 2>&1 || true
    $RT rm -f availability-service scm-4046-loan >/dev/null 2>&1 || true
    # the container name doubles as the DNS name the loan service dials (AVAILABILITY_ADDR)
    $RT run -d --name availability-service --network "$NET" "$AVAIL_IMG"
    $RT run -d --name scm-4046-loan --network "$NET" -p 8080:8080 \
        -e JWT_SECRET -e AVAILABILITY_ADDR=availability-service:50051 "$LOAN_IMG"
    for _ in $(seq 1 40); do curl -fs http://localhost:8080/health >/dev/null 2>&1 && break; sleep 0.5; done
    $RT ps --filter "name=scm-4046" --filter "name=availability-service"
    BASE=http://localhost:8080 ./scripts/smoke.sh ;;
  down)
    $RT rm -f availability-service scm-4046-loan >/dev/null 2>&1 || true
    $RT network rm "$NET" >/dev/null 2>&1 || true
    echo "containers removed" ;;
esac
