# SCM-4046 - Library Loans and Copy Availability

Individual assignment for *Software Configuration Management* (Lectures 4-6).

| Item | Value |
|---|---|
| Assignment number (N) | **4046** |
| Project | Library: **Loan** (Service A) / **Copy availability** (Service B) |
| Business rule | A borrower may hold no more than **3 active copies across all titles** |
| Initial capacity | `4046-R1` = **4066**, `4046-R2` = **4071**, `4046-R3` = **4076** |
| Kubernetes namespace | `scm-4046` |
| Images | `scm-4046-loan-service:1.0.0`, `scm-4046-availability-service:1.0.0` |

The same values are stored in [`assignment-config.json`](assignment-config.json), which both services read at start-up.

## Architecture

```
 REST (JSON) + JWT  ──┐
 SOAP 1.1 + WSDL    ──┼──►  Service A: loan-service  ── gRPC (HTTP/2) ──►  Service B: availability-service
 WebSocket + JWT    ──┘     (transactions, :8080)                           (capacity, :50051)
```

* **Service A** owns loans. It never stores capacity: every create / update / cancel calls Service B
  over gRPC (`Reserve`, `Adjust`, `Release`), and the SOAP availability lookup is also answered by B.
* **Service B** owns capacity and keeps one reservation per loan id, which is what makes a second
  release of the same loan impossible.
* State is in memory, one replica of each service. `POST /admin/reset` restores the seed data.
* If Service B is unreachable, Service A answers `503` and stores nothing.

### Behaviour worth knowing

| Situation | Result |
|---|---|
| Create/update would push a borrower above 3 active copies (any titles) | `422`, nothing changes |
| Not enough remaining capacity | `409`, nothing changes |
| Unknown resource id | `404` (REST) / SOAP Fault `Client` |
| Service B down | `503` (REST) / SOAP Fault `Server`; no loan is stored |
| Cancelling an already-cancelled loan | `409`; capacity is released only once |
| Cancelled loans | no longer count towards the borrower's limit |
| `PUT`, `DELETE`, `/admin/reset` with a non-admin token | `403` |
| Missing / bad signature / expired / wrong issuer or audience | `401` |

## Interfaces

| Interface | Where | Notes |
|---|---|---|
| REST | `POST/GET/PUT/DELETE /loans`, `GET /loans/{id}` | JSON; `PUT` changes `copies` only |
| OpenAPI / Swagger | `/docs`, `/openapi.json` | request and response examples included |
| SOAP 1.1 | `POST /soap`, WSDL at `GET /soap?wsdl` | operation `GetAvailability(resourceId)`; not JWT-protected, keep internal |
| WebSocket | `ws://host:8080/ws?token=<jwt>` (or `Authorization: Bearer`) | `{"action":"subscribe","resourceId":"4046-R1"}` |
| gRPC | Service B `:50051`, contract in [`proto/availability/availability.proto`](proto/availability/availability.proto) | internal only |

WebSocket event pushed after a successful REST create / update / cancel:

```json
{"transactionId": "...", "resourceId": "4046-R1", "eventType": "created", "remainingCapacity": 4064}
```

`eventType` is `created`, `updated` or `cancelled`.

## Versions

Python 3.12 · fastapi 0.168.1 · uvicorn 0.57.0 · grpcio 1.86.1 · protobuf 7.36.2 · PyJWT 2.7.0 ·
defusedxml 0.7.1 · (dev) grpcio-tools 1.86.1, pytest 9.2.0, httpx 0.29.0 · (optional check) zeep 5.0.0.
Tools: Docker 24+ or Podman, kind, kubectl, Git, curl, Jenkins (optional).

The course recommends C#/.NET; this project uses the equivalent free Python stack, which covers
REST, SOAP, gRPC, WebSocket and JWT.

## Setup

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
./scripts/gen_proto.sh                       # generates the typed gRPC stubs (not committed)
export JWT_SECRET=$(openssl rand -hex 32)    # runtime secret - never commit it
```

## Tokens

```bash
export ADMIN_TOKEN=$(python3 scripts/make_token.py --role admin)
export MEMBER_TOKEN=$(python3 scripts/make_token.py --role member --sub alice)
```

Tokens are HS256, issuer `scm-4046-auth`, audience `scm-4046-loan-api`, valid for one hour.
Only the `admin` role may call `PUT`, `DELETE` and `/admin/reset`.

## Run locally (no containers)

```bash
# terminal 1 - Service B
cd availability-service && GRPC_LISTEN=127.0.0.1:50051 python3 -m availability_service.server
# terminal 2 - Service A
cd loan-service && AVAILABILITY_ADDR=127.0.0.1:50051 \
  python3 -m uvicorn loan_service.main:create_app --factory --port 8080
```

Or do everything in one go (starts both, runs the demo with a live WebSocket client, stops them):

```bash
./scripts/e2e_local.sh
```

Try it by hand:

```bash
curl -s -X POST localhost:8080/loans -H "Authorization: Bearer $MEMBER_TOKEN" \
     -H 'Content-Type: application/json' \
     -d '{"borrowerId":"alice","resourceId":"4046-R1","copies":2}'
python3 scripts/soap_client.py 4046-R1                       # SOAP availability
python3 scripts/ws_client.py --token "$MEMBER_TOKEN"         # console WebSocket client
```

## Tests

```bash
python -m pytest tests -v
```

59 tests start a real Service B on a random port and drive Service A through its HTTP, SOAP and
WebSocket interfaces. They cover: REST CRUD, validation, the 3-copy boundary (single loan, across
titles, per borrower, after cancellation, on update), insufficient capacity, Service B failure
(unreachable at create, and stopped after a loan exists), SOAP response and Fault, XML entity
attacks, WebSocket subscribe / errors / notifications / unsubscribe, JWT rejection (garbage, bad
signature, expired, wrong issuer, wrong audience, no `exp`, `alg=none`), role restrictions, and that
**every rejected operation leaves loans and capacity unchanged**.

`scripts/check_wsdl.py` loads the live WSDL with the independent `zeep` library as an extra check.

## Running with no internet (e.g. at the demo)

Everything the services do uses `localhost` only, so they run offline **if everything was installed
beforehand** on the same laptop. Swagger UI is served from local files (no CDN).

While you still have internet:

```bash
./scripts/pipeline.sh                 # installs packages, builds images, creates the kind cluster, deploys
./scripts/check_offline_ready.sh      # lists anything still missing
```

At the demo (offline):

```bash
cd SCM-4046 && source .venv/bin/activate
export JWT_SECRET=$(python3 -c "import secrets; print(secrets.token_hex(32))")
./scripts/e2e_local.sh                # or the 3-terminal run above
```

Do **not** run `docker system prune`, `pip cache purge` or delete `.venv`: rebuilding an image offline
only works while Docker's layer cache and the base `python:3.12-slim` image are still on the machine.
If `docker build` complains about reaching the registry while offline, use `DOCKER_BUILDKIT=0 docker build ...`.

## Containers (Task 6a)

```bash
./scripts/docker_demo.sh up      # builds both images, runs them on one network, runs the smoke test
./scripts/docker_demo.sh down
```

`CONTAINER_RUNTIME=podman` works too. The smoke test proves inter-service communication: a REST loan
lowers the availability that SOAP reads from Service B over gRPC, and cancelling restores it.

## Kubernetes (Task 6b)

```bash
kind create cluster --name scm-4046
# build + load images (or just run ./scripts/pipeline.sh)
kind load docker-image scm-4046-loan-service:1.0.0 scm-4046-availability-service:1.0.0 --name scm-4046
./scripts/deploy_k8s.sh          # namespace, Secret from $JWT_SECRET, ConfigMap, Deployments, Services
./scripts/smoke_k8s.sh           # tests through a temporary kubectl port-forward
./scripts/k8s_rollout_demo.sh    # pod replacement + rolling update
```

* Manifests live in [`k8s/`](k8s). Both Services are `ClusterIP`: REST, SOAP, WebSocket and gRPC are
  not exposed outside the cluster; use `kubectl -n scm-4046 port-forward svc/loan-service 8080:8080`.
* The loan service finds Service B through `AVAILABILITY_ADDR` in a ConfigMap (cluster DNS name).
* `JWT_SECRET` is delivered as a Kubernetes Secret created at deploy time from the environment.
  [`k8s/secret.example.yaml`](k8s/secret.example.yaml) is a template only.
* Deployments use `RollingUpdate` with `maxUnavailable: 0`, one replica each.

## CI/CD (Task 6c)

* `./scripts/pipeline.sh` - from the current commit: install, generate stubs, **test**, build images,
  load them into kind, deploy, smoke test. It stops at the first failing stage and writes
  `docs/evidence/pipeline-<timestamp>.log`.
* `Jenkinsfile` - the same stages for Jenkins (manual trigger). Create a "Secret text" credential with
  id `scm-4046-jwt-secret`.

## Security notes

* No secrets in Git: `JWT_SECRET` comes from the environment; the service refuses to start without it.
* Tokens are verified for signature, `exp`, `iss` and `aud`; only HS256 is accepted.
* SOAP and gRPC are internal. Plain HTTP / ws / h2c are for isolated local development only.
* The SOAP parser uses `defusedxml` (DTDs and entities are rejected).
* `/health`, `/docs` and `/openapi.json` are intentionally public.

## Where things are

| Need to change... | Look in |
|---|---|
| The borrower limit (3) or capacities | `assignment-config.json` |
| How the limit is enforced | `loan-service/loan_service/main.py` (`create_loan`, `update_loan`) and `store.active_copies` |
| gRPC contract | `proto/availability/availability.proto`, then `./scripts/gen_proto.sh` |
| Capacity rules / error codes | `availability-service/availability_service/store.py`, `server.py` |
| JWT rules and roles | `loan-service/loan_service/security.py` |
| SOAP operation and WSDL | `loan-service/loan_service/soap.py` |
| WebSocket messages | `ws_endpoint` in `main.py`, `hub.py` |

## Evidence

Labelled logs are kept in [`docs/evidence/`](docs/evidence) - see the index there.

## Sources of external code

Libraries only (versions above): FastAPI / Starlette, Uvicorn, grpcio and protobuf, PyJWT, defusedxml,
pytest, httpx, zeep, Swagger UI 5.17.14 (vendored in `loan-service/loan_service/static/swagger`, Apache-2.0). No code was copied from other repositories or from other students.

> Add here any other help you used (tutorials, course material, AI assistants) as your course
> requires - it needs to be accurate.
