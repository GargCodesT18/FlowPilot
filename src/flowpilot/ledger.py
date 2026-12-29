"""One local operator. Only the SQLite mock participates in the transaction."""

import hashlib
import json
import sqlite3
import time
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from uuid import uuid4

from .invoice import Invoice


class Decision(Enum):
    APPROVE = "approve"
    REJECT = "reject"


class Refused(ValueError):
    """No valid approval for this exact proposal."""


@dataclass(frozen=True)
class Proposal:
    id: str
    invoice: Invoice
    created: int
    expires: int

    @property
    def payload(self) -> str:
        return json.dumps(
            self.invoice.model_dump(), sort_keys=True, separators=(",", ":")
        )

    @property
    def digest(self) -> str:
        revision = [
            "create_invoice_draft",
            self.id,
            self.payload,
            str(self.invoice.total),
            self.created,
            self.expires,
        ]
        return hashlib.sha256(json.dumps(revision).encode()).hexdigest()


class Ledger:
    def __init__(self, path: Path, clock: Callable[[], float] = time.time):
        self.path = path
        self.clock = clock
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS proposals(
                    id TEXT PRIMARY KEY, payload TEXT NOT NULL, created INTEGER NOT NULL,
                    expires INTEGER NOT NULL, digest TEXT NOT NULL, state TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS drafts(
                    proposal_id TEXT PRIMARY KEY REFERENCES proposals(id),
                    draft_id TEXT UNIQUE NOT NULL
                );
                CREATE TABLE IF NOT EXISTS audit(
                    sequence INTEGER PRIMARY KEY, proposal_id TEXT REFERENCES proposals(id),
                    event TEXT NOT NULL, recorded INTEGER NOT NULL
                );
            """)

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE")
            yield db

    def _record(self, db: sqlite3.Connection, key: str, event: str) -> None:
        db.execute("UPDATE proposals SET state=? WHERE id=?", (event, key))
        db.execute(
            "INSERT INTO audit(proposal_id,event,recorded) VALUES(?,?,?)",
            (key, event, int(self.clock())),
        )

    def propose(self, invoice: Invoice, ttl: int = 900) -> Proposal:
        if type(ttl) is not int or not 1 <= ttl <= 86400:
            raise ValueError("Invalid lifetime")
        now = int(self.clock())
        proposal = Proposal(
            uuid4().hex, Invoice.model_validate(invoice.model_dump()), now, now + ttl
        )
        with self._transaction() as db:
            db.execute(
                "INSERT INTO proposals VALUES(?,?,?,?,?,'PROPOSED')",
                (proposal.id, proposal.payload, now, proposal.expires, proposal.digest),
            )
            self._record(db, proposal.id, "PROPOSED")
        return proposal

    def decide(self, key: str, digest: str, decision: Decision) -> str | None:
        """Commit approval, unique mock draft and audit together, or roll back all."""
        if type(decision) is not Decision:
            raise Refused("Explicit operator decision required")
        with self._transaction() as db:
            row = db.execute(
                "SELECT payload,created,expires,digest,state FROM proposals WHERE id=?",
                (key,),
            ).fetchone()
            if not row:
                raise Refused("Unknown proposal")
            payload, created, expires, stored, state = row
            try:
                proposal = Proposal(
                    key, Invoice.model_validate_json(payload), created, expires
                )
            except ValueError:
                raise Refused("Corrupt proposal") from None
            if (
                payload != proposal.payload
                or stored != proposal.digest
                or stored != digest
            ):
                raise Refused("Revision mismatch")
            if state == "MOCK_DRAFT_CREATED" and decision is Decision.APPROVE:
                draft = db.execute(
                    "SELECT draft_id FROM drafts WHERE proposal_id=?", (key,)
                ).fetchone()
                if not draft:
                    raise Refused("Missing draft")
                return draft[0]
            if state != "PROPOSED":
                raise Refused("Proposal closed")
            if int(self.clock()) >= expires:
                self._record(db, key, "EXPIRED")
            elif decision is Decision.REJECT:
                self._record(db, key, "REJECTED")
                return None
            else:
                self._record(db, key, "APPROVED")
                self._record(db, key, "EXECUTING")
                draft_id = "mock-" + uuid4().hex
                db.execute("INSERT INTO drafts VALUES(?,?)", (key, draft_id))
                self._record(db, key, "MOCK_DRAFT_CREATED")
                return draft_id
        # Expiry must commit before reporting refusal.
        raise Refused("Proposal expired")

    def history(self, key: str) -> list[str]:
        with closing(sqlite3.connect(self.path)) as db:
            return [
                row[0]
                for row in db.execute(
                    "SELECT event FROM audit WHERE proposal_id=? ORDER BY sequence",
                    (key,),
                )
            ]
