"""Task 1: REST CRUD, validation, status codes."""
from conftest import R1, new_loan, remaining


def test_create_returns_201_location_and_reserves_capacity(api, member, availability):
    r = new_loan(api, member, copies=2)
    assert r.status_code == 201
    body = r.json()
    assert r.headers["location"] == f"/loans/{body['id']}"
    assert (body["borrowerId"], body["resourceId"], body["copies"], body["status"]) == \
           ("member-1001", R1, 2, "active")
    assert remaining(availability) == 4066 - 2


def test_get_by_id_and_unknown_id(api, member):
    loan = new_loan(api, member).json()
    assert api.get(f"/loans/{loan['id']}", headers=member).json() == loan
    assert api.get("/loans/does-not-exist", headers=member).status_code == 404


def test_list_filters_by_borrower(api, member):
    new_loan(api, member, borrower="a-1")
    new_loan(api, member, borrower="b-1")
    assert len(api.get("/loans", headers=member).json()) == 2
    assert len(api.get("/loans?borrowerId=a-1", headers=member).json()) == 1


def test_update_changes_copies_and_capacity(api, member, admin, availability):
    loan = new_loan(api, member, copies=1).json()
    r = api.put(f"/loans/{loan['id']}", json={"copies": 3}, headers=admin)
    assert r.status_code == 200 and r.json()["copies"] == 3
    assert remaining(availability) == 4066 - 3
    r = api.put(f"/loans/{loan['id']}", json={"copies": 1}, headers=admin)
    assert r.status_code == 200
    assert remaining(availability) == 4066 - 1


def test_update_unknown_loan_is_404(api, admin):
    assert api.put("/loans/nope", json={"copies": 1}, headers=admin).status_code == 404


def test_delete_cancels_and_releases(api, member, admin, availability):
    loan = new_loan(api, member, copies=3).json()
    assert api.delete(f"/loans/{loan['id']}", headers=admin).status_code == 204
    assert remaining(availability) == 4066
    assert api.get(f"/loans/{loan['id']}", headers=member).json()["status"] == "cancelled"


def test_duplicate_cancel_is_409_and_does_not_release_twice(api, member, admin, availability):
    a = new_loan(api, member, borrower="a-1", copies=2).json()
    new_loan(api, member, borrower="b-1", copies=2)
    assert api.delete(f"/loans/{a['id']}", headers=admin).status_code == 204
    assert api.delete(f"/loans/{a['id']}", headers=admin).status_code == 409
    assert remaining(availability) == 4066 - 2  # only b-1's copies remain held


def test_cannot_update_a_cancelled_loan(api, member, admin):
    loan = new_loan(api, member).json()
    api.delete(f"/loans/{loan['id']}", headers=admin)
    assert api.put(f"/loans/{loan['id']}", json={"copies": 2}, headers=admin).status_code == 409


def test_validation_errors_return_422_and_change_nothing(api, member, availability):
    bad = [
        {"borrowerId": "", "resourceId": R1, "copies": 1},
        {"borrowerId": "bad id!", "resourceId": R1, "copies": 1},
        {"borrowerId": "m-1", "resourceId": R1, "copies": 0},
        {"borrowerId": "m-1", "resourceId": R1, "copies": -1},
        {"borrowerId": "m-1", "resourceId": R1, "copies": "2"},
        {"borrowerId": "m-1", "resourceId": R1, "copies": True},
        {"borrowerId": "m-1", "resourceId": R1},
        {"borrowerId": "m-1", "resourceId": R1, "copies": 1, "extra": "x"},
    ]
    for payload in bad:
        assert api.post("/loans", json=payload, headers=member).status_code == 422, payload
    assert api.post("/loans", content="{not json", headers={**member, "Content-Type": "application/json"}
                    ).status_code == 422
    assert remaining(availability) == 4066
    assert api.get("/loans", headers=member).json() == []


def test_unknown_resource_is_404_and_creates_nothing(api, member):
    assert new_loan(api, member, resource="4046-R9").status_code == 404
    assert api.get("/loans", headers=member).json() == []


def test_openapi_document_is_published(api):
    spec = api.get("/openapi.json").json()
    assert {"/loans", "/loans/{loan_id}"} <= set(spec["paths"])
    assert "examples" in spec["components"]["schemas"]["LoanCreate"]
