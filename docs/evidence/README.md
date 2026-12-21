# Evidence index

| File | What it shows | Task |
|---|---|---|
| `01-api-demo.log` | Live run of both services: REST CRUD, business-rule boundary, validation, JWT 401 (missing / bad signature / expired), role 403, SOAP response reflecting REST loans, SOAP Fault, WebSocket events on one open connection, gRPC-failure handling | 1, 2, 3, 4, 5 |
| `02-automated-tests.log` | `pytest -v`, 59 tests | 7a |
| `03-docker.log` | **To capture:** `./scripts/docker_demo.sh up 2>&1 \| tee docs/evidence/03-docker.log` | 6a |
| `04-kubernetes.log` | **To capture:** `./scripts/deploy_k8s.sh` and `./scripts/k8s_rollout_demo.sh`, piped through `tee` | 6b |
| `pipeline-*.log` | **Written automatically** by `./scripts/pipeline.sh` | 6c |
| Swagger screenshot | **To capture:** open `http://localhost:8080/docs` and expand `POST /loans` | 1c |
