"""Task 4: WebSocket subscribe, acknowledgement, validation errors and notifications."""
from conftest import R1, R2, new_loan, token


def connect(api):
    return api.websocket_connect(f"/ws?token={token()}")


def test_subscribe_acknowledged_with_current_capacity(api):
    with connect(api) as ws:
        ws.send_json({"action": "subscribe", "resourceId": R1})
        assert ws.receive_json() == {"type": "ack", "action": "subscribe", "resourceId": R1,
                                     "remainingCapacity": 4066}


def test_validation_errors(api):
    with connect(api) as ws:
        for message, fragment in [
            ({"action": "subscribe", "resourceId": "4046-R9"}, "Unknown resource"),
            ({"action": "subscribe"}, "resourceId is required"),
            ({"action": "dance", "resourceId": R1}, "action must be"),
            ([1, 2], "action must be"),
        ]:
            ws.send_json(message)
            reply = ws.receive_json()
            assert reply["type"] == "error" and fragment in reply["message"], message
        ws.send_text("not json")
        assert ws.receive_json()["type"] == "error"
        # the connection survives every error
        ws.send_json({"action": "subscribe", "resourceId": R1})
        assert ws.receive_json()["type"] == "ack"


def test_create_update_cancel_are_pushed_on_one_open_connection(api, member, admin):
    with connect(api) as ws:
        ws.send_json({"action": "subscribe", "resourceId": R1})
        ws.receive_json()

        loan = new_loan(api, member, copies=2).json()
        assert ws.receive_json() == {"transactionId": loan["id"], "resourceId": R1,
                                     "eventType": "created", "remainingCapacity": 4064}

        api.put(f"/loans/{loan['id']}", json={"copies": 3}, headers=admin)
        assert ws.receive_json() == {"transactionId": loan["id"], "resourceId": R1,
                                     "eventType": "updated", "remainingCapacity": 4063}

        api.delete(f"/loans/{loan['id']}", headers=admin)
        assert ws.receive_json() == {"transactionId": loan["id"], "resourceId": R1,
                                     "eventType": "cancelled", "remainingCapacity": 4066}


def test_only_subscribers_of_the_affected_resource_are_notified(api, member):
    with connect(api) as ws:
        ws.send_json({"action": "subscribe", "resourceId": R2})
        ws.receive_json()
        new_loan(api, member, resource=R1)           # not R2: nothing should arrive
        loan = new_loan(api, member, borrower="b-2", resource=R2).json()
        event = ws.receive_json()
        assert event["transactionId"] == loan["id"] and event["resourceId"] == R2


def test_rejected_operations_send_no_event(api, member):
    with connect(api) as ws:
        ws.send_json({"action": "subscribe", "resourceId": R1})
        ws.receive_json()
        assert new_loan(api, member, copies=4).status_code == 422   # rule violation
        ok = new_loan(api, member, borrower="b-3", copies=1).json()
        assert ws.receive_json()["transactionId"] == ok["id"]       # first event is the valid one


def test_unsubscribe_stops_events(api, member):
    with connect(api) as ws:
        ws.send_json({"action": "subscribe", "resourceId": R1}); ws.receive_json()
        ws.send_json({"action": "unsubscribe", "resourceId": R1})
        assert ws.receive_json()["action"] == "unsubscribe"
        new_loan(api, member)
        ws.send_json({"action": "subscribe", "resourceId": R1})
        assert ws.receive_json()["type"] == "ack"  # next message is the ack, not a stale event
