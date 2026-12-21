"""Async gRPC client Service A uses to read and change availability in Service B."""
from dataclasses import dataclass

import grpc

from availability import availability_pb2 as pb
from availability import availability_pb2_grpc as pb_grpc


class AvailabilityError(Exception):
    """Base class for every failure talking to Service B."""


class AvailabilityUnavailable(AvailabilityError):
    """Service B could not be reached or timed out."""


class AvailabilityRejected(AvailabilityError):
    """Service B answered with an error status."""

    def __init__(self, code: grpc.StatusCode, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Availability:
    resource_id: str
    capacity: int
    reserved: int
    remaining: int


class AvailabilityClient:
    def __init__(self, address: str, timeout: float = 3.0):
        self._channel = grpc.aio.insecure_channel(address)
        self._stub = pb_grpc.AvailabilityStub(self._channel)
        self._timeout = timeout

    async def close(self):
        await self._channel.close()

    async def _call(self, method, request):
        try:
            return await method(request, timeout=self._timeout)
        except grpc.aio.AioRpcError as exc:
            if exc.code() in (grpc.StatusCode.UNAVAILABLE, grpc.StatusCode.DEADLINE_EXCEEDED):
                raise AvailabilityUnavailable("availability service is not reachable") from exc
            raise AvailabilityRejected(exc.code(), exc.details() or "") from exc

    async def get_availability(self, resource_id: str) -> Availability:
        r = await self._call(self._stub.GetAvailability,
                             pb.GetAvailabilityRequest(resource_id=resource_id))
        return Availability(r.resource_id, r.capacity, r.reserved, r.remaining)

    async def reserve(self, reservation_id: str, resource_id: str, quantity: int):
        return await self._call(self._stub.Reserve, pb.ReserveRequest(
            reservation_id=reservation_id, resource_id=resource_id, quantity=quantity))

    async def adjust(self, reservation_id: str, quantity: int):
        return await self._call(self._stub.Adjust, pb.AdjustRequest(
            reservation_id=reservation_id, quantity=quantity))

    async def release(self, reservation_id: str):
        return await self._call(self._stub.Release, pb.ReleaseRequest(reservation_id=reservation_id))

    async def reset(self):
        return await self._call(self._stub.Reset, pb.ResetRequest())
