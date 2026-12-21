"""Runtime settings for Service A. Secrets come from the environment only."""
import json
import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_CONFIG = Path(__file__).resolve().parents[2] / "assignment-config.json"


@dataclass(frozen=True)
class Settings:
    jwt_secret: str
    jwt_issuer: str
    jwt_audience: str
    availability_addr: str
    max_copies: int
    grpc_timeout: float = 3.0

    @classmethod
    def from_env(cls) -> "Settings":
        secret = os.environ.get("JWT_SECRET", "")
        if not secret:
            raise RuntimeError("JWT_SECRET must be set in the environment")
        config_path = Path(os.environ.get("CONFIG_PATH", DEFAULT_CONFIG))
        with config_path.open(encoding="utf-8") as fh:
            config = json.load(fh)
        return cls(
            jwt_secret=secret,
            jwt_issuer=os.environ.get("JWT_ISSUER", "scm-4046-auth"),
            jwt_audience=os.environ.get("JWT_AUDIENCE", "scm-4046-loan-api"),
            availability_addr=os.environ.get("AVAILABILITY_ADDR", "localhost:50051"),
            max_copies=int(config["businessRule"]["maxActiveCopiesPerBorrower"]),
            grpc_timeout=float(os.environ.get("GRPC_TIMEOUT", "3")),
        )
