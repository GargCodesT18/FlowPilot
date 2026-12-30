import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from uuid import uuid4

import pytest

from flowpilot.ledger import Decision, Refused
from flowpilot.planner import EXAMPLE
from flowpilot.store import Owner, StorageError
from flowpilot.workflow import MockExecutor, Runner


@pytest.fixture
def args(tmp_path):
    return (
        tmp_path / "ledger.sqlite",
        tmp_path / "graph.sqlite",
        Owner(uuid4(), uuid4()),
    )


@pytest.fixture
def w(args):
    return Runner(*args).start(EXAMPLE)


def approve(runner, w):
    return runner.decide(w.id, w.digest, Decision.APPROVE)


def test_restart(args, w):
    runner = Runner(*args)
    assert runner.read(w.id) == w
    assert runner.history(w.id) == ["PROPOSED"]
    result = approve(runner, w)
    assert result.provider_id == "mock-" + w.operation
    assert Runner(*args).recover(w.id) == result
    with pytest.raises(Refused):
        approve(runner, w)
    assert runner.history(w.id) == [
        "PROPOSED",
        "APPROVED",
        "EXECUTING",
        "MOCK_DRAFT_CREATED",
    ]


def test_concurrent(args, w):
    calls = []

    class Counter(MockExecutor):
        def create_draft(self, workflow):
            calls.append(workflow.id)
            return super().create_draft(workflow)

    def run(_):
        try:
            return approve(Runner(*args, provider=Counter()), w).status
        except Refused:
            return "refused"

    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(run, range(12)))
    assert results.count("MOCK_DRAFT_CREATED") == 1
    assert calls == [w.id]


def test_reject(args, w):
    runner = Runner(*args)
    assert runner.decide(w.id, w.digest, Decision.REJECT).status == "REJECTED"
    with pytest.raises(Refused):
        approve(runner, w)


def test_expiry(args, w):
    runner = Runner(*args, clock=lambda: w.proposal.expires)
    with pytest.raises(Refused):
        approve(runner, w)
    assert runner.history(w.id) == ["PROPOSED", "EXPIRED"]


def test_isolation(args, w):
    db, path, owner = args
    for wrong in (Owner(uuid4(), owner.actor), Owner(owner.tenant, uuid4())):
        runner = Runner(db, path, wrong)
        for action in [
            runner.read,
            runner.history,
            runner.recover,
            lambda key, runner=runner: runner.decide(key, w.digest, Decision.APPROVE),
        ]:
            with pytest.raises(Refused):
                action(w.id)


def test_review_required(args, w, tmp_path):
    db, _, owner = args
    runner = Runner(db, tmp_path / "empty.sqlite", owner)
    with pytest.raises(Refused):
        approve(runner, w)
    assert runner.recover(w.id) == w
    assert approve(runner, w).status == "MOCK_DRAFT_CREATED"


def test_stale(args, w):
    runner = Runner(*args)
    other = runner.start(EXAMPLE)
    with pytest.raises(Refused):
        runner.decide(w.id, other.digest, Decision.APPROVE)
    with pytest.raises(Refused):
        runner.decide(w.id, w.digest, True)
    assert runner.read(w.id) == w


@pytest.mark.parametrize(
    "change",
    [
        "payload=replace(payload,'200','100')",
        "expires=expires+1",
        "operation='other'",
        "digest='wrong'",
    ],
)
def test_tamper(args, w, change):
    with closing(sqlite3.connect(args[0])) as db, db:
        db.execute("UPDATE workflows SET " + change)
    with pytest.raises(Refused):
        approve(Runner(*args), w)


def test_rollback(args, w):
    with closing(sqlite3.connect(args[0])) as db, db:
        db.execute(
            "CREATE TRIGGER stop BEFORE INSERT ON events BEGIN SELECT RAISE(ABORT,'private'); END"
        )
    runner = Runner(*args)
    with pytest.raises(StorageError) as error:
        approve(runner, w)
    assert "private" not in str(error.value)
    assert runner.read(w.id) == w


def test_crash(args, w):
    class Crash(MockExecutor):
        def create_draft(self, workflow):
            raise SystemExit

    with pytest.raises(SystemExit):
        approve(Runner(*args, provider=Crash()), w)
    assert Runner(*args).recover(w.id).status == "UNKNOWN"
    with pytest.raises(Refused):
        approve(Runner(*args), w)


def test_approved_before_restart(args, w):
    # Simulate a stopped worker between committing approval and waking the graph.
    Runner(*args)._store.decide(w.id, w.digest, Decision.APPROVE)
    assert Runner(*args).recover(w.id).status == "MOCK_DRAFT_CREATED"
    assert Runner(*args).history(w.id).count("EXECUTING") == 1


def test_expired_after_approval(args, w):
    Runner(*args)._store.decide(w.id, w.digest, Decision.APPROVE)
    runner = Runner(*args, clock=lambda: w.proposal.expires)
    assert runner.recover(w.id).status == "EXPIRED"
    assert runner.history(w.id) == ["PROPOSED", "APPROVED", "EXPIRED"]


def test_forged_resume_is_not_a_decision(args, w):
    from langgraph.types import Command

    runner = Runner(*args)
    with runner._graph(w) as (graph, config):
        graph.invoke(Command(resume={"approved": True}), config)
    assert runner.history(w.id) == ["PROPOSED"]
    assert runner.recover(w.id) == w
    assert approve(runner, w).status == "MOCK_DRAFT_CREATED"


def test_false_terminal_state(args, w):
    with closing(sqlite3.connect(args[0])) as db, db:
        db.execute(
            "UPDATE workflows SET status='PROVIDER_DRAFT_CREATED', provider_status='DRAFT'"
        )
    with pytest.raises(Refused):
        Runner(*args).read(w.id)


def test_concurrent_approve_reject(args, w):
    def decide(decision):
        try:
            return Runner(*args).decide(w.id, w.digest, decision).status
        except Refused:
            return "refused"

    with ThreadPoolExecutor(2) as pool:
        outcomes = list(pool.map(decide, [Decision.APPROVE, Decision.REJECT]))
    assert outcomes.count("refused") == 1
    history = Runner(*args).history(w.id)
    assert history in [
        ["PROPOSED", "REJECTED"],
        ["PROPOSED", "APPROVED", "EXECUTING", "MOCK_DRAFT_CREATED"],
    ]


def test_approval_record_required(args, w):
    with closing(sqlite3.connect(args[0])) as db, db:
        db.execute("UPDATE workflows SET status='APPROVED'")
    with pytest.raises(Refused):
        Runner(*args).recover(w.id)
    assert Runner(*args).history(w.id) == ["PROPOSED"]


def test_crash_after_dispatch(args, w):
    with closing(sqlite3.connect(args[0])) as db, db:
        db.execute("""CREATE TRIGGER stop BEFORE INSERT ON events
            WHEN NEW.event='MOCK_DRAFT_CREATED' BEGIN SELECT RAISE(ABORT,'private'); END""")
    with pytest.raises(StorageError):
        approve(Runner(*args), w)
    assert Runner(*args).read(w.id).status == "EXECUTING"
    assert Runner(*args).recover(w.id).status == "UNKNOWN"


def test_checkpoint_failure(args, tmp_path):
    db, checkpoints, owner = args
    with pytest.raises(StorageError) as error:
        Runner(db, tmp_path, owner).start(EXAMPLE)
    key = str(error.value).split()[-1]
    assert Runner(*args).recover(key).status == "PROPOSED"


def test_checkpoint_minimization(args, w):
    approve(Runner(*args), w)
    assert b"Demo Studio" not in args[1].read_bytes()
    with closing(sqlite3.connect(args[0])) as db:
        assert "Demo Studio" not in str(db.execute("SELECT * FROM events").fetchall())


def test_process_restart(args, w):
    import os
    import subprocess
    import sys
    from pathlib import Path

    db, graph, owner = args
    script = """
from pathlib import Path
from sys import argv
from uuid import UUID
from flowpilot.ledger import Decision
from flowpilot.store import Owner
from flowpilot.workflow import Runner

runner=Runner(Path(argv[1]),Path(argv[2]),Owner(UUID(argv[3]),UUID(argv[4])))
result=runner.decide(argv[5],argv[6],Decision.APPROVE)
assert result.status=="MOCK_DRAFT_CREATED"
"""
    subprocess.run(
        [
            sys.executable,
            "-c",
            script,
            str(db),
            str(graph),
            str(owner.tenant),
            str(owner.actor),
            w.id,
            w.digest,
        ],
        env={
            **os.environ,
            "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src"),
            "LANGSMITH_TRACING": "false",
            "LANGCHAIN_TRACING_V2": "false",
        },
        check=True,
        timeout=60,
    )
    assert Runner(*args).read(w.id).provider_id == "mock-" + w.operation


def test_incomplete_audit_chain(args, w):
    runner = Runner(*args)
    approve(runner, w)
    with closing(sqlite3.connect(args[0])) as db, db:
        db.execute("DELETE FROM events WHERE event='APPROVED'")
    with pytest.raises(Refused):
        runner.read(w.id)
