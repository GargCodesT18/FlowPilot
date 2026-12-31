"""Restricted, opt-in synthetic Supabase acceptance run. Never load PayPal settings."""

import argparse
import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from threading import Barrier
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import httpx
from fastapi.testclient import TestClient

from flowpilot.api import build
from flowpilot.auth import SupabaseAuth
from flowpilot.config import _load, is_supabase_pooler
from flowpilot.planner import EXAMPLE
from flowpilot.store import Owner, Postgres, Store
from scripts.verify_postgres import denied, require, rollback

FIELDS = (
    "FLOWPILOT_PUBLISHABLE",
    "FLOWPILOT_TEST_AUTH_ADMIN",
    "FLOWPILOT_TEST_DB_B_PASSWORD",
)


def preflight(
    project: str, prompt: bool = False
) -> tuple[Postgres, Postgres, dict[str, str]]:
    require(bool(re.fullmatch("[a-z0-9]{20}", project)), "Invalid project reference")
    a = Postgres.from_environment(local=True)
    require(
        a.user == f"flowpilot_tenant_a.{project}"
        and is_supabase_pooler(a.host)
        and a.root_cert is None,
        "Expected isolated tenant A with bundled CA",
    )
    settings = _load(FIELDS, local=True)
    if not prompt and not settings[FIELDS[0]]:
        local = _load(("SUPABASE_URL", "SUPABASE_PUBLISHABLE_KEY"), local=True)
        url = urlsplit(local["SUPABASE_URL"])
        if url.scheme == "https" and url.netloc == f"{project}.supabase.co":
            settings[FIELDS[0]] = local["SUPABASE_PUBLISHABLE_KEY"]
    if prompt:
        from tkinter import Tk, simpledialog

        root = Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        try:
            for key in FIELDS:
                settings[key] = (
                    simpledialog.askstring(
                        "FlowPilot | Synthetic Supabase verification",
                        key,
                        show="*",
                        parent=root,
                    )
                    or ""
                )
                require(bool(settings[key]), "Cancelled before any changes")
        finally:
            root.destroy()
    for key in FIELDS:
        if not prompt:
            settings[key] = os.environ.get(key) or settings[key]
        if not settings[key]:
            print("Runtime input needed:", key, flush=True)
    with httpx.Client(timeout=8, trust_env=False) as client:
        keys = (
            client.get(f"https://{project}.supabase.co/auth/v1/.well-known/jwks.json")
            .raise_for_status()
            .json()["keys"]
        )
        require(
            any(
                k.get("alg") == "ES256"
                and k.get("kty") == "EC"
                and k.get("crv") == "P-256"
                for k in keys
            ),
            "No ES256 verification key",
        )
    print("Supabase ES256 JWKS available", flush=True)
    first = a.mapped_tenant()
    print("Tenant A verified via TLS and restricted role", flush=True)
    require(all(settings.values()), "Incomplete runtime configuration. No mutations.")
    b = Postgres(
        a.host,
        f"flowpilot_tenant_b.{project}",
        settings["FLOWPILOT_TEST_DB_B_PASSWORD"],
    )
    require(b.mapped_tenant() != first, "Expected distinct mappings")
    print("Tenant B verified via TLS with separate mapping", flush=True)
    return a, b, settings


WORK = "/api/v1/workflows"
SESSION = "/api/v1/session"


def concurrent_approval(client: TestClient, path: str, body: dict[str, str]) -> None:
    """Race identical decisions on the signed-in synthetic mock workflow only."""
    start = Barrier(4)

    def decide(_: int) -> int:
        start.wait(timeout=10)
        return client.post(path + "/decision", json=body).status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        statuses = sorted(pool.map(decide, range(4)))
    require(statuses == [200, 409, 409, 409], "Expected one successful approval")


def check_pair(
    clients: list[TestClient],
    credentials: list[dict[str, str]],
    owners: list[Owner],
    databases: tuple[Postgres, Postgres] | None = None,
) -> None:
    proposals = []
    for i, client in enumerate(clients):
        require(client.get(WORK).status_code == 401, "Unauthenticated read")
        require(
            client.post(SESSION, json=credentials[i]).status_code == 200, "Login failed"
        )
        session = client.get(SESSION).json()
        require(
            session["actor"] == str(owners[i].actor)
            and session["tenant"] == str(owners[i].tenant),
            "Incorrect membership",
        )
        require(client.get(WORK).json() == [], "Expected fresh synthetic operator")
    print("Two authenticated API sessions, ES256 and membership passed", flush=True)
    for client in clients:
        data = {"request_id": str(uuid4()), "text": EXAMPLE}
        response = client.post(WORK, json=data)
        require(response.status_code == 201, "Proposal failed")
        proposals.append(response.json())
        require(client.post(WORK, json=data).status_code == 409, "Duplicate accepted")
    if databases:
        for i, database in enumerate(databases):
            store = Store(database, owners[i], "mock")
            workflow = store.read(proposals[i]["id"])
            rollback(store, workflow)
            denied(databases[1 - i], owners[i], workflow)
        print(
            "Both synthetic rows passed rollback and cross-login RLS checks", flush=True
        )
    for i, client in enumerate(clients):
        other = proposals[1 - i]
        path = WORK + "/" + other["id"]
        require(client.get(path).status_code == 404, "Foreign detail exposed")
        require(
            client.post(
                path + "/decision",
                json={"decision": "approve", "digest": other["digest"]},
            ).status_code
            == 409,
            "Foreign decision accepted",
        )
        require(
            [w["id"] for w in client.get(WORK).json()] == [proposals[i]["id"]],
            "List isolation failed",
        )
    print(
        "Both directions: isolated listing, detail, decision and duplicate refusal passed",
        flush=True,
    )
    for i, client in enumerate(clients):
        w = proposals[i]
        path = WORK + "/" + w["id"]
        body = {"decision": "reject" if i else "approve", "digest": w["digest"]}
        require(
            client.post(
                path + "/decision", json={**body, "digest": "0" * 64}
            ).status_code
            == 409,
            "Stale digest accepted",
        )
        if i:
            response = client.post(path + "/decision", json=body)
            require(response.status_code == 200, "Rejection failed")
        else:
            concurrent_approval(client, path, body)
        require(
            client.post(path + "/decision", json=body).status_code == 409,
            "Replay accepted",
        )
        expected = (
            ["PROPOSED", "REJECTED"]
            if i
            else ["PROPOSED", "APPROVED", "EXECUTING", "MOCK_DRAFT_CREATED"]
        )
        detail = client.get(path).json()
        require(
            detail["history"] == expected
            and detail["digest"] == w["digest"]
            and detail["status"] == expected[-1]
            and detail["total"] == "180.00"
            and detail["provider_id"] == (None if i else "mock-" + w["operation"]),
            "Unexpected decision or audit history",
        )
        require(
            client.request("DELETE", SESSION, json={}).status_code == 200,
            "Logout failed",
        )
        require(client.get(WORK).status_code == 401, "Logout ineffective")
        require(
            client.post(SESSION, json=credentials[1 - i]).status_code == 403,
            "Nonmember admitted",
        )
    print(
        "One mock completion, one rejection, replay, audit, logout and nonmember denial passed",
        flush=True,
    )


def provision(project: str, a: Postgres, b: Postgres, settings: dict[str, str]) -> None:
    auth = SupabaseAuth(project, settings[FIELDS[0]])
    admin = settings.pop(FIELDS[1])
    require(admin.startswith("sb_secret_"), "Dedicated Auth admin secret required")
    owners = []
    credentials = []
    # Fixed aliases prevent a repeated run from creating additional accounts.
    with httpx.Client(
        base_url=f"https://{project}.supabase.co/auth/v1/",
        headers={"apikey": admin},
        trust_env=False,
        timeout=10,
    ) as client:
        for suffix, database in zip(("a", "b"), (a, b), strict=True):
            login = {
                "email": f"flowpilot-phase3-{suffix}@example.test",
                "password": token_urlsafe(36) + "!8Zx",
            }
            result = client.post("admin/users", json={**login, "email_confirm": True})
            require(
                result.status_code in (200, 201),
                f"Auth provisioning stopped (HTTP {result.status_code}). Check synthetic resources before retry.",
            )
            user = result.json()
            require(
                user["email"] == login["email"] and bool(user["email_confirmed_at"]),
                "Unexpected Auth response",
            )
            credentials.append(login)
            owners.append(Owner(database.mapped_tenant(), UUID(user["id"])))
            print(f"Created synthetic operator {suffix.upper()}", flush=True)
    with TemporaryDirectory() as folder:
        clients = []
        for owner, database, suffix in zip(owners, (a, b), ("a", "b"), strict=True):
            origin = f"https://{suffix}.example.test"
            app = build(
                Path(folder) / suffix, database, {owner.actor: owner}, origin, auth
            )
            clients.append(
                TestClient(
                    app, base_url=origin, headers={"Origin": origin, "X-FlowPilot": "1"}
                )
            )
        with clients[0], clients[1]:
            check_pair(clients, credentials, owners, (a, b))
        # Fresh connections after both HTTP applications have stopped.
        for i, database in enumerate((a, b)):
            store = Store(database, owners[i], "mock")
            rows = store.recent()
            require(len(rows) == 1, "Unexpected persisted workflow count")
            _, workflow, events = rows[0]
            require(
                workflow.status == ("REJECTED" if i else "MOCK_DRAFT_CREATED")
                and [event for event, _ in events] == store.history(workflow.id)
                and store.read(workflow.id) == workflow,
                "Durable workflow or event mismatch",
            )
        print("Fresh PostgreSQL reads matched the completed mock workflows", flush=True)
        for database, foreign in ((a, owners[1]), (b, owners[0])):
            require(
                not Store(database, foreign, "mock").recent(), "Cross-login RLS failure"
            )
        print("Independent login RLS denial passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--isolated-project", required=True)
    parser.add_argument("--provision-two", action="store_true")
    parser.add_argument("--prompt", action="store_true")
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    try:
        setup = preflight(args.isolated_project, args.prompt)
        if args.provision_two:
            provision(args.isolated_project, *setup)
    except Exception as exc:
        raise SystemExit(
            f"Stopped ({type(exc).__name__}). No automatic retry."
        ) from None
