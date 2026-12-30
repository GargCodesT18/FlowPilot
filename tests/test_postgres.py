"""Psycopg client contract only. These tests do not exercise server RLS."""

from unittest.mock import MagicMock
from uuid import uuid4

import psycopg
import pytest

from flowpilot.ledger import Refused
from flowpilot.store import Owner, Postgres, StorageError, Store


@pytest.fixture
def settings(tmp_path, monkeypatch):
    ca = tmp_path / "fixture.crt"
    ca.touch()
    for key, value in {
        "USER": "worker",
        "PASSWORD": "private-fixture",
        "CA": str(ca),
        "HOST": "db.example.test",
    }.items():
        monkeypatch.setenv("FLOWPILOT_DB_" + key, value)
    return Postgres.from_environment()


def test_scoped_transaction(settings, monkeypatch):
    owner = Owner(uuid4(), uuid4())
    connection = MagicMock(spec=psycopg.Connection)
    connection.__enter__.return_value = connection
    connection.execute.return_value.fetchone.return_value = None
    connect = MagicMock(return_value=connection)
    monkeypatch.setattr(psycopg, "connect", connect)
    key = uuid4().hex
    with pytest.raises(Refused):
        Store(settings, owner, "mock").read(key)
    assert connect.call_args.kwargs["sslmode"] == "verify-full"
    assert connect.call_args.kwargs["connect_timeout"] == 5
    role, path, timeout, scope, query = connection.execute.call_args_list
    assert role.args == ("SET LOCAL ROLE flowpilot_worker",)
    assert "pg_catalog, flowpilot, pg_temp" in path.args[0]
    assert "statement_timeout" in timeout.args[0]
    assert scope.args[1] == (str(owner.tenant), str(owner.actor))
    assert query.args[1] == (key, *scope.args[1])
    assert "id=%s AND tenant=%s AND actor=%s FOR UPDATE" in query.args[0]
    assert connection.__exit__.call_args.args[0] is Refused


def test_database_offline(settings, monkeypatch):
    monkeypatch.setattr(
        psycopg,
        "connect",
        MagicMock(side_effect=psycopg.OperationalError("private-fixture")),
    )
    with pytest.raises(StorageError) as error:
        Store(settings, Owner(uuid4(), uuid4()), "mock").read(uuid4().hex)
    assert "private-fixture" not in str(error.value) + repr(settings)


@pytest.mark.parametrize(
    "username", ["postgres", "postgres.example", "supabase_admin", "service_role"]
)
def test_privileged_login_denied(settings, monkeypatch, username):
    from flowpilot.config import ConfigurationError

    monkeypatch.setenv("FLOWPILOT_DB_USER", username)
    with pytest.raises(ConfigurationError) as error:
        Postgres.from_environment()
    assert str(error.value) == "FLOWPILOT_DB_USER"


POOLER = "aws-0-test-1.pooler.supabase.com"


@pytest.mark.parametrize("value", [None, ""])
def test_pooler_default_ca(settings, monkeypatch, value):
    import ssl
    from pathlib import Path

    from flowpilot import store

    monkeypatch.setenv("FLOWPILOT_DB_HOST", POOLER)
    if value is None:
        monkeypatch.delenv("FLOWPILOT_DB_CA")
    else:
        monkeypatch.setenv("FLOWPILOT_DB_CA", value)
    connect = MagicMock()
    monkeypatch.setattr(psycopg, "connect", connect)
    Postgres.from_environment().connect()
    options = connect.call_args.kwargs
    assert options["host"] == POOLER
    assert options["sslmode"] == "verify-full"
    assert options["gssencmode"] == "disable"
    assert Path(options["sslrootcert"]) == store._POOLER_CA
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.load_verify_locations(cafile=options["sslrootcert"])
    (root,) = ctx.get_ca_certs()
    assert (("commonName", "Supabase Root 2021 CA"),) in root["subject"]
    assert root["notAfter"] == "Apr 26 10:56:53 2031 GMT"


@pytest.mark.parametrize(
    "host",
    [
        "db.example.test",
        "db.project.supabase.co",
        "pooler.supabase.com",
        "a.b.pooler.supabase.com",
        "evilpooler.supabase.com",
        POOLER + ".example.org",
        POOLER + ".",
        "127.0.0.1",
        "-bad.pooler.supabase.com",
        "a" * 64 + ".pooler.supabase.com",
        "a.pooler.ſupabase.com",
        POOLER + ",db.example.test",
    ],
)
def test_non_pooler_needs_explicit_ca(settings, monkeypatch, host):
    from flowpilot.config import ConfigurationError

    monkeypatch.delenv("FLOWPILOT_DB_CA")
    monkeypatch.setenv("FLOWPILOT_DB_HOST", host)
    with pytest.raises(ConfigurationError, match="FLOWPILOT_DB_CA"):
        Postgres.from_environment()
    with pytest.raises(StorageError, match="FLOWPILOT_DB_CA"):
        Postgres(host, "worker", "fixture").connect()


def test_pooler_explicit_ca_wins(settings, monkeypatch):
    from flowpilot.config import ConfigurationError

    monkeypatch.setenv("FLOWPILOT_DB_HOST", POOLER)
    connect = MagicMock(side_effect=psycopg.OperationalError("untrusted root"))
    monkeypatch.setattr(psycopg, "connect", connect)
    database = Postgres.from_environment()
    with pytest.raises(psycopg.OperationalError):
        database.connect()
    connect.assert_called_once()
    assert connect.call_args.kwargs["sslrootcert"] == str(settings.root_cert)
    assert connect.call_args.kwargs["sslmode"] == "verify-full"
    settings.root_cert.unlink()
    with pytest.raises(ConfigurationError, match="FLOWPILOT_DB_CA"):
        Postgres.from_environment()
    with pytest.raises(StorageError):
        database.connect()
    connect.assert_called_once()


@pytest.mark.parametrize("case", ["missing", "malformed", "extra", "fingerprint"])
def test_damaged_bundle_fails_before_connect(tmp_path, monkeypatch, case):
    from flowpilot import store

    path = tmp_path / "root.crt"
    if case == "malformed":
        path.write_bytes(b"bad")
    if case == "extra":
        path.write_bytes(store._POOLER_CA.read_bytes() * 2)
    if case == "fingerprint":
        path.write_bytes(store._POOLER_CA.read_bytes())
        monkeypatch.setattr(store, "_POOLER_CA_SHA256", "0" * 64)
    monkeypatch.setattr(store, "_POOLER_CA", path)
    with pytest.raises(StorageError, match="Bundled Supabase CA"):
        Postgres(POOLER, "worker", "fixture").connect()
