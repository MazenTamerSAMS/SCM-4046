"""In-memory capacity and reservation state for Service B.

Every mutating method validates first and only then changes state, so a
rejected request never leaves the store half-updated.
"""
import threading
from dataclasses import dataclass


class AvailabilityError(Exception):
    """Base class for domain errors; the server maps each to a gRPC status."""


class InvalidRequest(AvailabilityError):
    pass


class ResourceNotFound(AvailabilityError):
    pass


class ReservationNotFound(AvailabilityError):
    pass


class DuplicateReservation(AvailabilityError):
    pass


class InsufficientCapacity(AvailabilityError):
    pass


class AlreadyReleased(AvailabilityError):
    pass


@dataclass
class Reservation:
    resource_id: str
    quantity: int
    active: bool = True


class AvailabilityStore:
    def __init__(self, seed: dict[str, int]):
        self._seed = dict(seed)
        self._lock = threading.Lock()
        self._capacity: dict[str, int] = {}
        self._reservations: dict[str, Reservation] = {}
        self.reset()

    def reset(self) -> int:
        with self._lock:
            self._capacity = dict(self._seed)
            self._reservations = {}
            return len(self._capacity)

    # -- helpers (call with the lock held) ---------------------------------
    def _reserved(self, resource_id: str) -> int:
        return sum(r.quantity for r in self._reservations.values()
                   if r.active and r.resource_id == resource_id)

    def _remaining(self, resource_id: str) -> int:
        return self._capacity[resource_id] - self._reserved(resource_id)

    # -- operations ---------------------------------------------------------
    def get(self, resource_id: str) -> tuple[int, int, int]:
        """Return (capacity, reserved, remaining)."""
        with self._lock:
            if not resource_id:
                raise InvalidRequest("resource_id is required")
            if resource_id not in self._capacity:
                raise ResourceNotFound(f"unknown resource '{resource_id}'")
            reserved = self._reserved(resource_id)
            capacity = self._capacity[resource_id]
            return capacity, reserved, capacity - reserved

    def reserve(self, reservation_id: str, resource_id: str, quantity: int):
        with self._lock:
            if not reservation_id or not resource_id:
                raise InvalidRequest("reservation_id and resource_id are required")
            if quantity < 1:
                raise InvalidRequest("quantity must be at least 1")
            if resource_id not in self._capacity:
                raise ResourceNotFound(f"unknown resource '{resource_id}'")
            if reservation_id in self._reservations:
                raise DuplicateReservation(f"reservation '{reservation_id}' already exists")
            remaining = self._remaining(resource_id)
            if quantity > remaining:
                raise InsufficientCapacity(
                    f"requested {quantity} but only {remaining} remaining on {resource_id}")
            self._reservations[reservation_id] = Reservation(resource_id, quantity)
            return resource_id, quantity, remaining - quantity

    def adjust(self, reservation_id: str, quantity: int):
        with self._lock:
            if not reservation_id:
                raise InvalidRequest("reservation_id is required")
            if quantity < 1:
                raise InvalidRequest("quantity must be at least 1")
            res = self._reservations.get(reservation_id)
            if res is None:
                raise ReservationNotFound(f"unknown reservation '{reservation_id}'")
            if not res.active:
                raise AlreadyReleased(f"reservation '{reservation_id}' is already released")
            delta = quantity - res.quantity
            remaining = self._remaining(res.resource_id)
            if delta > remaining:
                raise InsufficientCapacity(
                    f"need {delta} more but only {remaining} remaining on {res.resource_id}")
            res.quantity = quantity
            return res.resource_id, quantity, remaining - delta

    def release(self, reservation_id: str):
        with self._lock:
            if not reservation_id:
                raise InvalidRequest("reservation_id is required")
            res = self._reservations.get(reservation_id)
            if res is None:
                raise ReservationNotFound(f"unknown reservation '{reservation_id}'")
            if not res.active:
                raise AlreadyReleased(f"reservation '{reservation_id}' is already released")
            res.active = False
            return res.resource_id, res.quantity, self._remaining(res.resource_id)
