"""Opt-in, two-login PostgreSQL checks. Persists synthetic rows, never calls PayPal."""

import argparse
import logging
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from uuid import UUID, uuid4

from psycopg import Connection
from psycopg.errors import InsufficientPrivilege, UniqueViolation

from flowpilot.config import is_supabase_pooler
from flowpilot.ledger import Decision, Refused
from flowpilot.planner import EXAMPLE
from flowpilot.store import Owner, Postgres, Store, Workflow
from flowpilot.workflow import MockExecutor, Runner


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def tenant(database: Postgres) -> UUID:
    with database.connect() as db:
        db.execute("SET TRANSACTION READ ONLY")
        db.execute("SET LOCAL ROLE flowpilot_worker")
        (mapping,) = db.execute(
            "SELECT session_user, current_user, login, tenant FROM flowpilot.tenant_logins"
        ).fetchall()
        role = database.user.split(".")[0]
        require(
            db.pgconn.ssl_in_use and mapping[:3] == (role, "flowpilot_worker", role),
            "Unexpected TLS or tenant identity",
        )
        return UUID(mapping[3])


def second_login(first: Postgres, ref: str) -> Postgres:
    from tkinter import Tk, simpledialog

    root = Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        password = simpledialog.askstring(
            "FlowPilot | Supabase verification",
            "Enter the flowpilot_tenant_b database password.\n"
            "Only for this local verification run. No PayPal actions.",
            show="*",
            parent=root,
        )
    finally:
        root.destroy()
    if not password:
        raise SystemExit("Verification cancelled.")
    return Postgres(first.host, f"flowpilot_tenant_b.{ref}", password)


@contextmanager
def rollback_only(store: Store) -> Iterator[Connection]:
    with store.transaction() as db:
        if not isinstance(db, Connection):
            raise TypeError("PostgreSQL required")
        with db.transaction(force_rollback=True):
            yield db


def denied(
    database: Postgres, owner: Owner, workflow: Workflow, *, wrong_actor: bool = False
) -> None:
    # Deliberately set a different tenant or actor. No ownership predicates in SQL.
    with rollback_only(Store(database, owner, "mock")) as db:
        for query in (
            "SELECT id FROM workflows WHERE id=%s",
            "SELECT event FROM events WHERE workflow=%s",
            "UPDATE workflows SET status='FAILED' WHERE id=%s RETURNING id",
        ):
            require(
                not db.execute(query, (workflow.id,)).fetchall(),
                "Unexpected row visibility",
            )
        if wrong_actor:
            return
        try:
            with db.transaction():
                db.execute(
                    """INSERT INTO workflows
                    (id,tenant,actor,proposal,payload,created,expires,operation,digest,status)
                    VALUES (%s,%s,%s,%s,'{}',1,2,%s,%s,'PROPOSED')""",
                    (
                        uuid4().hex,
                        str(owner.tenant),
                        str(owner.actor),
                        uuid4().hex,
                        uuid4().hex,
                        "0" * 64,
                    ),
                )
        except InsufficientPrivilege:
            return
        raise SystemExit("Cross-tenant insert unexpectedly allowed")


def rollback(store: Store, w: Workflow) -> None:
    with rollback_only(store) as db:
        try:
            with db.transaction():
                changed = db.execute(
                    "UPDATE workflows SET status='APPROVED' WHERE id=%s AND status='PROPOSED'",
                    (w.id,),
                )
                require(changed.rowcount == 1, "Rollback test missed its target")
                db.execute(
                    """INSERT INTO events(workflow,tenant,actor,event,digest,recorded)
                    SELECT workflow,tenant,actor,event,digest,recorded FROM events WHERE workflow=%s""",
                    (w.id,),
                )
        except UniqueViolation:
            pass
        else:
            raise SystemExit("Duplicate event accepted")
        require(
            db.execute("SELECT status FROM workflows WHERE id=%s", (w.id,)).fetchone()
            == ("PROPOSED",),
            "Failed event did not roll back status",
        )
    require(
        store.read(w.id) == w and store.history(w.id) == ["PROPOSED"],
        "Rollback did not persist",
    )


def race(database: Postgres, owner: Owner, path: Path, w: Workflow) -> None:
    calls = []
    barrier = Barrier(4)

    class Counter(MockExecutor):
        def create_draft(self, workflow: Workflow):
            calls.append(workflow.operation)
            return super().create_draft(workflow)

    def approve(_: int) -> str:
        runner = Runner(database, path, owner, provider=Counter())
        barrier.wait(timeout=20)
        try:
            return runner.decide(w.id, w.digest, Decision.APPROVE).status
        except Refused:
            return "refused"

    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(approve, range(4)))
    require(
        results.count("refused") == 3 and calls == [w.operation],
        "Expected one dispatch",
    )
    runner = Runner(database, path, owner)
    require(
        runner.history(w.id)
        == ["PROPOSED", "APPROVED", "EXECUTING", "MOCK_DRAFT_CREATED"],
        "Invalid execution history",
    )
    result = runner.recover(w.id)
    require(result.provider_id == "mock-" + w.operation, "Unexpected persisted result")
    try:
        runner.decide(w.id, w.digest, Decision.APPROVE)
    except Refused:
        return
    raise SystemExit("Replay accepted")


def verify(ref: str, path: Path) -> None:
    a = Postgres.from_environment(local=True)
    require(
        is_supabase_pooler(a.host)
        and a.root_cert is None
        and a.user == f"flowpilot_tenant_a.{ref}",
        "Expected the isolated tenant A pooler using the bundled CA",
    )
    owner = Owner(tenant(a), uuid4())
    b = second_login(a, ref)
    other = Owner(tenant(b), owner.actor)
    require(other.tenant != owner.tenant, "Expected distinct tenants")
    print("Authenticated two TLS sessions with distinct mappings", flush=True)
    first = Runner(a, path, owner).start(EXAMPLE)
    second = Runner(b, path, other).start(EXAMPLE)
    require(Runner(a, path, owner).read(first.id) == first, "Persistence check failed")
    denied(b, owner, first)
    denied(a, other, second)
    denied(a, Owner(owner.tenant, uuid4()), first, wrong_actor=True)
    print("Persistence, cross-login and actor isolation passed", flush=True)
    rollback(Store(a, owner, "mock"), first)
    rejected = Runner(b, path, other).decide(second.id, second.digest, Decision.REJECT)
    require(rejected.status == "REJECTED", "Rejection failed")
    print("Rollback, duplicate audit and rejection passed", flush=True)
    race(a, owner, path, first)
    print(
        "Four competing decisions, one mock dispatch, restart and replay passed",
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--isolated-project", required=True)
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    try:
        with TemporaryDirectory() as folder:
            verify(args.isolated_project, Path(folder) / "checks.sqlite")
    except Exception as exc:
        raise SystemExit(
            f"Verification stopped ({type(exc).__name__}). No automatic retry."
        ) from None
