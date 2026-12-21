"""Task 2: capacity checks, gRPC failure handling, state unchanged on rejection."""
import grpc
import pytest

from availability import availability_pb2 as pb
from availability import availability_pb2_grpc as pb_grpc
from conftest import R1, new_loan, remaining


@pytest.fixture
def stub(availability):
    with grpc.insecure_channel(availability["address"]) as channel:
        availability["store"].reset()
        yield pb_grpc.AvailabilityStub(channel)


def code_of(call, *args):
    with pytest.raises(grpc.RpcError) as info:
        call(*args)
    return info.value.code()


def test_grpc_reserve_adjust_release_round_trip(stub):
    r = stub.Reserve(pb.ReserveRequest(reservation_id="x1", resource_id=R1, quantity=3))
    assert (r.quantity, r.remaining) == (3, 4063)
    assert stub.Adjust(pb.AdjustRequest(reservation_id="x1", quantity=1)).remaining == 4065
    assert stub.Release(pb.ReleaseRequest(reservation_id="x1")).remaining == 4066
    a = stub.GetAvailability(pb.GetAvailabilityRequest(resource_id=R1))
    assert (a.capacity, a.reserved, a.remaining) == (4066, 0, 4066)


def test_grpc_rejections_use_the_documented_status_codes(stub):
    assert code_of(stub.Reserve, pb.ReserveRequest(reservation_id="", resource_id=R1, quantity=1)) \
        == grpc.StatusCode.INVALID_ARGUMENT
    assert code_of(stub.Reserve, pb.ReserveRequest(reservation_id="a", resource_id=R1, quantity=0)) \
        == grpc.StatusCode.INVALID_ARGUMENT
    assert code_of(stub.Reserve, pb.ReserveRequest(reservation_id="a", resource_id="nope", quantity=1)) \
        == grpc.StatusCode.NOT_FOUND
    assert code_of(stub.Reserve, pb.ReserveRequest(reservation_id="a", resource_id=R1, quantity=99999)) \
        == grpc.StatusCode.RESOURCE_EXHAUSTED
    stub.Reserve(pb.ReserveRequest(reservation_id="a", resource_id=R1, quantity=1))
    assert code_of(stub.Reserve, pb.ReserveRequest(reservation_id="a", resource_id=R1, quantity=1)) \
        == grpc.StatusCode.ALREADY_EXISTS
    stub.Release(pb.ReleaseRequest(reservation_id="a"))
    assert code_of(stub.Release, pb.ReleaseRequest(reservation_id="a")) \
        == grpc.StatusCode.FAILED_PRECONDITION
    assert code_of(stub.Release, pb.ReleaseRequest(reservation_id="ghost")) == grpc.StatusCode.NOT_FOUND
    # every rejection above left the capacity untouched
    assert stub.GetAvailability(pb.GetAvailabilityRequest(resource_id=R1)).remaining == 4066


def test_exact_capacity_boundary(stub):
    stub.Reserve(pb.ReserveRequest(reservation_id="all", resource_id=R1, quantity=4066))
    assert code_of(stub.Reserve, pb.ReserveRequest(reservation_id="one", resource_id=R1, quantity=1)) \
        == grpc.StatusCode.RESOURCE_EXHAUSTED


def test_insufficient_capacity_via_rest_is_409_and_unchanged(api, member, availability):
    # Shrink the pool through gRPC so a legal 3-copy loan cannot be satisfied.
    availability["store"].reserve("hog", R1, 4065)
    assert new_loan(api, member, copies=2).status_code == 409
    assert remaining(availability) == 1
    assert api.get("/loans", headers=member).json() == []
    assert new_loan(api, member, copies=1).status_code == 201  # exactly the last copy


def test_insufficient_capacity_on_update_is_409_and_unchanged(api, member, admin, availability):
    loan = new_loan(api, member, copies=1).json()
    availability["store"].reserve("hog", R1, 4064)  # 1 left
    assert api.put(f"/loans/{loan['id']}", json={"copies": 3}, headers=admin).status_code == 409
    assert api.get(f"/loans/{loan['id']}", headers=member).json()["copies"] == 1
    assert remaining(availability) == 1


def test_grpc_failure_does_not_create_a_successful_transaction(broken_api, member):
    r = new_loan(broken_api, member)
    assert r.status_code == 503
    assert broken_api.get("/loans", headers=member).json() == []


def test_grpc_failure_on_update_and_cancel_leaves_loan_unchanged(member, admin):
    """Service B goes down after the loan exists; A must refuse changes and keep its state."""
    from fastapi.testclient import TestClient
    from availability_service.server import build_server
    from conftest import create_app, make_settings

    server, port, store = build_server("127.0.0.1:0")
    server.start()
    with TestClient(create_app(make_settings(f"127.0.0.1:{port}"))) as client:
        loan = new_loan(client, member, copies=2).json()
        server.stop(0).wait()
        assert client.put(f"/loans/{loan['id']}", json={"copies": 3}, headers=admin).status_code == 503
        assert client.delete(f"/loans/{loan['id']}", headers=admin).status_code == 503
        after = client.get(f"/loans/{loan['id']}", headers=member).json()
        assert (after["copies"], after["status"]) == (2, "active")
    assert store.get(R1)[2] == 4066 - 2


def test_reset_restores_seed_data(api, member, admin, availability):
    new_loan(api, member, copies=3)
    assert api.post("/admin/reset", headers=admin).json() == {"status": "reset", "resources": 3}
    assert api.get("/loans", headers=member).json() == []
    assert remaining(availability) == 4066
