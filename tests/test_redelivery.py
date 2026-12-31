import json

import httpx
import pytest

from scripts.check_redelivery import KIND, SCOPE, URL, check, resend_once


@pytest.mark.parametrize(
    "case",
    [
        "ok",
        "other_url",
        "other_kind",
        "other_draft",
        "redirect",
        "amount",
        "reference",
        "approved",
        "timeout",
        "unexpected",
    ],
)
def test_redelivery(case):
    draft = "INV2-" + "A" * 19
    calls = []

    def respond(request):
        assert request.url.host == "api-m.sandbox.paypal.com"
        calls.append(request.method)
        if request.url.path == "/v1/oauth2/token":
            return httpx.Response(200, json={"scope": SCOPE, "access_token": "fixture"})
        if request.method == "POST":
            assert calls == ["POST", "GET", "GET", "POST"]
            assert request.url.path == "/v1/notifications/webhooks-events/EVENT/resend"
            assert json.loads(request.content) == {"webhook_ids": ["HOOK"]}
            if case == "timeout":
                raise httpx.ReadTimeout("simulated")
            return httpx.Response(202 if case == "approved" else 500)
        assert request.method == "GET"
        if request.url.path == "/v1/notifications/webhooks/HOOK":
            if case == "redirect":
                return httpx.Response(302, headers={"Location": "https://example.test"})
            return httpx.Response(
                200,
                json={
                    "id": "HOOK",
                    "url": URL if case != "other_url" else URL + "/",
                    "event_types": [{"name": KIND}],
                },
            )
        assert request.url.path == "/v1/notifications/webhooks-events/EVENT"
        return httpx.Response(
            200,
            json={
                "id": "EVENT",
                "event_type": KIND if case != "other_kind" else "OTHER",
                "resource": {
                    "invoice": {
                        "id": draft if case != "other_draft" else "other",
                        "detail": {
                            "reference": "a" * (31 if case == "reference" else 32)
                        },
                        "amount": {
                            "currency_code": "USD",
                            "value": "180.00" if case != "amount" else "10.00",
                        },
                    }
                },
            },
        )

    with httpx.Client(
        base_url="https://api-m.sandbox.paypal.com",
        transport=httpx.MockTransport(respond),
    ) as client:
        args = (client, "demo", "fixture", "HOOK", "EVENT", draft)
        if case == "ok":
            check(*args)
            assert calls == ["POST", "GET", "GET"]
        elif case == "approved":
            resend_once(*args)
        elif case in ("timeout", "unexpected"):
            with pytest.raises((httpx.ReadTimeout, RuntimeError)):
                resend_once(*args)
        else:
            with pytest.raises((ValueError, httpx.HTTPStatusError)):
                resend_once(*args)
    assert calls.count("POST") == (
        2 if case in ("approved", "timeout", "unexpected") else 1
    )
