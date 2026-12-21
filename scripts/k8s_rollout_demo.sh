#!/usr/bin/env bash
# Task 6b: demonstrate pod replacement and a rolling update with zero failed requests afterwards.
set -euo pipefail
cd "$(dirname "$0")/.."
NS=scm-4046
echo "=== pods before ==="; kubectl -n $NS get pods -l app=loan-service

echo; echo "=== 1. pod replacement: delete the loan pod, Kubernetes recreates it ==="
OLD="$(kubectl -n $NS get pod -l app=loan-service -o jsonpath='{.items[0].metadata.name}')"
kubectl -n $NS delete pod "$OLD" --wait=false
kubectl -n $NS rollout status deployment/loan-service --timeout=120s
NEW="$(kubectl -n $NS get pod -l app=loan-service -o jsonpath='{.items[0].metadata.name}')"
echo "replaced $OLD -> $NEW"
./scripts/smoke_k8s.sh

echo; echo "=== 2. rolling update: new ReplicaSet is started before the old pod is removed ==="
kubectl -n $NS rollout restart deployment/loan-service
kubectl -n $NS rollout status deployment/loan-service --timeout=120s
kubectl -n $NS rollout history deployment/loan-service
kubectl -n $NS get pods -l app=loan-service
./scripts/smoke_k8s.sh
