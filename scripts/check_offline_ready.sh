#!/usr/bin/env bash
# Run this WHILE YOU STILL HAVE INTERNET (and again at the demo). It lists what is missing
# for a fully offline run. Needs the same laptop, venv and Docker images you will demo with.
cd "$(dirname "$0")/.."
bad=0
ok()   { printf '  [ OK ]  %s\n' "$1"; }
miss() { printf '  [MISS]  %s\n' "$1"; bad=1; }
skip() { printf '  [skip]  %s\n' "$1"; }

echo "Python environment"
if [ -x .venv/bin/python ]; then
  .venv/bin/python -c "import fastapi, uvicorn, grpc, jwt, defusedxml, websockets, pytest, httpx, grpc_tools" 2>/dev/null \
    && ok ".venv has every package" || miss ".venv is incomplete -> pip install -r requirements-dev.txt"
else
  miss ".venv not found -> python3 -m venv .venv && pip install -r requirements-dev.txt"
fi
for d in availability-service loan-service; do
  [ -f "$d/availability/availability_pb2.py" ] && ok "gRPC stubs in $d" || miss "stubs missing in $d -> ./scripts/gen_proto.sh"
done

echo "Containers (only needed if you will demo Docker / Kubernetes)"
if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  for img in python:3.12-slim scm-4046-loan-service:1.0.0 scm-4046-availability-service:1.0.0; do
    docker image inspect "$img" >/dev/null 2>&1 && ok "image $img" || miss "image $img missing (build/pull it online)"
  done
  docker image inspect kindest/node >/dev/null 2>&1 || docker images --format '{{.Repository}}' | grep -q kindest/node \
    && ok "kind node image" || skip "kind node image not listed (fine if the cluster already exists)"
else
  skip "docker not running"
fi
if command -v kind >/dev/null 2>&1; then
  kind get clusters 2>/dev/null | grep -qx scm-4046 && ok "kind cluster scm-4046 exists" || miss "kind cluster scm-4046 missing -> ./scripts/pipeline.sh (online)"
else
  skip "kind not installed"
fi

echo
[ $bad = 0 ] && echo "READY for an offline demo." || echo "NOT ready - fix the [MISS] lines while you still have internet."
exit $bad
