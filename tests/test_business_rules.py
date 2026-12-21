"""Business rule: a borrower may hold no more than 3 active copies across all titles."""
from conftest import R1, R2, new_loan, remaining


def test_three_copies_in_one_loan_is_allowed(api, member):
    assert new_loan(api, member, copies=3).status_code == 201


def test_four_copies_in_one_loan_is_rejected(api, member, availability):
    r = new_loan(api, member, copies=4)
    assert r.status_code == 422 and "limit is 3" in r.json()["detail"]
    assert remaining(availability) == 4066


def test_limit_applies_across_different_titles(api, member, availability):
    assert new_loan(api, member, resource=R1, copies=2).status_code == 201
    assert new_loan(api, member, resource=R2, copies=1).status_code == 201
    r = new_loan(api, member, resource=R2, copies=1)  # 4th copy, different title
    assert r.status_code == 422
    assert remaining(availability, R1) == 4066 - 2
    assert remaining(availability, R2) == 4071 - 1


def test_limit_is_per_borrower(api, member):
    assert new_loan(api, member, borrower="a-1", copies=3).status_code == 201
    assert new_loan(api, member, borrower="b-1", copies=3).status_code == 201


def test_cancelled_loans_stop_counting(api, member, admin):
    loan = new_loan(api, member, copies=3).json()
    assert new_loan(api, member, copies=1).status_code == 422
    api.delete(f"/loans/{loan['id']}", headers=admin)
    assert new_loan(api, member, copies=3).status_code == 201


def test_update_enforces_the_rule_and_leaves_state_unchanged(api, member, admin, availability):
    a = new_loan(api, member, copies=2).json()
    new_loan(api, member, resource=R2, copies=1)
    r = api.put(f"/loans/{a['id']}", json={"copies": 3}, headers=admin)  # 3 + 1 = 4
    assert r.status_code == 422
    assert api.get(f"/loans/{a['id']}", headers=member).json()["copies"] == 2
    assert remaining(availability, R1) == 4066 - 2


def test_update_up_to_exactly_the_limit_is_allowed(api, member, admin):
    a = new_loan(api, member, copies=1).json()
    new_loan(api, member, resource=R2, copies=1)
    assert api.put(f"/loans/{a['id']}", json={"copies": 2}, headers=admin).status_code == 200
