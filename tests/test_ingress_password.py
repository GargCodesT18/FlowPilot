"""Offline only. Never connect to a database or prompt for real credentials."""

from unittest.mock import MagicMock

import pytest

from scripts import ingress_password as setup

HOST = "example.pooler.supabase.com"


@pytest.fixture
def connection(monkeypatch):
    factory = MagicMock()
    monkeypatch.setattr(setup, "Postgres", factory)
    return factory.return_value.connect.return_value.__enter__.return_value


@pytest.mark.parametrize("gate", [None, (True, True), (False, False)])
def test_activation_refuses_unsafe_or_enabled_role(connection, gate):
    connection.execute.return_value.fetchone.side_effect = [("postgres",), gate]
    with pytest.raises(SystemExit):
        setup.activate(HOST, "x" * 48, "admin-fixture")
    connection.pgconn.change_password.assert_not_called()


def test_only_fixed_login_enabled(connection):
    connection.execute.return_value.fetchone.side_effect = [
        ("postgres",),
        (False, True),
        (True, True),
    ]
    setup.activate(HOST, "x" * 48, "admin-fixture")
    connection.pgconn.change_password.assert_called_once_with(
        b"flowpilot_ingress", b"x" * 48
    )
    queries = [call.args[0] for call in connection.execute.call_args_list]
    assert all("x" * 48 not in sql for sql in queries)
    assert sum("ALTER ROLE flowpilot_ingress LOGIN" in sql for sql in queries) == 1


@pytest.mark.parametrize("routes", [0, 2])
def test_verify_requires_one_route(connection, routes):
    connection.execute.return_value.fetchone.side_effect = [
        (True, True),
        (setup.ROLE, setup.ROLE, routes),
    ]
    with pytest.raises(SystemExit):
        setup.verify(HOST, "x" * 48)
    connection.pgconn.change_password.assert_not_called()


def test_reused_admin_rejected(connection):
    with pytest.raises(SystemExit):
        setup.activate(HOST, "x" * 48, "x" * 48)
    connection.execute.assert_not_called()
