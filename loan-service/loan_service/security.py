"""JWT validation (signature, expiry, issuer, audience) and role checks."""
from dataclasses import dataclass

import jwt
from fastapi import Depends, HTTPException, Request, WebSocket
from fastapi.security import HTTPBearer

ALGORITHM = "HS256"

# Only documents the scheme in OpenAPI (Swagger "Authorize" button); validation is done below.
bearer_scheme = HTTPBearer(auto_error=False, bearerFormat="JWT", description="HS256 JWT with role claim")


@dataclass(frozen=True)
class Principal:
    subject: str
    role: str


def decode_token(token: str, settings) -> Principal:
    """Return the caller or raise jwt.PyJWTError."""
    claims = jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=[ALGORITHM],  # pinned: never trust the token's own "alg"
        audience=settings.jwt_audience,
        issuer=settings.jwt_issuer,
        options={"require": ["exp", "iss", "aud", "sub"]},
    )
    return Principal(subject=str(claims["sub"]), role=str(claims.get("role", "member")))


def _bearer(header: str | None) -> str | None:
    if not header:
        return None
    scheme, _, token = header.partition(" ")
    return token.strip() if scheme.lower() == "bearer" and token.strip() else None


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status_code=401, detail=detail, headers={"WWW-Authenticate": "Bearer"})


def current_user(request: Request, _scheme=Depends(bearer_scheme)) -> Principal:
    token = _bearer(request.headers.get("authorization"))
    if token is None:
        raise _unauthorized("Missing bearer token")
    try:
        return decode_token(token, request.app.state.settings)
    except jwt.PyJWTError:
        raise _unauthorized("Invalid or expired token")


def admin_user(user: Principal = Depends(current_user)) -> Principal:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator role required")
    return user


def websocket_user(ws: WebSocket) -> Principal | None:
    """Authenticate the WebSocket handshake. Token may be a bearer header or ?token=."""
    token = _bearer(ws.headers.get("authorization")) or ws.query_params.get("token")
    if not token:
        return None
    try:
        return decode_token(token, ws.app.state.settings)
    except jwt.PyJWTError:
        return None
