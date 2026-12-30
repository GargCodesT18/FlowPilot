"""Single-host workflow runner. Only identifiers and lifecycle state enter LangGraph."""

import sqlite3
import time
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol, TypedDict
from uuid import UUID

from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from langsmith import tracing_context

from .invoice import Invoice
from .ledger import Decision, Refused
from .planner import plan_invoice
from .store import Owner, Postgres, StorageError, Store, Workflow


@dataclass(frozen=True)
class Outcome:
    status: Literal["MOCK_DRAFT_CREATED", "PROVIDER_DRAFT_CREATED", "FAILED", "UNKNOWN"]
    provider_id: str | None = None
    http_status: int | None = None


class DraftProvider(Protocol):
    @property
    def target(self) -> str: ...
    def create_draft(self, workflow: Workflow) -> Outcome: ...
    def reconcile(self, workflow: Workflow, invoice_id: str) -> Outcome: ...


class MockExecutor:
    target = "mock"

    def create_draft(self, workflow: Workflow) -> Outcome:
        return Outcome("MOCK_DRAFT_CREATED", "mock-" + workflow.operation)

    def reconcile(self, workflow: Workflow, invoice_id: str) -> Outcome:
        return Outcome("UNKNOWN")


class State(TypedDict):
    workflow_id: str
    digest: str
    status: str


def _review(state: State) -> dict[str, str]:
    interrupt({"workflow_id": state["workflow_id"], "digest": state["digest"]})
    return {}


def _route(state: State) -> str:
    if state["status"] == "PROPOSED":
        return "review"
    return "execute" if state["status"] == "APPROVED" else END


class Runner:
    def __init__(
        self,
        database: Path | Postgres,
        checkpoints: Path,
        owner: Owner,
        provider: DraftProvider | None = None,
        clock: Callable[[], float] = time.time,
    ):
        self._provider = provider if provider is not None else MockExecutor()
        self._store = Store(database, owner, self._provider.target, clock)
        self._path = checkpoints

    def _authorize(self, state: State) -> dict[str, str]:
        w = self.read(state["workflow_id"])
        if w.digest != state["digest"]:
            raise Refused("Invalid checkpoint")
        return {"status": w.status}

    def _execute(self, state: State) -> dict[str, str]:
        # The grant exists only in this call frame. Replaying this node must claim again.
        w = self._store.claim(state["workflow_id"], state["digest"])
        if w.status == "EXPIRED":
            return {"status": w.status}
        try:
            result = self._provider.create_draft(w)
        except Exception:
            # The provider might have accepted the request. Never retry create here.
            result = Outcome("UNKNOWN")
        saved = self._store.finish(
            w, result.status, result.provider_id, result.http_status
        )
        return {"status": saved.status}

    @contextmanager
    def _graph(self, w: Workflow) -> Iterator:
        builder = StateGraph(State)
        builder.add_node("review", _review)
        builder.add_node("authorize", self._authorize)
        builder.add_node("execute", self._execute)
        builder.add_edge(START, "review")
        builder.add_edge("review", "authorize")
        builder.add_conditional_edges("authorize", _route)
        builder.add_edge("execute", END)
        try:
            with (
                tracing_context(enabled=False),
                closing(
                    sqlite3.connect(self._path, check_same_thread=False, timeout=10)
                ) as db,
            ):
                graph = builder.compile(
                    checkpointer=SqliteSaver(
                        db, serde=JsonPlusSerializer(allowed_msgpack_modules=[])
                    )
                )
                yield graph, {"configurable": {"thread_id": w.id}}
        except sqlite3.Error:
            raise StorageError("Checkpoint unavailable") from None

    def start(self, text: str, ttl: int = 900) -> Workflow:
        return self.prepare(plan_invoice(text), ttl)

    def prepare(
        self, invoice: Invoice, ttl: int = 900, *, request_id: UUID | None = None
    ) -> Workflow:
        w = self._store.propose(invoice, ttl, request_id=request_id)
        try:
            with self._graph(w) as (graph, config):
                graph.invoke(
                    State(workflow_id=w.id, digest=w.digest, status=w.status),
                    config,
                    durability="sync",
                )
        except StorageError:
            raise StorageError(f"Recover pending workflow {w.id}") from None
        return w

    def read(self, key: str) -> Workflow:
        if self._provider.target != self._store.target:
            raise Refused("Execution target changed")
        return self._store.read(key)

    def history(self, key: str) -> list[str]:
        return self._store.history(key)

    def decide(self, key: str, digest: str, decision: Decision) -> Workflow:
        w = self.read(key)
        if w.status != "PROPOSED":
            raise Refused("Workflow closed")
        with self._graph(w) as (graph, config):
            snapshot = graph.get_state(config)
            if (
                not snapshot.interrupts
                or snapshot.next != ("review",)
                or snapshot.values.get("workflow_id") != key
                or snapshot.values.get("digest") != w.digest
            ):
                raise Refused("Missing matching review")
            self._store.decide(key, digest, decision)
            graph.invoke(Command(resume="reload"), config, durability="sync")
        return self.read(key)

    def recover(self, key: str) -> Workflow:
        """Operator recovery after the previous worker has stopped."""
        w = self.read(key)
        if w.status == "EXECUTING":
            return self._store.finish(w, "UNKNOWN")
        if w.status not in {"APPROVED", "PROPOSED"}:
            return w
        with self._graph(w) as (graph, config):
            snapshot = graph.get_state(config)
            if not snapshot.values or not snapshot.next:
                graph.invoke(
                    State(workflow_id=w.id, digest=w.digest, status=w.status),
                    config,
                    durability="sync",
                )
                snapshot = graph.get_state(config)
            if (
                snapshot.values.get("workflow_id") != key
                or snapshot.values.get("digest") != w.digest
            ):
                raise Refused("Invalid checkpoint")
            if w.status == "APPROVED":
                graph.invoke(
                    Command(resume="reload") if snapshot.interrupts else None,
                    config,
                    durability="sync",
                )
            elif not snapshot.interrupts:
                graph.invoke(None, config, durability="sync")
        return self.read(key)

    def reconcile(self, key: str, invoice_id: str) -> Workflow:
        w = self.read(key)
        if w.status != "UNKNOWN" or (w.provider_id and w.provider_id != invoice_id):
            raise Refused("Reconciliation unavailable")
        result = self._provider.reconcile(w, invoice_id)
        if (
            result.status == "PROVIDER_DRAFT_CREATED"
            and result.provider_id == invoice_id
        ):
            return self._store.finish(w, result.status, invoice_id, result.http_status)
        return w
