import json
import sqlite3
from contextlib import closing
from urllib.parse import parse_qs
from uuid import uuid4

import httpx
import pytest

from flowpilot.ledger import Decision, Refused
from flowpilot.paypal import PayPalSandbox
from flowpilot.planner import EXAMPLE
from flowpilot.store import Owner
from flowpilot.workflow import Runner

ID = "INV2-TEST-ONLY-FAKE-0001"
CONTACTS = (
    "client-fixture",
    "private-fixture",
    "merchant@example.test",
    "buyer@example.test",
)


class Sandbox:
    def __init__(self):
        self.calls = []
        self.create = 201
        self.get = [200]
        self.changes = {}
        self.auth = 200
        self.scope = "https://uri.paypal.com/services/invoicing"

    def __call__(self, request):
        assert request.url.host == "api-m.sandbox.paypal.com"
        assert request.url.scheme == "https"
        assert request.extensions["timeout"]["connect"] == 3
        path = request.url.path
        self.calls.append((request.method, path))
        if path == "/v1/oauth2/token":
            assert parse_qs(request.content.decode("ascii")) == {
                "grant_type": ["client_credentials"],
                "scope": ["https://uri.paypal.com/services/invoicing"],
            }
            assert request.headers["authorization"].startswith("Basic ")
            return httpx.Response(
                self.auth, json={"access_token": "private-token", "scope": self.scope}
            )
        assert request.headers["authorization"] == "Bearer private-token"
        if request.method == "POST":
            assert path == "/v2/invoicing/invoices"
            assert request.headers["prefer"] == "return=representation"
            self.payload = json.loads(request.content)
            if self.create == "timeout":
                raise httpx.ReadTimeout("private-fixture")
            if self.create == "malformed":
                return httpx.Response(201, text="private-fixture")
            return httpx.Response(self.create, json={"id": ID})
        assert path == "/v2/invoicing/invoices/" + ID
        status = self.get.pop(0)
        if status == "timeout":
            raise httpx.ReadTimeout("private-fixture")
        return httpx.Response(
            status,
            json={
                **self.payload,
                "id": ID,
                "status": "DRAFT",
                "amount": {"currency_code": "USD", "value": "180.00"},
                **self.changes,
            },
        )

    @property
    def creates(self):
        return self.calls.count(("POST", "/v2/invoicing/invoices"))


@pytest.fixture
def setup(tmp_path):
    fake = Sandbox()
    args = (tmp_path / "db.sqlite", tmp_path / "graph.sqlite", Owner(uuid4(), uuid4()))
    adapter = PayPalSandbox(*CONTACTS, transport=httpx.MockTransport(fake))
    runner = Runner(*args, provider=adapter)
    w = runner.start(EXAMPLE)
    assert not fake.calls
    return fake, runner, w, args


def test_verified(setup):
    fake, runner, w, args = setup
    result = runner.decide(w.id, w.digest, Decision.APPROVE)
    assert result.status == "PROVIDER_DRAFT_CREATED"
    assert result.provider_id == ID and result.provider_status == "DRAFT"
    assert fake.payload["detail"]["reference"] == w.operation
    assert fake.payload["items"][0]["unit_amount"] == {
        "currency_code": "USD",
        "value": "180.00",
    }
    with pytest.raises(Refused):
        runner.decide(w.id, w.digest, Decision.APPROVE)
    assert fake.creates == 1


@pytest.mark.parametrize(
    "scope",
    [
        None,
        [],
        "",
        "openid",
        "https://uri.paypal.com/services/invoicing/invoices/read",
        "https://uri.paypal.com/services/invoicing-fake",
    ],
)
def test_missing_create_scope(setup, scope):
    fake, runner, w, _ = setup
    fake.scope = scope
    adapter = PayPalSandbox(*CONTACTS, transport=httpx.MockTransport(fake))
    with pytest.raises(PermissionError):
        adapter.check_access()
    assert runner.decide(w.id, w.digest, Decision.APPROVE).status == "FAILED"
    assert fake.creates == 0


def test_preflight_and_read_only_reconciliation(setup):
    fake, runner, w, _ = setup
    fake.scope = "openid https://uri.paypal.com/services/invoicing/invoices/readwrite"
    adapter = PayPalSandbox(*CONTACTS, transport=httpx.MockTransport(fake))
    adapter.check_access()
    assert fake.calls == [("POST", "/v1/oauth2/token")]
    fake.create = "timeout"
    assert runner.decide(w.id, w.digest, Decision.APPROVE).status == "UNKNOWN"
    fake.scope = "https://uri.paypal.com/services/invoicing/invoices/read"
    assert runner.reconcile(w.id, ID).status == "PROVIDER_DRAFT_CREATED"
    assert fake.creates == 1


@pytest.mark.parametrize(
    "status", [400, 401, 403, 404, 422, 409, 429, 500, 503, 302, "timeout", "malformed"]
)
def test_create_errors(setup, status, caplog):
    fake, runner, w, args = setup
    fake.create = status
    result = runner.decide(w.id, w.digest, Decision.APPROVE)
    expected = "FAILED" if status in {400, 401, 403, 404, 422} else "UNKNOWN"
    assert result.status == expected
    assert runner.recover(w.id) == result
    assert fake.creates == 1
    with closing(sqlite3.connect(args[0])) as db:
        row = db.execute(
            "SELECT http_status FROM events WHERE workflow=? AND event=?",
            (w.id, expected),
        ).fetchone()
        assert row == (status if isinstance(status, int) else None,)
    assert "private-" not in caplog.text + repr(result) + str(runner.history(w.id))


@pytest.mark.parametrize(
    "changes",
    [
        {"status": "SENT"},
        {"status": "PAID"},
        {"id": "other"},
        {"detail": {"reference": "other"}},
        {"amount": {"currency_code": "USD", "value": "1.00"}},
        {"amount": {"currency_code": "EUR", "value": "180.00"}},
        {"primary_recipients": []},
        {"items": []},
        {
            "items": [
                {
                    "name": "unapproved",
                    "quantity": "1",
                    "unit_amount": {"currency_code": "USD", "value": "180.00"},
                }
            ]
        },
        {"invoicer": {}},
        {"additional_recipients": ["unapproved@example.test"]},
    ],
)
def test_mismatch(setup, changes):
    fake, runner, w, _ = setup
    fake.changes = changes
    result = runner.decide(w.id, w.digest, Decision.APPROVE)
    assert result.status == "UNKNOWN" and result.provider_id == ID
    assert result.provider_status is None


def test_get_retries(setup):
    fake, runner, w, _ = setup
    fake.get = ["timeout", 503]
    result = runner.decide(w.id, w.digest, Decision.APPROVE)
    assert result.status == "UNKNOWN" and result.provider_id == ID
    assert not fake.get
    fake.get = [200]
    assert runner.reconcile(w.id, ID).status == "PROVIDER_DRAFT_CREATED"
    assert fake.creates == 1


def test_uncertain(setup):
    fake, runner, w, _ = setup
    fake.create = "timeout"
    assert runner.decide(w.id, w.digest, Decision.APPROVE).status == "UNKNOWN"
    calls = list(fake.calls)
    assert runner.reconcile(w.id, "../../send").status == "UNKNOWN"
    assert calls == fake.calls
    assert runner.reconcile(w.id, ID).status == "PROVIDER_DRAFT_CREATED"
    assert fake.creates == 1


def test_auth_error(setup):
    fake, runner, w, _ = setup
    fake.auth = 401
    assert runner.decide(w.id, w.digest, Decision.APPROVE).status == "FAILED"
    assert not fake.creates


def test_target_binding(setup):
    fake, runner, w, args = setup
    changed = PayPalSandbox(
        *CONTACTS[:3], "other@example.test", httpx.MockTransport(fake)
    )
    for provider in [None, changed]:
        with pytest.raises(Refused):
            Runner(*args, provider=provider).decide(w.id, w.digest, Decision.APPROVE)
    assert runner.decide(w.id, w.digest, Decision.REJECT).status == "REJECTED"
    assert not fake.calls


def test_disabled():
    with pytest.raises(ValueError):
        PayPalSandbox(*CONTACTS)
    with pytest.raises(ValueError):
        PayPalSandbox(*CONTACTS[:3], "bad", httpx.MockTransport(Sandbox()))


def test_config_is_scoped_and_opt_in(monkeypatch):
    import os

    from flowpilot import config

    source = {
        "PAYPAL_MODE": "sandbox",
        "PAYPAL_CLIENT_ID": CONTACTS[0],
        "PAYPAL_CLIENT_SECRET": CONTACTS[1],
        "PAYPAL_SANDBOX_MERCHANT": CONTACTS[2],
        "PAYPAL_SANDBOX_RECIPIENT": CONTACTS[3],
        "UNRELATED_FIXTURE": "not-for-paypal",
    }
    calls = []

    def load(path, *, interpolate):
        calls.append(interpolate)
        return source

    monkeypatch.setattr(config, "dotenv_values", load)
    monkeypatch.delenv("PAYPAL_CLIENT_SECRET", raising=False)
    with pytest.raises(ValueError):
        PayPalSandbox.from_environment(local=True)
    assert not calls
    adapter = PayPalSandbox.from_environment(enable_network=True, local=True)
    assert calls == [False]
    assert CONTACTS[1] not in repr(adapter)
    assert "PAYPAL_CLIENT_SECRET" not in os.environ
    assert set(config.settings("oauth", local=True)) == {
        "PAYPAL_MODE",
        "PAYPAL_CLIENT_ID",
        "PAYPAL_CLIENT_SECRET",
    }
    assert "UNRELATED_FIXTURE" not in config.settings("paypal", local=True)


@pytest.mark.parametrize(
    "bad", ["PAYPAL_MODE", "PAYPAL_CLIENT_SECRET", "PAYPAL_SANDBOX_RECIPIENT"]
)
def test_config_failure_redacted(monkeypatch, bad):
    from flowpilot.config import ConfigurationError

    for key, value in zip(
        (
            "PAYPAL_MODE",
            "PAYPAL_CLIENT_ID",
            "PAYPAL_CLIENT_SECRET",
            "PAYPAL_SANDBOX_MERCHANT",
            "PAYPAL_SANDBOX_RECIPIENT",
        ),
        ("sandbox", *CONTACTS),
        strict=True,
    ):
        monkeypatch.setenv(key, value)
    monkeypatch.setenv(bad, "private-invalid ")
    with pytest.raises(ConfigurationError) as error:
        PayPalSandbox.from_environment(enable_network=True)
    assert str(error.value) == bad


def test_get_duplicate_keys(setup, monkeypatch):
    fake, runner, w, _ = setup

    def malformed(self, url):
        return httpx.Response(200, content=b'{"status":"SENT","status":"DRAFT"}')

    monkeypatch.setattr(httpx.Client, "get", malformed)
    assert runner.decide(w.id, w.digest, Decision.APPROVE).status == "UNKNOWN"
    assert fake.creates == 1
