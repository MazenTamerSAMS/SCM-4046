#!/usr/bin/env bash
# Generate the typed gRPC stubs for both services from proto/availability/availability.proto.
set -euo pipefail
cd "$(dirname "$0")/.."
for svc in availability-service loan-service; do
  python3 -m grpc_tools.protoc -I proto \
    --python_out="$svc" --grpc_python_out="$svc" \
    proto/availability/availability.proto
  touch "$svc/availability/__init__.py"
  echo "generated stubs in $svc/availability/"
done
