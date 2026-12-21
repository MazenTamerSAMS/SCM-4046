"""Loads the personalised seed data from assignment-config.json."""
import json
import os
from pathlib import Path

DEFAULT_CONFIG = Path(__file__).resolve().parents[2] / "assignment-config.json"


def load_resources() -> dict[str, int]:
    """Return {resource_id: capacity} from the assignment config file."""
    path = Path(os.environ.get("CONFIG_PATH", DEFAULT_CONFIG))
    with path.open(encoding="utf-8") as fh:
        data = json.load(fh)
    return {r["id"]: int(r["capacity"]) for r in data["resources"]}
