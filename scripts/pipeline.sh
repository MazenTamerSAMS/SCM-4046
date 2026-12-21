#!/usr/bin/env bash
# Task 6c: local build -> test -> image build -> load into kind -> deploy -> smoke test.
# Runs from the current Git commit, stops at the first failure and writes a log to docs/evidence/.
#   export JWT_SECRET=$(openssl rand -hex 32)
#   ./scripts/pipeline.sh                (TAG=1.0.0 KIND_CLUSTER=scm-4046 CONTAINER_RUNTIME=docker by default)
set -Eeuo pipefail
cd "$(dirname "$0")/.."
TAG="${TAG:-1.0.0}"; CLUSTER="${KIND_CLUSTER:-scm-4046}"; RT="${CONTAINER_RUNTIME:-docker}"
LOG="docs/evidence/pipeline-$(date +%Y%m%d-%H%M%S).log"
mkdir -p docs/evidence
exec > >(tee -a "$LOG") 2>&1

STAGE="start"
stage() { STAGE="$1"; printf '\n[%s] ===== STAGE: %s =====\n' "$(date +%T)" "$1"; }
trap 'rc=$?; printf "\n[%s] PIPELINE FAILED in stage \"%s\" (exit %s)\n" "$(date +%T)" "$STAGE" "$rc"; exit $rc' ERR

: "${JWT_SECRET:?set JWT_SECRET first}"

stage "checkout (commit under test)"
git log -1 --format='commit %H%nauthor %an%ndate   %ad%nsubject %s'
git status --short | sed 's/^/uncommitted: /' || true

stage "install dependencies"
[ -d .venv ] || python3 -m venv .venv
. .venv/bin/activate
pip install -q -r requirements-dev.txt

stage "generate gRPC stubs"
./scripts/gen_proto.sh

stage "unit and integration tests"
python -m pytest tests -v -p no:cacheprovider

stage "build images (tag $TAG)"
$RT build -f availability-service/Dockerfile -t "scm-4046-availability-service:$TAG" .
$RT build -f loan-service/Dockerfile -t "scm-4046-loan-service:$TAG" .

stage "load images into kind cluster '$CLUSTER'"
kind get clusters | grep -qx "$CLUSTER" || kind create cluster --name "$CLUSTER"
kubectl config use-context "kind-$CLUSTER"
if [ "$RT" = podman ]; then
  for img in availability loan; do
    $RT save "localhost/scm-4046-$img-service:$TAG" -o "/tmp/scm-4046-$img.tar"
    kind load image-archive "/tmp/scm-4046-$img.tar" --name "$CLUSTER"
  done
else
  kind load docker-image "scm-4046-availability-service:$TAG" "scm-4046-loan-service:$TAG" --name "$CLUSTER"
fi

stage "deploy to namespace scm-4046"
TAG="$TAG" ./scripts/deploy_k8s.sh

stage "post-deploy smoke test"
./scripts/smoke_k8s.sh

printf '\n[%s] PIPELINE SUCCEEDED (commit %s, tag %s)\n' "$(date +%T)" "$(git rev-parse --short HEAD)" "$TAG"
