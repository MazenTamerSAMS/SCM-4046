"""gRPC server for Service B (copy availability)."""
import logging
import os
from concurrent import futures

import grpc

from availability import availability_pb2 as pb
from availability import availability_pb2_grpc as pb_grpc
from availability_service import store as st
from availability_service.config import load_resources

log = logging.getLogger("availability")

_STATUS = {
    st.InvalidRequest: grpc.StatusCode.INVALID_ARGUMENT,
    st.ResourceNotFound: grpc.StatusCode.NOT_FOUND,
    st.ReservationNotFound: grpc.StatusCode.NOT_FOUND,
    st.DuplicateReservation: grpc.StatusCode.ALREADY_EXISTS,
    st.InsufficientCapacity: grpc.StatusCode.RESOURCE_EXHAUSTED,
    st.AlreadyReleased: grpc.StatusCode.FAILED_PRECONDITION,
}


def _abort(context, exc: st.AvailabilityError):
    context.abort(_STATUS[type(exc)], str(exc))


class AvailabilityServicer(pb_grpc.AvailabilityServicer):
    def __init__(self, store: st.AvailabilityStore):
        self.store = store

    def GetAvailability(self, request, context):
        try:
            capacity, reserved, remaining = self.store.get(request.resource_id)
        except st.AvailabilityError as exc:
            _abort(context, exc)
        return pb.AvailabilityReply(resource_id=request.resource_id, capacity=capacity,
                                    reserved=reserved, remaining=remaining)

    def Reserve(self, request, context):
        try:
            rid, qty, remaining = self.store.reserve(
                request.reservation_id, request.resource_id, request.quantity)
        except st.AvailabilityError as exc:
            _abort(context, exc)
        return pb.ChangeReply(reservation_id=request.reservation_id, resource_id=rid,
                              quantity=qty, remaining=remaining)

    def Adjust(self, request, context):
        try:
            rid, qty, remaining = self.store.adjust(request.reservation_id, request.quantity)
        except st.AvailabilityError as exc:
            _abort(context, exc)
        return pb.ChangeReply(reservation_id=request.reservation_id, resource_id=rid,
                              quantity=qty, remaining=remaining)

    def Release(self, request, context):
        try:
            rid, qty, remaining = self.store.release(request.reservation_id)
        except st.AvailabilityError as exc:
            _abort(context, exc)
        return pb.ChangeReply(reservation_id=request.reservation_id, resource_id=rid,
                              quantity=qty, remaining=remaining)

    def Reset(self, request, context):
        return pb.ResetReply(resources_loaded=self.store.reset())


def build_server(address: str = "[::]:50051", store: st.AvailabilityStore | None = None):
    """Create (but do not start) a gRPC server. Returns (server, bound_port, store)."""
    store = store or st.AvailabilityStore(load_resources())
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=8))
    pb_grpc.add_AvailabilityServicer_to_server(AvailabilityServicer(store), server)
    port = server.add_insecure_port(address)
    return server, port, store


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    address = os.environ.get("GRPC_LISTEN", "[::]:50051")
    server, port, store = build_server(address)
    server.start()
    log.info("availability service listening on port %s with %d resources",
             port, len(load_resources()))
    server.wait_for_termination()


if __name__ == "__main__":
    main()
