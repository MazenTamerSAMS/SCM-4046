"""In-memory loan storage for Service A."""
from datetime import datetime, timezone

from loan_service.models import Loan


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


class LoanStore:
    def __init__(self):
        self._loans: dict[str, Loan] = {}

    def clear(self):
        self._loans.clear()

    def get(self, loan_id: str) -> Loan | None:
        return self._loans.get(loan_id)

    def list(self, borrower_id: str | None = None) -> list[Loan]:
        loans = list(self._loans.values())
        if borrower_id:
            loans = [loan for loan in loans if loan.borrowerId == borrower_id]
        return loans

    def active_copies(self, borrower_id: str, exclude_id: str | None = None) -> int:
        """Copies currently held by a borrower across every title."""
        return sum(loan.copies for loan in self._loans.values()
                   if loan.borrowerId == borrower_id and loan.status == "active"
                   and loan.id != exclude_id)

    def add(self, loan_id: str, borrower_id: str, resource_id: str, copies: int) -> Loan:
        now = _now()
        loan = Loan(id=loan_id, borrowerId=borrower_id, resourceId=resource_id,
                    copies=copies, status="active", createdAt=now, updatedAt=now)
        self._loans[loan_id] = loan
        return loan

    def set_copies(self, loan: Loan, copies: int) -> Loan:
        updated = loan.model_copy(update={"copies": copies, "updatedAt": _now()})
        self._loans[loan.id] = updated
        return updated

    def cancel(self, loan: Loan) -> Loan:
        updated = loan.model_copy(update={"status": "cancelled", "updatedAt": _now()})
        self._loans[loan.id] = updated
        return updated
