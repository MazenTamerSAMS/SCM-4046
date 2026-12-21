import socket
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
for sub in ("availability-service", "loan-service", "scripts"):
    sys.path.insert(0, str(ROOT / sub))

from availability_service.server import build_server  # noqa: E402
from loan_service.config import Settings  # noqa: E402
from loan_service.main import create_app  # noqa: E402
from make_token import make_token  # noqa: E402

SECRET = "unit-test-secret-that-is-long-enough-32b"
R1, R2, R3 = "4046-R1", "4046-R2", "4046-R3"
CAP = {R1: 4066, R2: 4071, R3: 4076}


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="session")
def availability():
    """A real Service B gRPC server on a random local port."""
    server, port, store = build_server("127.0.0.1:0")
    server.start()
    yield {"address": f"127.0.0.1:{port}", "store": store, "port": port}
    server.stop(0)


def make_settings(address: str) -> Settings:
    return Settings(jwt_secret=SECRET, jwt_issuer="scm-4046-auth", jwt_audience="scm-4046-loan-api",
                    availability_addr=address, max_copies=3, grpc_timeout=1.0)


@pytest.fixture
def api(availability):
    availability["store"].reset()
    with TestClient(create_app(make_settings(availability["address"]))) as client:
        yield client


@pytest.fixture
def broken_api():
    """Service A pointed at a port where nothing is listening (Service B 'down')."""
    with TestClient(create_app(make_settings(f"127.0.0.1:{free_port()}"))) as client:
        yield client


def token(role="member", **kw) -> str:
    return make_token(kw.pop("secret", SECRET), role=role, **kw)


@pytest.fixture
def admin():
    return {"Authorization": f"Bearer {token('admin', sub='admin-1')}"}


@pytest.fixture
def member():
    return {"Authorization": f"Bearer {token('member', sub='member-1')}"}


def new_loan(api, headers, borrower="member-1001", resource=R1, copies=1):
    return api.post("/loans", json={"borrowerId": borrower, "resourceId": resource, "copies": copies},
                    headers=headers)


def remaining(availability, resource=R1) -> int:
    return availability["store"].get(resource)[2]
