"""Single-worker API. Hosted and local demo factories are intentionally separate."""

import json
import os
import re
import time
from pathlib import Path
from tempfile import TemporaryFile
from threading import Lock
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from starlette.concurrency import run_in_threadpool

from .auth import Sessions, SupabaseAuth
from .invoice import Invoice
from .ledger import Decision, Refused
from .paypal import PayPalSandbox
from .planner import (
    PlanningError,
    Provider,
    Unavailable,
    _unique,
    configured_provider,
    interpret,
    plan_invoice,
)
from .store import Owner, Postgres, Store, Workflow
from .webhooks import Inbox
from .workflow import MockExecutor, Runner

ROOT = Path(__file__).resolve().parents[2]
HOOK = "/api/v1/webhooks/paypal"
LOCAL = "http://127.0.0.1:8000"
DEMO = Owner(UUID(int=1), UUID(int=2))


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class Login(Input):
    email: str = Field(default="", max_length=254)
    password: SecretStr = Field(default=SecretStr(""), max_length=256)


class ProposalInput(Input):
    request_id: UUID
    invoice: Invoice | None = None
    task: str | None = Field(default=None, max_length=240)
    text: str | None = Field(default=None, max_length=1000)


class Review(Input):
    decision: Literal["approve", "reject"]
    digest: str = Field(pattern="^[0-9a-f]{64}$")


def summary(w: Workflow) -> dict:
    p = w.proposal
    expired = w.status in {"PROPOSED", "APPROVED"} and p.expires <= time.time()
    return dict(
        id=w.id,
        operation=w.operation,
        proposal=p.id,
        created=p.created,
        expires=p.expires,
        invoice=p.invoice.model_dump(),
        total=str(p.invoice.total),
        digest=w.digest,
        status="EXPIRED" if expired else w.status,
        provider_id=w.provider_id,
    )


def _boundary(origin: str, local: bool, inbox: Inbox | None) -> FastAPI:
    app = FastAPI(openapi_url=None, redirect_slashes=False)
    limits: dict[tuple[str, str], int] = {}
    window = 0

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError) -> Response:
        return Response(status_code=422)

    @app.middleware("http")
    async def boundary(request: Request, call_next) -> Response:
        nonlocal window
        path = request.url.path
        source = request.client.host if request.client else ""
        try:
            if path == HOOK and (
                any(
                    len(request.headers.getlist(k)) != 1
                    for k in request.headers
                    if k.startswith("paypal-")
                )
                or request.headers.get("content-encoding")
            ):
                raise HTTPException(400)
            if request.headers.getlist("host") != [urlsplit(origin).netloc] or (
                local and source != "127.0.0.1"
            ):
                raise HTTPException(403)
            if int(time.monotonic() // 60) != window:
                limits.clear()
                window = int(time.monotonic() // 60)
            if path.startswith("/api/") and path != "/api/v1/health":
                group = (
                    "login"
                    if path == "/api/v1/session" and request.method == "POST"
                    else "writes"
                    if request.method != "GET"
                    else "reads"
                )
                key = (source, group)
                if key not in limits and len(limits) >= 10000:
                    raise HTTPException(429)
                limits[key] = limits.get(key, 0) + 1
                if limits[key] > {"login": 10, "writes": 40, "reads": 180}[group]:
                    raise HTTPException(429)
            if request.method not in {"GET", "HEAD"}:
                if path != HOOK and (
                    request.headers.getlist("origin") != [origin]
                    or request.headers.get("x-flowpilot") != "1"
                ):
                    raise HTTPException(403)
                if (
                    request.headers.get("content-type", "").split(";")[0]
                    != "application/json"
                ):
                    raise HTTPException(415)
                maximum = 131072 if path == HOOK else 8192
                size = request.headers.get("content-length", "")
                if not size.isdecimal() or len(size) > 7 or int(size) > maximum:
                    raise HTTPException(413)
                if (
                    len(request.headers.getlist("content-length")) != 1
                    or "transfer-encoding" in request.headers
                ):
                    raise HTTPException(400)
                raw = await request.body()
                if len(raw) != int(size):
                    raise HTTPException(400)
                try:
                    if not isinstance(
                        json.loads(raw.decode(), object_pairs_hook=_unique), dict
                    ):
                        raise ValueError
                except (ValueError, RecursionError):
                    raise HTTPException(400) from None
            response = await call_next(request)
            status = response.status_code
        except HTTPException as e:
            status = e.status_code
        except Refused:
            status = 409
        except Exception:
            # No provider exception, validation input or traceback crosses this boundary.
            status = 503
        if status >= 400:
            response = JSONResponse(
                {"code": status, "correlation_id": uuid4().hex}, status_code=status
            )
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
                "Content-Security-Policy": "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
            }
        )
        if not local:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    @app.post(HOOK, status_code=204)
    async def webhook(request: Request) -> Response:
        if not inbox:
            raise HTTPException(404)
        await run_in_threadpool(
            inbox.receive, dict(request.headers), await request.body()
        )
        return Response(status_code=204)

    return app


def build(
    directory: Path,
    database: Path | Postgres,
    members: dict[UUID, Owner],
    origin: str,
    auth: SupabaseAuth | None = None,
    sandbox: PayPalSandbox | None = None,
    inbox: Inbox | None = None,
    planner: Provider | None = None,
) -> FastAPI:
    local = auth is None
    if local and (
        origin != LOCAL
        or sandbox
        or isinstance(database, Postgres)
        or members != {DEMO.actor: DEMO}
    ):
        raise ValueError("Unsafe demo configuration")
    if not local and not re.fullmatch(r"https://[a-z0-9.-]+", origin):
        raise ValueError("HTTPS origin required")
    directory.mkdir(parents=True, exist_ok=True)
    app = _boundary(origin, local, inbox)
    sessions = Sessions(members)
    planning = Lock()
    provider = sandbox or MockExecutor()
    cookie = "fp_demo" if local else "__Host-flowpilot"

    def owner(request: Request) -> Owner:
        return sessions.resolve(request.cookies.get(cookie, ""))[0]

    def runner(request: Request) -> Runner:
        return Runner(database, directory / "graph.sqlite", owner(request), provider)

    @app.get("/api/v1/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/api/v1/session")
    def account(request: Request) -> dict:
        result: dict = {
            "demo": local,
            "provider": "PayPal sandbox" if sandbox else "Mock",
        }
        try:
            member, session = sessions.resolve(request.cookies.get(cookie, ""))
        except HTTPException as exc:
            if exc.status_code == 401:
                return result
            raise
        return dict(
            result,
            planner="live" if planner is not None else "mock",
            actor=member.actor,
            tenant=member.tenant,
            started=session.started,
            activity=sessions.activity(member),
            until=session.until,
            recipient=sandbox.recipient if sandbox else None,
        )

    @app.post("/api/v1/session")
    def login(body: Login, request: Request, response: Response) -> dict:
        if auth:
            if not body.email or not body.password.get_secret_value():
                raise HTTPException(401)
            actor, expiry = auth.authenticate(
                body.email, body.password.get_secret_value()
            )
        else:
            actor, expiry = DEMO.actor, time.time() + 900
        sessions.revoke(request.cookies.get(cookie, ""))
        handle = sessions.issue(actor, expiry)
        response.set_cookie(
            cookie,
            handle,
            max_age=900,
            httponly=True,
            secure=not local,
            samesite="strict",
        )
        return {"signed_in": True}

    @app.delete("/api/v1/session")
    def logout(request: Request, response: Response) -> dict:
        sessions.revoke(request.cookies.get(cookie, ""))
        response.delete_cookie(
            cookie, secure=not local, httponly=True, samesite="strict"
        )
        return {"signed_in": False}

    @app.get("/api/v1/workflows")
    def workflows(request: Request, before: int = 2**63 - 1) -> list[dict]:
        if not 0 < before < 2**63:
            raise HTTPException(422)
        rows = Store(database, owner(request), provider.target).recent(before)
        return [
            dict(
                summary(w),
                cursor=str(seq),
                events=[(event, at) for event, at, _ in events],
                http_status=[code for _, _, code in events],
            )
            for seq, w, events in rows
        ]

    @app.post("/api/v1/workflows", status_code=201)
    def propose(body: ProposalInput, request: Request) -> dict:
        engine = runner(request)
        if sum(x is not None for x in (body.task, body.text, body.invoice)) != 1:
            raise HTTPException(422)
        if body.task is not None:
            if not planning.acquire(blocking=False):
                raise HTTPException(429)
            try:
                member = owner(request)
                if Store(database, member, provider.target).recorded(body.request_id):
                    raise Refused("Duplicate request")
                invoice = interpret(body.task, planner)
                if member != owner(request) or (
                    sandbox and invoice.customer_name != "Demo Studio"
                ):
                    raise HTTPException(403)
                return summary(engine.prepare(invoice, request_id=body.request_id))
            except Unavailable:
                raise HTTPException(502) from None
            except PlanningError:
                raise HTTPException(422) from None
            finally:
                planning.release()
        try:
            invoice = body.invoice or plan_invoice(body.text or "")
        except ValueError:
            raise HTTPException(422) from None
        if invoice.total <= 0 or (sandbox and invoice.customer_name != "Demo Studio"):
            raise HTTPException(422)
        return summary(engine.prepare(invoice, request_id=body.request_id))

    @app.get("/api/v1/workflows/{key}")
    def detail(key: str, request: Request) -> dict:
        engine = runner(request)
        try:
            return dict(summary(engine.read(key)), history=engine.history(key))
        except Refused:
            raise HTTPException(404) from None

    @app.post("/api/v1/workflows/{key}/decision")
    def decide(key: str, body: Review, request: Request) -> dict:
        return summary(
            runner(request).decide(key, body.digest, Decision(body.decision))
        )

    @app.get("/")
    @app.get("/{page}")
    def frontend(page: str = "index.html") -> FileResponse:
        assets = ROOT / "frontend"
        if page in {"index.html", "style.css", "mark.svg"}:
            return FileResponse(assets / page)
        if page in {
            "app.js",
            "money.js",
            "chart.js",
            "timeline.js",
            "three.module.js",
            "three.core.js",
            "three-license.txt",
        }:
            return FileResponse(assets / "dist" / page)
        raise HTTPException(404)

    return app


def demo() -> FastAPI:
    folder = ROOT / ".local" / "demo"
    return build(
        folder,
        folder / "ledger.sqlite",
        {DEMO.actor: DEMO},
        LOCAL,
        planner=configured_provider(),
    )


def hosted() -> FastAPI:
    env = os.environ
    if env.get("PAYPAL_MODE", "sandbox") != "sandbox":
        raise ValueError("Sandbox only")
    folder = Path(env["FLOWPILOT_DATA"])
    tenant = UUID(env["FLOWPILOT_TENANT"])
    members = {
        UUID(a): Owner(tenant, UUID(a)) for a in env["FLOWPILOT_MEMBERS"].split(",")
    }
    auth = SupabaseAuth(env["FLOWPILOT_PROJECT"], env["FLOWPILOT_PUBLISHABLE"])
    database = Postgres.from_environment()
    provider = None
    inbox = None
    mode = env.get("FLOWPILOT_PROVIDER", "mock")
    if mode == "paypal-sandbox":
        provider = PayPalSandbox.from_environment(enable_network=True)
        member = members[UUID(env["FLOWPILOT_WEBHOOK_ACTOR"])]
        if len(members) != 1 or not re.fullmatch(
            "[A-Z0-9-]{1,100}", env["PAYPAL_WEBHOOK_ID"]
        ):
            raise ValueError("Require one sandbox owner and webhook")
        inbox = Inbox(provider, env["PAYPAL_WEBHOOK_ID"], member, database, folder)
    elif mode != "mock":
        raise ValueError("Unknown provider")
    if not folder.is_absolute() or not folder.is_dir():
        raise ValueError("An existing absolute persistent directory is required")
    with TemporaryFile(dir=folder) as probe:
        probe.write(b"ready")
        probe.flush()
        os.fsync(probe.fileno())
    if any(
        not (ROOT / "frontend" / "dist" / name).is_file()
        for name in (
            "app.js",
            "money.js",
            "chart.js",
            "timeline.js",
            "three.module.js",
            "three.core.js",
        )
    ):
        raise ValueError("Build the frontend before starting the hosted service")
    if database.mapped_tenant() != tenant:
        raise ValueError("Tenant mapping mismatch")
    return build(
        folder,
        database,
        members,
        env["FLOWPILOT_ORIGIN"],
        auth,
        provider,
        inbox,
        configured_provider(),
    )
