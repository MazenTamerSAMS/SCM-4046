from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

Identifier = Annotated[str, Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")]
Copies = Annotated[int, Field(strict=True, ge=1, le=100)]


class LoanCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"borrowerId": "member-1001", "resourceId": "4046-R1", "copies": 2}]},
    )
    borrowerId: Identifier
    resourceId: Identifier
    copies: Copies


class LoanUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"copies": 3}]})
    copies: Copies


class Loan(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{
            "id": "0b6f7f1e-62c4-4c1f-9a43-2f6f3a1d9c10",
            "borrowerId": "member-1001",
            "resourceId": "4046-R1",
            "copies": 2,
            "status": "active",
            "createdAt": "2026-12-16T09:30:00Z",
            "updatedAt": "2026-12-16T09:30:00Z",
        }]})
    id: str
    borrowerId: str
    resourceId: str
    copies: int
    status: str
    createdAt: datetime
    updatedAt: datetime


class ErrorBody(BaseModel):
    detail: str
