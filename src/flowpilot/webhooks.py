"""A verified notification can trigger a GET, never a create or a paid state."""

import json
import re
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import httpx
from fastapi import HTTPException

from .ledger import Refused
from .paypal import _ID, PayPalSandbox, _body, _client
from .planner import _unique
from .store import Owner, Postgres, Store
from .workflow import Runner


@dataclass(frozen=True, repr=False)
class Inbox:
    provider: PayPalSandbox
    webhook_id: str
    owner: Owner
    database: Postgres | Path
    directory: Path

    def verify(self, headers: dict[str, str], raw: bytes) -> dict:
        fields = (
            "auth_algo",
            "cert_url",
            "transmission_id",
            "transmission_sig",
            "transmission_time",
        )
        proof = {k: headers.get("paypal-" + k.replace("_", "-"), "") for k in fields}
        try:
            stamp = datetime.fromisoformat(proof["transmission_time"])
            if (
                not stamp.tzinfo
                or abs(time.time() - stamp.timestamp()) > 300
                or not all(
                    0 < len(v) <= 2048 and v.isascii() and v.isprintable()
                    for v in proof.values()
                )
                or proof["auth_algo"] != "SHA256withRSA"
                or not re.fullmatch(
                    r"https://api(?:-m)?\.sandbox\.paypal\.com/v1/notifications/certs/[A-Za-z0-9-]+",
                    proof["cert_url"],
                )
            ):
                raise HTTPException(400)
            event = json.loads(raw.decode(), object_pairs_hook=_unique)
            if (
                not isinstance(event, dict)
                or not re.fullmatch("[A-Za-z0-9-]{1,100}", event["id"])
                or not isinstance(event["event_type"], str)
            ):
                raise HTTPException(400)
        except (ValueError, KeyError, TypeError, OverflowError, RecursionError):
            raise HTTPException(400) from None
        # Keep original event bytes intact. Never follow a certificate URL.
        prefix = json.dumps({**proof, "webhook_id": self.webhook_id})[:-1].encode()
        payload = prefix + b',"webhook_event":' + raw + b"}"
        try:
            with _client(self.provider.transport) as client:
                oauth = client.post(
                    "/v1/oauth2/token",
                    auth=(self.provider.client_id, self.provider.secret),
                    data={"grant_type": "client_credentials"},
                )
                token = _body(oauth.raise_for_status())["access_token"]
                if not re.fullmatch(r"[A-Za-z0-9._~+/=-]{1,4096}", token):
                    raise ValueError
                result = client.post(
                    "/v1/notifications/verify-webhook-signature",
                    content=payload,
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": "Bearer " + token,
                    },
                )
                if (
                    _body(result.raise_for_status()).get("verification_status")
                    != "SUCCESS"
                ):
                    raise HTTPException(403)
        except (httpx.HTTPError, ValueError, KeyError, TypeError, RecursionError):
            raise HTTPException(503) from None
        return event

    def receive(self, headers: dict[str, str], raw: bytes) -> None:
        event = self.verify(headers, raw)
        if event["event_type"] not in {
            "INVOICING.INVOICE.CREATED",
            "INVOICING.INVOICE.UPDATED",
        }:
            return
        try:
            resource = event["resource"]
            invoice = (
                resource.get("invoice", resource)
                if isinstance(resource, dict)
                else None
            )
            if not isinstance(invoice, dict):
                raise HTTPException(400)
            reference = invoice["detail"]["reference"]
            remote = invoice["id"]
            if not re.fullmatch("[0-9a-f]{32}", reference) or not _ID.fullmatch(remote):
                raise HTTPException(400)
        except (KeyError, TypeError):
            raise HTTPException(400) from None
        # Commit only after processing. A crash can repeat a GET, never a POST draft.
        with closing(sqlite3.connect(self.directory / "inbox.sqlite")) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS receipts(id TEXT PRIMARY KEY,received INTEGER)"
            )
            db.execute("BEGIN IMMEDIATE")
            if not db.execute(
                "INSERT OR IGNORE INTO receipts VALUES(?,?)",
                (event["id"], int(time.time())),
            ).rowcount:
                return
            w = Store(self.database, self.owner, self.provider.target).by_operation(
                reference
            )
            if not w:
                return
            if w.status == "EXECUTING":
                raise HTTPException(503)
            if w.status == "UNKNOWN":
                runner = Runner(
                    self.database,
                    self.directory / "graph.sqlite",
                    self.owner,
                    self.provider,
                )
                if runner.reconcile(w.id, remote).status != "PROVIDER_DRAFT_CREATED":
                    raise HTTPException(503)


def reconcile_receipt(
    store: Store, runner: Runner, operation: str, remote: str
) -> str | None:
    """Return a terminal inbox outcome, or leave a transient result pending."""
    workflow = store.by_operation(operation)
    if workflow is None:
        return "unmatched"
    if workflow.status in {"EXECUTING", "APPROVED"}:
        return None
    if workflow.provider_id and workflow.provider_id != remote:
        return "unmatched"
    if workflow.status == "UNKNOWN":
        workflow = runner.reconcile(workflow.id, remote)
        if workflow.status != "PROVIDER_DRAFT_CREATED":
            return None
    if workflow.status == "PROVIDER_DRAFT_CREATED":
        return "confirmed" if workflow.provider_id == remote else "unmatched"
    return "closed"


def process_pending(
    database: Postgres, owner: Owner, provider: PayPalSandbox, directory: Path
) -> int:
    """Single bounded sweep. Receipt locks never grant permission to create a draft."""
    store = Store(database, owner, provider.target)
    runner = Runner(database, directory / "graph.sqlite", owner, provider)
    count = 0
    with store.transaction() as db:
        candidates = db.execute(
            """SELECT event_id FROM flowpilot_hooks.receipts
            WHERE tenant=%s AND actor=%s AND processed_at IS NULL
            ORDER BY received_at,event_id LIMIT 25""",
            store.scope,
        ).fetchall()
    for (event_id,) in candidates:
        with store.transaction() as db:
            row = db.execute(
                """SELECT operation,invoice_id FROM flowpilot_hooks.receipts
                WHERE tenant=%s AND actor=%s AND event_id=%s AND processed_at IS NULL
                FOR UPDATE SKIP LOCKED""",
                (*store.scope, event_id),
            ).fetchone()
            if not row:
                continue
            try:
                outcome = reconcile_receipt(store, runner, *row)
            except Refused:
                # Changed target or a concurrent ledger transition. Leave for review.
                continue
            if outcome is not None:
                updated = db.execute(
                    """UPDATE flowpilot_hooks.receipts SET outcome=%s
                    WHERE tenant=%s AND actor=%s AND event_id=%s AND processed_at IS NULL""",
                    (outcome, *store.scope, event_id),
                )
                count += updated.rowcount
    return count
