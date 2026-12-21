"""Task 5: JWT validation on REST and the WebSocket handshake, and role restrictions."""
import time

import jwt
import pytest
from starlette.websockets import WebSocketDisconnect

from conftest import R1, SECRET, new_loan, remaining, token


def bearer(tok):
    return {"Authorization": f"Bearer {tok}"}


def test_missing_token_is_401_with_challenge(api):
    r = api.get("/loans")
    assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("make", [
    lambda: "not-a-jwt",
    lambda: token("admin", secret="a-different-secret-that-is-32-bytes!!"),   # bad signature
    lambda: token("admin", ttl=-60),                                          # expired
    lambda: token("admin", issuer="someone-else"),                            # wrong issuer
    lambda: token("admin", audience="another-api"),                           # wrong audience
    lambda: jwt.encode({"sub": "x", "iss": "scm-4046-auth", "aud": "scm-4046-loan-api"},
                       SECRET, algorithm="HS256"),                            # no exp
    lambda: jwt.encode({"sub": "x", "iss": "scm-4046-auth", "aud": "scm-4046-loan-api",
                        "exp": int(time.time()) + 600}, key=None, algorithm="none"),  # alg=none
], ids=["garbage", "bad-signature", "expired", "wrong-issuer", "wrong-audience", "no-exp", "alg-none"])
def test_invalid_tokens_are_rejected(api, make):
    assert api.get("/loans", headers=bearer(make())).status_code == 401


def test_non_bearer_scheme_is_rejected(api):
    assert api.get("/loans", headers={"Authorization": f"Basic {token()}"}).status_code == 401


def test_valid_member_token_can_read_and_create(api, member):
    assert api.get("/loans", headers=member).status_code == 200
    assert new_loan(api, member).status_code == 201


def test_put_and_delete_forbidden_for_non_admin_and_change_nothing(api, member, availability):
    loan = new_loan(api, member, copies=1).json()
    assert api.put(f"/loans/{loan['id']}", json={"copies": 2}, headers=member).status_code == 403
    assert api.delete(f"/loans/{loan['id']}", headers=member).status_code == 403
    after = api.get(f"/loans/{loan['id']}", headers=member).json()
    assert (after["copies"], after["status"]) == (1, "active")
    assert remaining(availability) == 4066 - 1


def test_token_without_role_claim_is_treated_as_member(api):
    tok = jwt.encode({"sub": "x", "iss": "scm-4046-auth", "aud": "scm-4046-loan-api",
                      "exp": int(time.time()) + 600}, SECRET, algorithm="HS256")
    assert api.delete("/loans/anything", headers=bearer(tok)).status_code == 403


def test_admin_endpoints_need_admin(api, member, admin):
    assert api.post("/admin/reset", headers=member).status_code == 403
    assert api.post("/admin/reset").status_code == 401
    assert api.post("/admin/reset", headers=admin).status_code == 200


def test_unauthenticated_request_with_bad_body_gets_401_not_422(api):
    assert api.post("/loans", json={"nonsense": True}).status_code == 401


def test_health_and_docs_are_public(api):
    assert api.get("/health").status_code == 200
    assert api.get("/docs").status_code == 200


def test_service_refuses_to_start_without_a_secret(monkeypatch):
    from loan_service.config import Settings
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(RuntimeError):
        Settings.from_env()


# ---- WebSocket handshake
def test_websocket_handshake_rejects_missing_and_bad_tokens(api):
    for url in ("/ws", "/ws?token=garbage", f"/ws?token={token('member', ttl=-5)}"):
        with pytest.raises(WebSocketDisconnect):
            with api.websocket_connect(url):
                pass


def test_websocket_accepts_query_token_and_bearer_header(api):
    with api.websocket_connect(f"/ws?token={token()}") as ws:
        ws.send_json({"action": "subscribe", "resourceId": R1})
        assert ws.receive_json()["type"] == "ack"
    with api.websocket_connect("/ws", headers=bearer(token())) as ws:
        ws.send_json({"action": "subscribe", "resourceId": R1})
        assert ws.receive_json()["type"] == "ack"


# ---- API documentation must work with no internet access
def test_swagger_ui_is_served_from_local_files_not_a_cdn(api):
    page = api.get("/docs")
    assert page.status_code == 200
    assert "cdn" not in page.text.lower() and "unpkg" not in page.text.lower()
    assert api.get("/swagger-assets/swagger-ui-bundle.js").status_code == 200
    assert api.get("/swagger-assets/swagger-ui.css").status_code == 200


def test_openapi_declares_the_bearer_scheme(api):
    spec = api.get("/openapi.json").json()
    schemes = spec["components"]["securitySchemes"]
    assert any(s.get("scheme") == "bearer" for s in schemes.values())
    assert spec["paths"]["/loans"]["post"]["security"]


def test_bundled_swagger_ui_understands_openapi_3_1(api):
    """FastAPI emits OpenAPI 3.1; Swagger UI 4.x refuses it ("does not specify a valid version field")."""
    assert api.get("/openapi.json").json()["openapi"].startswith("3.1")
    bundle = api.get("/swagger-assets/swagger-ui-bundle.js").text
    assert "5.17.14" in bundle  # vendored Swagger UI 5.x, see static/swagger/LICENSE
