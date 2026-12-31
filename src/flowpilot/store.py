"""Short business transactions. Graph checkpoints never grant permission."""

import hashlib
import json
import sqlite3
import ssl
import time
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID, uuid4

import psycopg

from .config import is_supabase_pooler, settings
from .invoice import Invoice
from .ledger import Decision, Proposal, Refused

_POOLER_CA = Path(__file__).with_name("supabase-root-2021.crt")
_POOLER_CA_SHA256 = "807025ad50d4ed219d2c9c7d299c004f824eb00cf7f65afef607d07b72e6cafa"


class StorageError(RuntimeError):
    """Reload authoritative state before attempting recovery."""


@dataclass(frozen=True)
class Owner:
    """Trusted backend identity, never constructed from a graph or decision body."""

    tenant: UUID
    actor: UUID

    def __post_init__(self) -> None:
        if not all(
            type(value) is UUID and value.int for value in (self.tenant, self.actor)
        ):
            raise Refused("Invalid identity")


@dataclass(frozen=True)
class Workflow:
    id: str
    proposal: Proposal = field(repr=False)
    operation: str
    digest: str
    status: str
    provider_id: str | None = None
    provider_status: str | None = None


@dataclass(frozen=True, repr=False)
class Postgres:
    """Server-only Supabase connection settings."""

    host: str
    user: str
    password: str = field(repr=False)
    root_cert: Path | None = None

    @classmethod
    def from_environment(cls, *, local: bool = False) -> "Postgres":
        config = settings("postgres", local=local)
        return cls(
            config["FLOWPILOT_DB_HOST"],
            config["FLOWPILOT_DB_USER"],
            config["FLOWPILOT_DB_PASSWORD"],
            Path(config["FLOWPILOT_DB_CA"]) if config["FLOWPILOT_DB_CA"] else None,
        )

    def _trusted_root(self) -> Path:
        if self.root_cert is not None:
            if not self.root_cert.is_file():
                raise StorageError("Invalid FLOWPILOT_DB_CA")
            return self.root_cert.absolute()
        if not is_supabase_pooler(self.host):
            raise StorageError("FLOWPILOT_DB_CA required for this host")
        try:
            pem = _POOLER_CA.read_text(encoding="ascii")
            der = ssl.PEM_cert_to_DER_cert(pem)
            # Reject extra trust anchors, even if the first certificate matches.
            if (
                pem != ssl.DER_cert_to_PEM_cert(der)
                or hashlib.sha256(der).hexdigest() != _POOLER_CA_SHA256
            ):
                raise ValueError
        except (OSError, ValueError):
            raise StorageError("Bundled Supabase CA missing or invalid") from None
        return _POOLER_CA

    def connect(self) -> psycopg.Connection:
        if not self.host or not self.user or not self.password:
            raise StorageError("Missing database configuration")
        return psycopg.connect(
            host=self.host,
            user=self.user,
            password=self.password,
            dbname="postgres",
            port=5432,
            sslmode="verify-full",
            sslrootcert=str(self._trusted_root()),
            gssencmode="disable",
            connect_timeout=5,
            prepare_threshold=None,
        )

    def mapped_tenant(self) -> UUID:
        """Fail startup on an unexpected login, bypass role, or missing RLS."""
        try:
            with self.connect() as db:
                db.execute("SET TRANSACTION READ ONLY")
                db.execute("SET LOCAL statement_timeout = '5s'")
                db.execute("SET LOCAL ROLE flowpilot_worker")
                rows = db.execute("""
                    SELECT login, tenant FROM flowpilot.tenant_logins
                    WHERE login=session_user AND current_user='flowpilot_worker'
                    AND NOT EXISTS (
                        SELECT 1 FROM pg_catalog.pg_roles
                        WHERE rolname IN (session_user,current_user)
                        AND (rolsuper OR rolbypassrls OR rolcreaterole)
                    )
                    AND pg_catalog.row_security_active('flowpilot.workflows')
                    AND pg_catalog.row_security_active('flowpilot.events')
                    AND NOT pg_catalog.has_table_privilege(current_user,'flowpilot.events','UPDATE,DELETE,TRUNCATE')
                    AND NOT pg_catalog.has_column_privilege(current_user,'flowpilot.workflows','payload','UPDATE')
                """).fetchall()
                if (
                    not db.pgconn.ssl_in_use
                    or len(rows) != 1
                    or rows[0][0] != self.user.split(".")[0]
                ):
                    raise StorageError("Unexpected ledger permissions")
                return UUID(rows[0][1])
        except (psycopg.Error, ValueError, OSError):
            raise StorageError("Ledger preflight failed") from None


_LOCAL = """
CREATE TABLE IF NOT EXISTS workflows(
 id TEXT PRIMARY KEY, tenant TEXT NOT NULL, actor TEXT NOT NULL,
 proposal TEXT UNIQUE NOT NULL, payload TEXT NOT NULL, created INTEGER NOT NULL,
 expires INTEGER NOT NULL, operation TEXT UNIQUE NOT NULL, digest TEXT NOT NULL,
 status TEXT NOT NULL, provider_id TEXT UNIQUE, provider_status TEXT
);
CREATE TABLE IF NOT EXISTS events(
 seq INTEGER PRIMARY KEY, workflow TEXT NOT NULL REFERENCES workflows(id),
 tenant TEXT NOT NULL, actor TEXT NOT NULL, event TEXT NOT NULL, digest TEXT NOT NULL, recorded INTEGER NOT NULL, http_status INTEGER,
 UNIQUE(workflow,event)
);
"""


class Store:
    def __init__(
        self,
        database: Path | Postgres,
        owner: Owner,
        target: str,
        clock: Callable[[], float] = time.time,
    ):
        self.database = database
        self.owner = owner
        self.target = target
        self.clock = clock
        if isinstance(database, Path):
            try:
                with closing(sqlite3.connect(database)) as db:
                    db.executescript(_LOCAL)
            except sqlite3.Error:
                raise StorageError("Cannot initialize ledger") from None

    @property
    def scope(self) -> tuple[str, str]:
        return str(self.owner.tenant), str(self.owner.actor)

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection | psycopg.Connection]:
        try:
            if isinstance(self.database, Postgres):
                with self.database.connect() as db:
                    db.execute("SET LOCAL ROLE flowpilot_worker")
                    db.execute("SET LOCAL search_path = pg_catalog, flowpilot, pg_temp")
                    db.execute("SET LOCAL statement_timeout = '5s'")
                    db.execute(
                        "SELECT set_config('flowpilot.tenant',%s,true), set_config('flowpilot.actor',%s,true)",
                        self.scope,
                    )
                    yield db
            else:
                with (
                    closing(sqlite3.connect(self.database, timeout=10)) as local,
                    local,
                ):
                    local.execute("PRAGMA foreign_keys=ON")
                    local.execute("BEGIN IMMEDIATE")
                    yield local
        except (sqlite3.Error, psycopg.Error, OSError):
            raise StorageError("Ledger transaction failed") from None

    @staticmethod
    def _query(db: sqlite3.Connection | psycopg.Connection, sql: str, args: tuple):
        # Only static SQL goes through here. Values stay bound in both drivers.
        if isinstance(db, psycopg.Connection):
            return db.execute(sql.replace("?", "%s"), args)
        return db.execute(sql, args)

    def _digest(self, key: str, p: Proposal, operation: str) -> str:
        binding = [*self.scope, key, p.digest, operation, self.target]
        return hashlib.sha256(json.dumps(binding).encode()).hexdigest()

    def _event(
        self,
        db: sqlite3.Connection | psycopg.Connection,
        key: str,
        status: str,
        digest: str,
        http_status: int | None = None,
    ) -> None:
        if http_status is not None and (
            type(http_status) is not int or not 100 <= http_status <= 599
        ):
            raise Refused("Invalid HTTP status")
        self._query(
            db,
            "INSERT INTO events(workflow,tenant,actor,event,digest,recorded,http_status) VALUES(?,?,?,?,?,?,?)",
            (key, *self.scope, status, digest, int(self.clock()), http_status),
        )

    def request_key(self, request_id: UUID) -> str:
        return hashlib.sha256(
            json.dumps([*self.scope, request_id.hex]).encode()
        ).hexdigest()[:32]

    def recorded(self, request_id: UUID) -> bool:
        with self.transaction() as db:
            return (
                self._query(
                    db,
                    "SELECT 1 FROM workflows WHERE id=? AND tenant=? AND actor=?",
                    (self.request_key(request_id), *self.scope),
                ).fetchone()
                is not None
            )

    def propose(
        self, invoice: Invoice, ttl: int, *, request_id: UUID | None = None
    ) -> Workflow:
        if type(ttl) is not int or not 1 <= ttl <= 86400:
            raise ValueError("Invalid lifetime")
        invoice = Invoice.model_validate(invoice.model_dump())
        if invoice.total <= 0:
            raise Refused("Zero net amount")
        now = int(self.clock())
        p = Proposal(uuid4().hex, invoice, now, now + ttl)
        key, operation = uuid4().hex, uuid4().hex
        if request_id is not None:
            key = self.request_key(request_id)
        digest = self._digest(key, p, operation)
        with self.transaction() as db:
            inserted = self._query(
                db,
                """INSERT INTO workflows
                (id,tenant,actor,proposal,payload,created,expires,operation,digest,status)
                VALUES(?,?,?,?,?,?,?,?,?,'PROPOSED') ON CONFLICT(id) DO NOTHING""",
                (
                    key,
                    *self.scope,
                    p.id,
                    p.payload,
                    p.created,
                    p.expires,
                    operation,
                    digest,
                ),
            )
            if not inserted.rowcount:
                raise Refused("Request already recorded")
            self._event(db, key, "PROPOSED", digest)
        return Workflow(key, p, operation, digest, "PROPOSED")

    def _load(self, db: sqlite3.Connection | psycopg.Connection, key: str) -> Workflow:
        if (
            type(key) is not str
            or len(key) != 32
            or not key.isascii()
            or not key.isalnum()
        ):
            raise Refused("Invalid workflow")
        sql = """SELECT proposal,payload,created,expires,operation,digest,status,provider_id,provider_status
            FROM workflows WHERE id=? AND tenant=? AND actor=?"""
        if isinstance(self.database, Postgres):
            sql += " FOR UPDATE"
        row = self._query(db, sql, (key, *self.scope)).fetchone()
        if not row:
            raise Refused("Workflow unavailable")
        w = self._decode(key, row)
        trail = self._query(
            db,
            """SELECT event,digest FROM events WHERE workflow=? AND tenant=? AND actor=?
               ORDER BY seq""",
            (key, *self.scope),
        ).fetchall()
        self._verify_history(w, trail)
        return w

    @staticmethod
    def _verify_history(w: Workflow, trail: list[tuple[str, str]]) -> None:
        allowed = {
            "": {"PROPOSED"},
            "PROPOSED": {"APPROVED", "REJECTED", "EXPIRED"},
            "APPROVED": {"EXECUTING", "EXPIRED"},
            "EXECUTING": {
                "FAILED",
                "UNKNOWN",
                "MOCK_DRAFT_CREATED",
                "PROVIDER_DRAFT_CREATED",
            },
            "UNKNOWN": {"PROVIDER_DRAFT_CREATED"},
        }
        previous = ""
        for status, digest in trail:
            if digest != w.digest or status not in allowed.get(previous, set()):
                raise Refused("Invalid workflow history")
            previous = status
        if not previous or previous != w.status:
            raise Refused("Workflow and audit record disagree")

    def _decode(self, key: str, row: tuple) -> Workflow:
        (
            pid,
            payload,
            created,
            expires,
            operation,
            digest,
            status,
            remote,
            provider_status,
        ) = row
        try:
            p = Proposal(pid, Invoice.model_validate_json(payload), created, expires)
            if p.payload != payload or digest != self._digest(key, p, operation):
                raise ValueError
        except (TypeError, ValueError):
            raise Refused("Invalid proposal or execution target") from None
        return Workflow(key, p, operation, digest, status, remote, provider_status)

    def recent(
        self, before: int = 2**63 - 1
    ) -> list[tuple[int, Workflow, list[tuple[str, int, int | None]]]]:
        """One snapshot per page, ordered by the initial audit sequence."""
        with self.transaction() as db:
            rows = self._query(
                db,
                """
              WITH page AS (
                SELECT workflow, seq FROM events WHERE tenant=? AND actor=?
                AND event='PROPOSED' AND seq<? ORDER BY seq DESC LIMIT 50
              )
              SELECT page.seq,w.id,w.proposal,w.payload,w.created,w.expires,w.operation,
                     w.digest,w.status,w.provider_id,w.provider_status,e.event,e.recorded,e.http_status,e.digest
              FROM page JOIN workflows w ON w.id=page.workflow
              JOIN events e ON e.workflow=w.id AND e.tenant=w.tenant AND e.actor=w.actor
              WHERE w.tenant=? AND w.actor=? ORDER BY page.seq DESC,e.seq
            """,
                (*self.scope, before, *self.scope),
            ).fetchall()
        result: list[tuple[int, Workflow, list[tuple[str, int, int | None]]]] = []
        for seq, key, *values in rows:
            if not result or result[-1][0] != seq:
                result.append((seq, self._decode(key, tuple(values[:-4])), []))
            _, w, events = result[-1]
            if values[-1] != w.digest:
                raise Refused("Audit digest mismatch")
            events.append((values[-4], values[-3], values[-2]))
        for _, w, events in result:
            self._verify_history(w, [(status, w.digest) for status, _, _ in events])
        return result

    def by_operation(self, operation: str) -> Workflow | None:
        with self.transaction() as db:
            row = self._query(
                db,
                "SELECT id FROM workflows WHERE tenant=? AND actor=? AND operation=?",
                (*self.scope, operation),
            ).fetchone()
            return self._load(db, row[0]) if row else None

    def _move(
        self,
        db: sqlite3.Connection | psycopg.Connection,
        w: Workflow,
        status: str,
        remote: str | None = None,
        http_status: int | None = None,
    ) -> Workflow:
        provider_status = "DRAFT" if status == "PROVIDER_DRAFT_CREATED" else None
        changed = self._query(
            db,
            """UPDATE workflows SET status=?,provider_id=?,provider_status=?
            WHERE id=? AND tenant=? AND actor=? AND status=? AND digest=?""",
            (status, remote, provider_status, w.id, *self.scope, w.status, w.digest),
        )
        if changed.rowcount != 1:
            raise Refused("Conflicting transition")
        self._event(db, w.id, status, w.digest, http_status)
        return self._load(db, w.id)

    def read(self, key: str) -> Workflow:
        with self.transaction() as db:
            w = self._load(db, key)
            if (
                w.status in {"PROPOSED", "APPROVED"}
                and self.clock() >= w.proposal.expires
            ):
                return self._move(db, w, "EXPIRED")
            return w

    def decide(self, key: str, digest: str, decision: Decision) -> Workflow:
        with self.transaction() as db:
            w = self._load(db, key)
            if (
                type(decision) is not Decision
                or type(digest) is not str
                or w.digest != digest
                or w.status != "PROPOSED"
            ):
                raise Refused("Invalid or stale decision")
            if self.clock() >= w.proposal.expires:
                return self._move(db, w, "EXPIRED")
            return self._move(
                db, w, "APPROVED" if decision is Decision.APPROVE else "REJECTED"
            )

    def claim(self, key: str, digest: str) -> Workflow:
        with self.transaction() as db:
            w = self._load(db, key)
            approved = self._query(
                db,
                "SELECT 1 FROM events WHERE workflow=? AND tenant=? AND actor=? AND event='APPROVED' AND digest=?",
                (key, *self.scope, digest),
            ).fetchone()
            if w.status != "APPROVED" or not approved or w.digest != digest:
                raise Refused("No pending approval")
            if self.clock() >= w.proposal.expires:
                return self._move(db, w, "EXPIRED")
            return self._move(db, w, "EXECUTING")

    def finish(
        self,
        w: Workflow,
        status: str,
        remote: str | None = None,
        http_status: int | None = None,
    ) -> Workflow:
        with self.transaction() as db:
            current = self._load(db, w.id)
            if current != w or w.status not in {"EXECUTING", "UNKNOWN"}:
                raise Refused("Stale operation")
            if status not in {
                "UNKNOWN",
                "FAILED",
                "MOCK_DRAFT_CREATED",
                "PROVIDER_DRAFT_CREATED",
            }:
                raise Refused("Invalid outcome")
            return self._move(db, w, status, remote, http_status)

    def history(self, key: str) -> list[str]:
        # Keep scoped evidence available even when a workflow row is corrupt.
        with self.transaction() as db:
            events = [
                row[0]
                for row in self._query(
                    db,
                    "SELECT event FROM events WHERE workflow=? AND tenant=? AND actor=? ORDER BY seq",
                    (key, *self.scope),
                )
            ]
            if not events:
                raise Refused("Workflow unavailable")
            return events
