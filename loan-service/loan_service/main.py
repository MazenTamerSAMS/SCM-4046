"""Service A: loan transactions over REST, SOAP and WebSocket."""
import asyncio
import json
import logging
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import grpc
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse, Response as RawResponse
from fastapi.staticfiles import StaticFiles

from loan_service import soap
from loan_service.availability_client import (
    AvailabilityClient, AvailabilityError, AvailabilityRejected, AvailabilityUnavailable)
from loan_service.config import Settings
from loan_service.hub import Hub
from loan_service.models import ErrorBody, Loan, LoanCreate, LoanUpdate
from loan_service.security import Principal, admin_user, current_user, websocket_user
from loan_service.store import LoanStore

log = logging.getLogger("loan")
# Swagger UI 5.x is vendored (Apache-2.0, see static/swagger/LICENSE) so /docs works with no internet.
SWAGGER_DIR = Path(__file__).resolve().parent / "static" / "swagger"
router = APIRouter()

_HTTP_FOR_GRPC = {
    grpc.StatusCode.NOT_FOUND: 404,
    grpc.StatusCode.RESOURCE_EXHAUSTED: 409,
    grpc.StatusCode.ALREADY_EXISTS: 409,
    grpc.StatusCode.FAILED_PRECONDITION: 409,
    grpc.StatusCode.INVALID_ARGUMENT: 422,
}

_ERRORS = {
    401: {"model": ErrorBody, "description": "Missing, invalid or expired token",
          "content": {"application/json": {"example": {"detail": "Invalid or expired token"}}}},
    403: {"model": ErrorBody, "description": "Administrator role required",
          "content": {"application/json": {"example": {"detail": "Administrator role required"}}}},
    404: {"model": ErrorBody, "description": "Loan or resource not found",
          "content": {"application/json": {"example": {"detail": "Loan not found"}}}},
    409: {"model": ErrorBody, "description": "Insufficient capacity or state conflict",
          "content": {"application/json": {"example": {
              "detail": "requested 5000 but only 4066 remaining on 4046-R1"}}}},
    422: {"description": "Validation error or business rule violation",
          "content": {"application/json": {"example": {
              "detail": "Borrower 'member-1001' already holds 2 active copies; the limit is 3 across all titles"}}}},
    503: {"model": ErrorBody, "description": "Availability service unreachable",
          "content": {"application/json": {"example": {"detail": "Availability service unavailable"}}}},
}


def _errors(*codes: int) -> dict:
    return {code: _ERRORS[code] for code in codes}


def _http_error(exc: AvailabilityError) -> HTTPException:
    if isinstance(exc, AvailabilityUnavailable):
        return HTTPException(503, "Availability service unavailable")
    assert isinstance(exc, AvailabilityRejected)
    return HTTPException(_HTTP_FOR_GRPC.get(exc.code, 502), exc.message or "Availability service error")


def _limit_message(borrower: str, held: int, limit: int) -> str:
    return (f"Borrower '{borrower}' already holds {held} active copies; "
            f"the limit is {limit} across all titles")


def _event(loan: Loan, kind: str, remaining: int) -> dict:
    return {"transactionId": loan.id, "resourceId": loan.resourceId,
            "eventType": kind, "remainingCapacity": remaining}


# ---------------------------------------------------------------- REST: loans
@router.post("/loans", response_model=Loan, status_code=201, tags=["loans"],
             summary="Create a loan", responses=_errors(401, 404, 409, 422, 503))
async def create_loan(body: LoanCreate, request: Request, response: Response,
                      user: Principal = Depends(current_user)):
    s = request.app.state
    loan_id = str(uuid.uuid4())
    async with s.lock:
        held = s.store.active_copies(body.borrowerId)
        if held + body.copies > s.settings.max_copies:
            raise HTTPException(422, _limit_message(body.borrowerId, held, s.settings.max_copies))
        try:
            reply = await s.client.reserve(loan_id, body.resourceId, body.copies)
        except AvailabilityError as exc:
            raise _http_error(exc)
        loan = s.store.add(loan_id, body.borrowerId, body.resourceId, body.copies)
    await s.hub.publish(loan.resourceId, _event(loan, "created", reply.remaining))
    response.headers["Location"] = f"/loans/{loan.id}"
    return loan


@router.get("/loans", response_model=list[Loan], tags=["loans"], summary="List loans",
            responses=_errors(401))
async def list_loans(request: Request, borrowerId: str | None = None,
                     user: Principal = Depends(current_user)):
    return request.app.state.store.list(borrowerId)


@router.get("/loans/{loan_id}", response_model=Loan, tags=["loans"], summary="Get a loan by id",
            responses=_errors(401, 404))
async def get_loan(loan_id: str, request: Request, user: Principal = Depends(current_user)):
    loan = request.app.state.store.get(loan_id)
    if loan is None:
        raise HTTPException(404, "Loan not found")
    return loan


@router.put("/loans/{loan_id}", response_model=Loan, tags=["loans"],
            summary="Change the number of copies (admin)", responses=_errors(401, 403, 404, 409, 422, 503))
async def update_loan(loan_id: str, body: LoanUpdate, request: Request,
                      user: Principal = Depends(admin_user)):
    s = request.app.state
    async with s.lock:
        loan = s.store.get(loan_id)
        if loan is None:
            raise HTTPException(404, "Loan not found")
        if loan.status != "active":
            raise HTTPException(409, "Loan is not active")
        others = s.store.active_copies(loan.borrowerId, exclude_id=loan.id)
        if others + body.copies > s.settings.max_copies:
            raise HTTPException(422, _limit_message(loan.borrowerId, others, s.settings.max_copies))
        try:
            reply = await s.client.adjust(loan.id, body.copies)
        except AvailabilityError as exc:
            raise _http_error(exc)
        loan = s.store.set_copies(loan, body.copies)
    await s.hub.publish(loan.resourceId, _event(loan, "updated", reply.remaining))
    return loan


@router.delete("/loans/{loan_id}", status_code=204, tags=["loans"],
               summary="Cancel a loan and release its copies (admin)",
               responses=_errors(401, 403, 404, 409, 503))
async def cancel_loan(loan_id: str, request: Request, user: Principal = Depends(admin_user)):
    s = request.app.state
    async with s.lock:
        loan = s.store.get(loan_id)
        if loan is None:
            raise HTTPException(404, "Loan not found")
        if loan.status != "active":
            raise HTTPException(409, "Loan is already cancelled")
        try:
            reply = await s.client.release(loan.id)
        except AvailabilityError as exc:
            raise _http_error(exc)
        loan = s.store.cancel(loan)
    await s.hub.publish(loan.resourceId, _event(loan, "cancelled", reply.remaining))
    return Response(status_code=204)


@router.post("/admin/reset", tags=["admin"], summary="Reset all data to the seeded state (admin)",
             responses=_errors(401, 403, 503))
async def reset(request: Request, user: Principal = Depends(admin_user)):
    s = request.app.state
    async with s.lock:
        try:
            reply = await s.client.reset()
        except AvailabilityError as exc:
            raise _http_error(exc)
        s.store.clear()
    return {"status": "reset", "resources": reply.resources_loaded}


@router.get("/health", tags=["admin"], summary="Liveness probe")
async def health():
    return {"status": "ok"}


# ----------------------------------------------------------------------- SOAP
@router.get("/soap", include_in_schema=False)
async def soap_wsdl(request: Request):
    location = str(request.base_url).rstrip("/") + "/soap"
    return RawResponse(soap.wsdl(location), media_type="text/xml")


@router.post("/soap", include_in_schema=False)
async def soap_endpoint(request: Request):
    status, xml = await soap.handle(await request.body(), request.app.state.client)
    return RawResponse(xml, status_code=status, media_type="text/xml; charset=utf-8")


# ------------------------------------------------------------------ WebSocket
@router.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    if websocket_user(ws) is None:
        await ws.close(code=1008)  # rejected during the handshake
        return
    await ws.accept()
    s = ws.app.state
    try:
        while True:
            try:
                msg = json.loads(await ws.receive_text())
            except json.JSONDecodeError:
                await ws.send_json({"type": "error", "message": "Message must be valid JSON"})
                continue
            action = msg.get("action") if isinstance(msg, dict) else None
            resource_id = msg.get("resourceId") if isinstance(msg, dict) else None
            if action not in ("subscribe", "unsubscribe"):
                await ws.send_json({"type": "error", "message": "action must be 'subscribe' or 'unsubscribe'"})
                continue
            if not isinstance(resource_id, str) or not resource_id.strip():
                await ws.send_json({"type": "error", "message": "resourceId is required"})
                continue
            try:
                current = await s.client.get_availability(resource_id)
            except AvailabilityRejected:
                await ws.send_json({"type": "error", "message": f"Unknown resource '{resource_id}'"})
                continue
            except AvailabilityUnavailable:
                await ws.send_json({"type": "error", "message": "Availability service unavailable"})
                continue
            if action == "subscribe":
                s.hub.subscribe(resource_id, ws)
            else:
                s.hub.unsubscribe(resource_id, ws)
            await ws.send_json({"type": "ack", "action": action, "resourceId": resource_id,
                                "remainingCapacity": current.remaining})
    except WebSocketDisconnect:
        pass
    finally:
        s.hub.remove(ws)


# ------------------------------------------------------------------------ app
def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.client = AvailabilityClient(settings.availability_addr, settings.grpc_timeout)
        yield
        await app.state.client.close()

    app = FastAPI(
        title="Library Loan Service (SCM-4046)",
        version="1.0.0",
        description="Service A. Loans of library copies; capacity is owned by the availability "
                    "service and reached over gRPC. Authorise with a JWT bearer token; PUT and "
                    "DELETE need the admin role.",
        lifespan=lifespan,
        docs_url=None,  # replaced below so Swagger UI works offline (no CDN)
    )
    app.state.settings = settings
    app.state.store = LoanStore()
    app.state.hub = Hub()
    app.state.lock = asyncio.Lock()
    app.include_router(router)
    app.mount("/swagger-assets", StaticFiles(directory=SWAGGER_DIR), name="swagger-assets")

    @app.get("/docs", include_in_schema=False)
    async def swagger_docs() -> HTMLResponse:
        return get_swagger_ui_html(
            openapi_url="/openapi.json", title=f"{app.title} - Swagger UI",
            swagger_js_url="/swagger-assets/swagger-ui-bundle.js",
            swagger_css_url="/swagger-assets/swagger-ui.css",
            swagger_favicon_url="/swagger-assets/favicon-32x32.png")

    return app


if __name__ == "__main__":
    import uvicorn
    logging.basicConfig(level=logging.INFO)
    uvicorn.run(create_app(), host="0.0.0.0", port=8080)
