"""Release drills run offline, without importing .env or reusing local state."""

import sqlite3
from contextlib import closing
from pathlib import Path
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from flowpilot import api
from flowpilot.api import DEMO, LOCAL, build
from flowpilot.ledger import Decision, Refused
from flowpilot.planner import EXAMPLE
from flowpilot.store import Owner, Postgres, StorageError, Store
from flowpilot.workflow import Runner


def test_postgres_permissions(monkeypatch):
    db = Postgres("pooler", "login.project", "fixture")
    connection = MagicMock()
    connection.__enter__.return_value = connection
    monkeypatch.setattr(Postgres, "connect", lambda self: connection)
    connection.pgconn.ssl_in_use = True
    result = connection.execute.return_value.fetchall
    result.return_value = [("login", str(DEMO.tenant))]
    assert db.mapped_tenant() == DEMO.tenant
    for rows in ([], [("other", str(DEMO.tenant))], [("login", "invalid")]):
        result.return_value = rows
        with pytest.raises(StorageError):
            db.mapped_tenant()
    connection.pgconn.ssl_in_use = False
    result.return_value = [("login", str(DEMO.tenant))]
    with pytest.raises(StorageError):
        db.mapped_tenant()


def test_hosted_preflight(tmp_path, monkeypatch):
    for key, value in {
        "PAYPAL_MODE": "sandbox",
        "FLOWPILOT_PROVIDER": "mock",
        "FLOWPILOT_DATA": str(tmp_path),
        "FLOWPILOT_TENANT": str(DEMO.tenant),
        "FLOWPILOT_MEMBERS": str(DEMO.actor),
        "FLOWPILOT_PROJECT": "a" * 20,
        "FLOWPILOT_PUBLISHABLE": "sb_publishable_fixture",
        "FLOWPILOT_ORIGIN": "https://app.example.test",
        "FLOWPILOT_DB_HOST": "example.pooler.supabase.com",
        "FLOWPILOT_DB_USER": "worker",
        "FLOWPILOT_DB_PASSWORD": "fixture",
        "FLOWPILOT_DB_CA": "",
    }.items():
        monkeypatch.setenv(key, value)
    assets = tmp_path / "frontend" / "dist"
    assets.mkdir(parents=True)
    monkeypatch.setattr(api, "ROOT", tmp_path)
    monkeypatch.setattr(Postgres, "mapped_tenant", lambda self: DEMO.tenant)
    with pytest.raises(ValueError, match="frontend"):
        api.hosted()
    for name in (
        "app.js",
        "money.js",
        "chart.js",
        "timeline.js",
        "three.module.js",
        "three.core.js",
    ):
        (assets / name).write_text("// synthetic build")
    with TestClient(api.hosted(), base_url="https://app.example.test") as client:
        assert client.get("/api/v1/health").status_code == 200
        assert client.get("/api/v1/workflows").status_code == 401
        assert (
            client.get("/api/v1/health", headers={"host": "other.test"}).status_code
            == 403
        )
    monkeypatch.setenv("FLOWPILOT_TENANT", str(uuid4()))
    with pytest.raises(ValueError, match="mapping"):
        api.hosted()
    monkeypatch.setenv("PAYPAL_MODE", "live")
    with pytest.raises(ValueError, match="Sandbox"):
        api.hosted()


def backup(source: Path, destination: Path):
    with (
        closing(sqlite3.connect(source)) as db,
        closing(sqlite3.connect(destination)) as restored,
    ):
        db.backup(restored)
        assert restored.execute("PRAGMA integrity_check").fetchone() == ("ok",)


def test_restore_stopped_worker(tmp_path):
    source = tmp_path / "before"
    restored = tmp_path / "after"
    source.mkdir()
    restored.mkdir()
    runner = Runner(source / "ledger.sqlite", source / "graph.sqlite", DEMO)
    first = runner.start(EXAMPLE)
    completed = runner.decide(first.id, first.digest, Decision.APPROVE)
    pending = runner.start(EXAMPLE)
    for name in ("ledger.sqlite", "graph.sqlite"):
        backup(source / name, restored / name)
    app = build(restored, restored / "ledger.sqlite", {DEMO.actor: DEMO}, LOCAL)
    with TestClient(
        app,
        base_url=LOCAL,
        client=("127.0.0.1", 10),
        headers={"origin": LOCAL, "x-flowpilot": "1"},
    ) as c:
        assert c.post("/api/v1/session", json={}).status_code == 200
        path = "/api/v1/workflows/"
        assert c.get(path + first.id).json()["provider_id"] == completed.provider_id
        assert (
            c.post(
                path + first.id + "/decision",
                json={"decision": "approve", "digest": first.digest},
            ).status_code
            == 409
        )
        assert (
            c.post(
                path + pending.id + "/decision",
                json={"decision": "reject", "digest": pending.digest},
            ).json()["status"]
            == "REJECTED"
        )
        assert c.get(path + first.id).json()["history"].count("EXECUTING") == 1
    assert runner.read(pending.id).status == "PROPOSED"


def test_restore_interrupted_claim_across_tenants(tmp_path):
    """A restored claim is uncertain even with a pending graph checkpoint."""
    live = tmp_path / "ledger.sqlite"
    graph = tmp_path / "graph.sqlite"
    other = Owner(uuid4(), DEMO.actor)
    original = Runner(live, graph, DEMO)
    pending = Runner(live, graph, other).start(EXAMPLE)
    proposal = original.start(EXAMPLE)
    store = Store(live, DEMO, "mock")
    store.decide(proposal.id, proposal.digest, Decision.APPROVE)
    claim = store.claim(proposal.id, proposal.digest)

    restored = tmp_path / "restore.sqlite"
    checkpoints = tmp_path / "restore-graph.sqlite"
    backup(live, restored)
    backup(graph, checkpoints)
    first = Runner(restored, checkpoints, DEMO)
    second = Runner(restored, checkpoints, other)
    assert first.read(proposal.id) == claim
    assert second.read(pending.id) == pending
    with pytest.raises(Refused):
        second.recover(proposal.id)
    with pytest.raises(Refused):
        first.history(pending.id)
    for _ in range(2):
        result = first.recover(proposal.id)
        assert result.status == "UNKNOWN" and result.provider_id is None
        assert result.operation == claim.operation
    assert first.history(proposal.id) == [
        "PROPOSED",
        "APPROVED",
        "EXECUTING",
        "UNKNOWN",
    ]
    with pytest.raises(Refused):
        first.decide(proposal.id, proposal.digest, Decision.APPROVE)
    assert (
        second.decide(pending.id, pending.digest, Decision.REJECT).status == "REJECTED"
    )
    assert original.read(proposal.id) == claim
    assert Runner(live, graph, other).read(pending.id) == pending


def test_runtime_dependency_isolation():
    import tomllib
    from importlib.metadata import requires, version

    from packaging.requirements import Requirement

    project = tomllib.loads((api.ROOT / "pyproject.toml").read_text())["project"]
    pending = list(map(Requirement, project["dependencies"]))
    seen = set()
    while pending:
        dep = pending.pop()
        assert version(dep.name) in dep.specifier
        key = (dep.name.lower(), frozenset(dep.extras))
        if key in seen:
            continue
        seen.add(key)
        for child in map(Requirement, requires(dep.name) or []):
            if not child.marker or any(
                child.marker.evaluate({"extra": extra}) for extra in ["", *dep.extras]
            ):
                pending.append(child)
    assert not {name for name, _ in seen} & {
        "bleach",
        "nbconvert",
        "jupyterlab",
        "pytest",
        "pip-audit",
        "playwright",
    }


def test_blueprint():
    import yaml

    (service,) = yaml.safe_load((api.ROOT / "render.yaml").read_text())["services"]
    assert service["numInstances"] == 1
    assert service["autoDeployTrigger"] == "off"
    assert (
        "--workers 1" in service["startCommand"]
        and "api:hosted" in service["startCommand"]
    )
    assert "--no-access-log" in service["startCommand"]
    assert "npm ci --ignore-scripts" in service["buildCommand"]
    env = {entry["key"]: entry for entry in service["envVars"]}
    assert env["FLOWPILOT_DATA"]["value"] == service["disk"]["mountPath"]
    assert env["FLOWPILOT_PROVIDER"]["value"] == "mock"
    assert service["healthCheckPath"] == "/api/v1/health"
    assert env["FLOWPILOT_PLANNER"]["value"] == "mock"
    assert service["disk"]["sizeGB"] >= 1
    required = {
        "FLOWPILOT_" + name
        for name in (
            "PROJECT",
            "PUBLISHABLE",
            "ORIGIN",
            "TENANT",
            "MEMBERS",
            "DB_HOST",
            "DB_USER",
            "DB_PASSWORD",
        )
    }
    assert {k for k, v in env.items() if v.get("sync") is False} == required
    assert not any(k.startswith(("PAYPAL", "FLOWPILOT_TEST")) for k in env)


def test_receipt_sweep_scope_and_replay(tmp_path, monkeypatch):
    """Exercise the worker SQL without RLS. PostgreSQL row locks are not simulated."""
    from flowpilot.webhooks import process_pending

    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
            ATTACH DATABASE ':memory:' AS flowpilot_hooks;
            CREATE TABLE flowpilot_hooks.receipts (
                tenant,actor,event_id,operation,invoice_id,
                received_at DEFAULT 1,processed_at,outcome,
                PRIMARY KEY(tenant,actor,event_id));
            CREATE TRIGGER flowpilot_hooks.finish AFTER UPDATE ON receipts
            BEGIN UPDATE receipts SET processed_at=1 WHERE rowid=NEW.rowid; END;
        """)
        scope = str(DEMO.tenant), str(DEMO.actor)
        db.executemany(
            """
            INSERT INTO flowpilot_hooks.receipts
            (tenant,actor,event_id,operation,invoice_id) VALUES (?,?,'same','op','draft')
            ON CONFLICT DO NOTHING""",
            [("other", scope[1]), (scope[0], "other"), scope, scope],
        )
        transaction = MagicMock()

        def execute(sql, params):
            return db.execute(
                sql.replace("%s", "?").replace("FOR UPDATE SKIP LOCKED", ""), params
            )

        transaction.return_value.__enter__.return_value.execute.side_effect = execute
        monkeypatch.setattr(Store, "transaction", transaction)
        lookup = MagicMock(
            return_value=MagicMock(status="PROVIDER_DRAFT_CREATED", provider_id="draft")
        )
        monkeypatch.setattr(Store, "by_operation", lookup)
        provider = MagicMock(target="sandbox")
        args = Postgres("pooler", "login.project", "fixture"), DEMO, provider, tmp_path
        assert process_pending(*args) == 1
        assert process_pending(*args) == 0
        lookup.assert_called_once_with("op")
        assert db.execute(
            "SELECT tenant,actor,outcome FROM flowpilot_hooks.receipts WHERE processed_at IS NOT NULL"
        ).fetchall() == [(*scope, "confirmed")]
        assert db.execute(
            "SELECT count(*) FROM flowpilot_hooks.receipts"
        ).fetchone() == (3,)
        provider.create_draft.assert_not_called()
        provider.reconcile.assert_not_called()
