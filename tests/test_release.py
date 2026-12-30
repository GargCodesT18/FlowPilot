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
from flowpilot.ledger import Decision
from flowpilot.planner import EXAMPLE
from flowpilot.store import Postgres, StorageError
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
    for name in ("app.js", "money.js", "chart.js", "three.module.js", "three.core.js"):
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
    assert env["FLOWPILOT_DB_PASSWORD"]["sync"] is False
    assert not any(k.startswith(("PAYPAL", "FLOWPILOT_TEST")) for k in env)
