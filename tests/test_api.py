import json
import time
from datetime import UTC, datetime
from uuid import uuid4

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import HTTPException
from fastapi.testclient import TestClient

from flowpilot.api import DEMO, HOOK, LOCAL, build
from flowpilot.auth import Sessions, SupabaseAuth
from flowpilot.paypal import PayPalSandbox
from flowpilot.planner import EXAMPLE
from flowpilot.store import Owner
from flowpilot.webhooks import Inbox

API = "/api/v1/"
WORK = API + "workflows"
SESSION = API + "session"
HEAD = {"Origin": LOCAL, "X-FlowPilot": "1"}


@pytest.fixture
def client(tmp_path):
    app = build(tmp_path, tmp_path / "db", {DEMO.actor: DEMO}, LOCAL)
    with TestClient(app, base_url=LOCAL, client=("127.0.0.1", 1000)) as c:
        yield c


def login(client):
    response = client.post(SESSION, json={}, headers=HEAD)
    assert response.status_code == 200
    assert "HttpOnly" in response.headers["set-cookie"]


def test_session(client):
    assert client.get(WORK).status_code == 401
    assert client.post(SESSION, json={}).status_code == 403
    assert (
        client.post(
            SESSION, json={}, headers={**HEAD, "Origin": "https://bad.test"}
        ).status_code
        == 403
    )
    login(client)
    handle = client.cookies["fp_demo"]
    assert client.get(WORK).json() == []
    assert client.request("DELETE", SESSION, json={}, headers=HEAD).is_success
    client.cookies.set("fp_demo", handle)
    assert client.get(WORK).status_code == 401


@pytest.mark.parametrize("choice", ["approve", "reject"])
def test_review(client, choice):
    login(client)
    data = {"request_id": str(uuid4()), "text": EXAMPLE}
    result = client.post(WORK, json=data, headers=HEAD)
    assert result.status_code == 201
    w = result.json()
    assert w["total"] == "180.00"
    assert client.post(WORK, json=data, headers=HEAD).status_code == 409
    path = WORK + "/" + w["id"]
    assert client.get(path).json()["digest"] == w["digest"]
    decision = path + "/decision"
    body = {"digest": w["digest"], "decision": choice}
    for extra, code in [
        ({"digest": "a" * 64}, 409),
        ({"tenant": "other"}, 422),
        ({"approved": True}, 422),
    ]:
        assert (
            client.post(decision, json={**body, **extra}, headers=HEAD).status_code
            == code
        )
    assert client.post(decision, json=body, headers=HEAD).is_success
    assert client.post(decision, json=body, headers=HEAD).status_code == 409
    rows = client.get(WORK).json()
    assert len(rows) == 1
    assert rows[0]["status"] == (
        "REJECTED" if choice == "reject" else "MOCK_DRAFT_CREATED"
    )
    assert rows[0]["events"][-1][0] == rows[0]["status"]
    assert client.get(WORK + "?before=" + rows[0]["cursor"]).json() == []


@pytest.mark.parametrize(
    "extra", [{"actor": "x"}, {"text": "send money"}, {"invoice": {}}, {"total": "5"}]
)
def test_invalid(client, extra):
    login(client)
    response = client.post(
        WORK, json={"request_id": str(uuid4()), "text": EXAMPLE, **extra}, headers=HEAD
    )
    assert response.status_code == 422 and EXAMPLE not in response.text


def test_limits(client):
    assert client.post(SESSION, headers=HEAD, json={"x": "a" * 8192}).status_code == 413
    assert (
        client.post(
            SESSION,
            headers={**HEAD, "content-type": "application/json"},
            content=b'{"a":1,"a":2}',
        ).status_code
        == 400
    )
    for _ in range(10):
        response = client.post(SESSION, json={}, headers=HEAD)
    assert response.status_code == 429
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]


def test_disabled_hook(client):
    assert client.post(HOOK, json={}).status_code == 404


def identity(actor, wrong_key=False, **changes):
    key = ec.generate_private_key(ec.SECP256R1())
    jwk = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(key.public_key()))
    project = "a" * 20
    now = int(time.time())
    claims = dict(
        sub=str(actor),
        iss=f"https://{project}.supabase.co/auth/v1",
        aud="authenticated",
        exp=now + 500,
        iat=now,
        role="authenticated",
        is_anonymous=False,
        session_id=str(uuid4()),
    )
    if wrong_key:
        key = ec.generate_private_key(ec.SECP256R1())
    token = jwt.encode(
        {**claims, **changes}, key, algorithm="ES256", headers={"kid": "test"}
    )

    def reply(request):
        if request.method == "POST":
            return httpx.Response(200, json={"access_token": token})
        return httpx.Response(200, json={"keys": [dict(jwk, kid="test", alg="ES256")]})

    return SupabaseAuth(project, "sb_publishable_fixture", httpx.MockTransport(reply))


@pytest.mark.parametrize(
    "change",
    [
        {"wrong_key": True},
        {"iss": "wrong"},
        {"exp": 1},
        {"role": "service_role"},
        {"aud": "other"},
        {"is_anonymous": True},
        {"sub": "invalid"},
    ],
)
def test_invalid_claims(change):
    with pytest.raises(HTTPException) as e:
        identity(uuid4(), **change).authenticate("example", "fixture")
    assert e.value.status_code == 401


@pytest.mark.parametrize("same_actor", [True, False])
@pytest.mark.parametrize("field", ["text", "task"])
def test_isolated_members(tmp_path, same_actor, field):
    a = Owner(uuid4(), uuid4())
    b = Owner(uuid4(), a.actor) if same_actor else Owner(a.tenant, uuid4())
    origin = "https://test.local"

    def connect(member):
        app = build(
            tmp_path,
            tmp_path / "db",
            {member.actor: member},
            origin,
            identity(member.actor),
        )
        c = TestClient(app, base_url=origin, headers={**HEAD, "Origin": origin})
        response = c.post(
            SESSION, json={"email": "demo@example.test", "password": "fixture"}
        )
        assert response.status_code == 200
        assert "Secure" in response.headers["set-cookie"]
        return c

    with connect(a) as first, connect(b) as other:
        w = first.post(WORK, json={"request_id": str(uuid4()), field: EXAMPLE}).json()
        assert other.get(WORK).json() == []
        path = WORK + "/" + w["id"]
        assert other.get(path).status_code == 404
        assert (
            other.post(
                path + "/decision", json={"digest": w["digest"], "decision": "approve"}
            ).status_code
            == 409
        )
        assert first.get(path).json()["status"] == "PROPOSED"


def test_revocation():
    members = {DEMO.actor: DEMO}
    sessions = Sessions(members)
    with pytest.raises(HTTPException):
        sessions.issue(uuid4(), time.time() + 20)
    token = sessions.issue(DEMO.actor, time.time() + 20)
    members.clear()
    with pytest.raises(HTTPException):
        sessions.resolve(token)


def test_membership_move_invalidates_handle():
    members = {DEMO.actor: DEMO}
    sessions = Sessions(members)
    handle = sessions.issue(DEMO.actor, time.time() + 60)
    members[DEMO.actor] = Owner(uuid4(), DEMO.actor)
    with pytest.raises(HTTPException):
        sessions.resolve(handle)
    assert handle not in sessions.active
    assert sessions.activity(members[DEMO.actor]) == []


@pytest.fixture
def webhook(tmp_path):
    calls = []

    def respond(request):
        calls.append(request.url.path)
        if request.url.path == "/v1/oauth2/token":
            return httpx.Response(200, json={"access_token": "fixture"})
        data = json.loads(request.content)
        assert data["webhook_id"] == "TEST"
        return httpx.Response(
            200,
            json={
                "verification_status": "SUCCESS"
                if data["transmission_sig"] == "valid"
                else "FAILURE"
            },
        )

    provider = PayPalSandbox(
        "fixture",
        "fixture",
        "a@example.test",
        "b@example.test",
        httpx.MockTransport(respond),
    )
    inbox = Inbox(provider, "TEST", DEMO, tmp_path / "ledger", tmp_path)
    headers = {
        "paypal-auth-algo": "SHA256withRSA",
        "paypal-cert-url": "https://api.sandbox.paypal.com/v1/notifications/certs/test",
        "paypal-transmission-time": datetime.now(UTC).isoformat(),
        "paypal-transmission-id": "test",
        "paypal-transmission-sig": "valid",
    }
    body = json.dumps(
        {
            "id": "TEST",
            "event_type": "INVOICING.INVOICE.CREATED",
            "resource": {
                "invoice": {
                    "id": "INV2-TEST-ONLY-FAKE-0001",
                    "detail": {"reference": "a" * 32},
                }
            },
        }
    ).encode()
    return inbox, headers, body, calls


@pytest.mark.parametrize(
    "bad",
    [
        {"paypal-transmission-sig": "invalid"},
        {"paypal-cert-url": "http://localhost"},
        {"paypal-transmission-time": "2020-01-01T00:00:00Z"},
        {"paypal-auth-algo": ""},
    ],
)
def test_forgery(webhook, bad):
    inbox, headers, body, _ = webhook
    with pytest.raises(HTTPException):
        inbox.receive({**headers, **bad}, body)
    assert not (inbox.directory / "inbox.sqlite").exists()


def test_dedup(webhook):
    inbox, headers, body, calls = webhook
    for _ in range(2):
        inbox.receive(headers, body)
    assert len(calls) == 4
    import sqlite3
    from contextlib import closing

    with closing(sqlite3.connect(inbox.directory / "inbox.sqlite")) as db:
        assert db.execute("select count(*) from receipts").fetchone() == (1,)
    with pytest.raises(HTTPException):
        inbox.receive(headers, b'{"id":"test"}')


def test_webhook_reconciles_only_after_get(webhook, monkeypatch):
    from flowpilot.ledger import Decision
    from flowpilot.planner import plan_invoice
    from flowpilot.store import Store
    from flowpilot.workflow import Outcome

    inbox, headers, body, _ = webhook
    store = Store(inbox.database, DEMO, inbox.provider.target)
    w = store.propose(plan_invoice(EXAMPLE), 900)
    store.decide(w.id, w.digest, Decision.APPROVE)
    store.finish(store.claim(w.id, w.digest), "UNKNOWN")
    payload = body.replace(b"a" * 32, w.operation.encode())
    lookups = []

    def verify(self, workflow, remote):
        lookups.append(workflow.operation)
        if len(lookups) == 1:
            return Outcome("UNKNOWN")
        return Outcome("PROVIDER_DRAFT_CREATED", remote, 200)

    monkeypatch.setattr(PayPalSandbox, "reconcile", verify)
    with pytest.raises(HTTPException) as error:
        inbox.receive(headers, payload)
    assert error.value.status_code == 503
    assert store.read(w.id).status == "UNKNOWN"
    inbox.receive(headers, payload)
    inbox.receive(headers, payload)
    assert store.read(w.id).status == "PROVIDER_DRAFT_CREATED"
    assert lookups == [w.operation, w.operation]


def test_webhook_http_replay_after_restart(webhook):
    import sqlite3
    from contextlib import closing

    from flowpilot.store import Store

    inbox, headers, body, calls = webhook
    origin = "https://app.example.test"
    proof = inbox.directory / "inbox.sqlite"

    def connect():
        app = build(
            inbox.directory,
            inbox.database,
            {DEMO.actor: DEMO},
            origin,
            identity(DEMO.actor),
            inbox.provider,
            inbox,
        )
        return TestClient(app, base_url=origin)

    headers["content-type"] = "application/json"
    with connect() as c:
        assert c.get(HOOK).status_code == 405
        for extra, code in [
            ({"host": "foreign.test"}, 403),
            ({"content-encoding": "gzip"}, 400),
            ({"paypal-transmission-time": "2001-01-01T00:00:00Z"}, 400),
        ]:
            assert (
                c.post(HOOK, content=body, headers={**headers, **extra}).status_code
                == code
            )
        assert (
            c.post(
                HOOK,
                content=body,
                headers=[*headers.items(), ("paypal-auth-algo", "SHA256withRSA")],
            ).status_code
            == 400
        )
        assert not calls
        assert (
            c.post(
                HOOK,
                content=body,
                headers={**headers, "paypal-transmission-sig": "wrong"},
            ).status_code
            == 403
        )
        assert not proof.exists()
        assert c.post(HOOK, content=body, headers=headers).status_code == 204
    with connect() as restarted:
        assert restarted.post(HOOK, content=body, headers=headers).status_code == 204
    with closing(sqlite3.connect(proof)) as db:
        assert db.execute("SELECT count(*) FROM receipts").fetchone() == (1,)
    assert not Store(inbox.database, DEMO, inbox.provider.target).recent()
    assert (
        calls == ["/v1/oauth2/token", "/v1/notifications/verify-webhook-signature"] * 3
    )


def test_acceptance_harness(tmp_path, monkeypatch):
    from scripts.verify_hosted import check_pair

    owners = [Owner(uuid4(), uuid4()) for _ in range(2)]
    credentials = [
        {"email": f"{i}@example.test", "password": "fixture"} for i in range(2)
    ]
    ids = {c["email"]: o.actor for c, o in zip(credentials, owners, strict=True)}
    monkeypatch.setattr(
        SupabaseAuth,
        "authenticate",
        lambda self, email, password: (ids[email], time.time() + 60),
    )
    clients = []
    for member in owners:
        origin = "https://test.local"
        app = build(
            tmp_path,
            tmp_path / "db",
            {member.actor: member},
            origin,
            identity(member.actor),
        )
        clients.append(
            TestClient(app, base_url=origin, headers={**HEAD, "Origin": origin})
        )
    with clients[0], clients[1]:
        check_pair(clients, credentials, owners)


@pytest.mark.parametrize(
    "state,expected",
    [
        (None, "unmatched"),
        ("EXECUTING", None),
        ("APPROVED", None),
        ("REJECTED", "closed"),
        ("PROVIDER_DRAFT_CREATED", "confirmed"),
        ("UNKNOWN", "confirmed"),
    ],
)
def test_worker_receipt(state, expected):
    from unittest.mock import Mock

    from flowpilot.webhooks import reconcile_receipt

    store, runner = Mock(), Mock()
    item = Mock(
        status=state, provider_id="test" if state == "PROVIDER_DRAFT_CREATED" else None
    )
    store.by_operation.return_value = item if state else None
    runner.reconcile.return_value = Mock(
        status="PROVIDER_DRAFT_CREATED", provider_id="test"
    )
    assert reconcile_receipt(store, runner, "operation", "test") == expected
    assert runner.reconcile.call_count == int(state == "UNKNOWN")
    runner.decide.assert_not_called()
    runner.recover.assert_not_called()
    if state == "UNKNOWN":
        runner.reconcile.return_value = Mock(status="UNKNOWN")
        assert reconcile_receipt(store, runner, "operation", "test") is None
        item.provider_id = "different"
        assert reconcile_receipt(store, runner, "operation", "test") == "unmatched"
