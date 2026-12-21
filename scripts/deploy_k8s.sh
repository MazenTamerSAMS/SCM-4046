#!/usr/bin/env bash
# Deploy both services into the scm-4046 namespace of the current kubectl context.
# The JWT secret is read from the environment and sent straight to the cluster; it is never written to a file.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${JWT_SECRET:?set JWT_SECRET first}"
TAG="${TAG:-1.0.0}"; NS=scm-4046

kubectl apply -f k8s/namespace.yaml
kubectl -n "$NS" create secret generic loan-jwt --from-literal=JWT_SECRET="$JWT_SECRET" \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f k8s/loan-config.yaml -f k8s/availability.yaml -f k8s/loan.yaml
kubectl -n "$NS" set image deployment/availability-service availability-service="scm-4046-availability-service:$TAG"
kubectl -n "$NS" set image deployment/loan-service loan-service="scm-4046-loan-service:$TAG"
kubectl -n "$NS" rollout status deployment/availability-service --timeout=120s
kubectl -n "$NS" rollout status deployment/loan-service --timeout=120s
kubectl -n "$NS" get pods,svc -o wide
