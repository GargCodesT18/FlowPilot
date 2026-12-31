"""Check by default. A targeted resend requires both a flag and confirmation."""

import argparse
import logging
import re
import sys
import warnings
from getpass import GetPassWarning, getpass

import httpx

from flowpilot.paypal import _body, _client

URL = "https://ryyrxqeitjypablxtuzo.supabase.co/functions/v1/paypal-sandbox"
SCOPE = "https://uri.paypal.com/services/applications/webhooks"
KIND = "INVOICING.INVOICE.CREATED"


def check(
    client: httpx.Client, app: str, secret: str, hook: str, event: str, draft: str
) -> None:
    if (
        not re.fullmatch(r"[A-Za-z0-9-]{1,100}", hook)
        or not re.fullmatch(r"[A-Za-z0-9-]{1,100}", event)
        or not re.fullmatch(r"INV2-[A-Z0-9-]{19}", draft)
    ):
        raise ValueError("Invalid identifier")
    auth = client.post(
        "/v1/oauth2/token",
        auth=(app, secret),
        data={"grant_type": "client_credentials", "scope": SCOPE},
    )
    auth.raise_for_status()
    grant = _body(auth)
    if SCOPE not in grant["scope"].split():
        raise PermissionError
    client.headers["Authorization"] = "Bearer " + grant["access_token"]
    registration = client.get("/v1/notifications/webhooks/" + hook)
    registration.raise_for_status()
    target = _body(registration)
    if (
        target["id"] != hook
        or target["url"] != URL
        or KIND not in {item["name"] for item in target["event_types"]}
    ):
        raise ValueError("Subscription mismatch")
    response = client.get("/v1/notifications/webhooks-events/" + event)
    response.raise_for_status()
    payload = _body(response)
    resource = payload["resource"]
    invoice = resource.get("invoice", resource)
    if (
        payload["id"] != event
        or payload["event_type"] != KIND
        or invoice["id"] != draft
        or not re.fullmatch("[a-f0-9]{32}", invoice["detail"]["reference"])
        or invoice["amount"]["currency_code"] != "USD"
        or invoice["amount"]["value"] != "180.00"
    ):
        raise ValueError("Event mismatch")


def resend_once(
    client: httpx.Client, app: str, secret: str, hook: str, event: str, draft: str
) -> None:
    """Revalidate the exact subscription immediately before requesting one resend."""
    check(client, app, secret, hook, event, draft)
    response = client.post(
        f"/v1/notifications/webhooks-events/{event}/resend",
        json={"webhook_ids": [hook]},
    )
    if response.status_code != 202:
        raise RuntimeError("Unexpected resend response")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resend-once", action="store_true")
    options = parser.parse_args()
    logging.disable(logging.CRITICAL)
    warnings.simplefilter("error", GetPassWarning)
    if not sys.stdin.isatty():
        raise SystemExit("Use a private interactive terminal")
    try:
        with _client() as session:
            action = check
            if options.resend_once:
                print("One sandbox resend to", URL)
                if (
                    input("With approval, type RESEND ONCE to continue: ")
                    != "RESEND ONCE"
                ):
                    raise SystemExit("Cancelled before authentication")
                action = resend_once
            action(
                session,
                getpass("Sandbox client ID: "),
                getpass("Sandbox client secret: "),
                getpass("Current webhook ID: "),
                getpass("Original event ID: "),
                getpass("Original draft ID: "),
            )
    except httpx.HTTPStatusError as error:
        raise SystemExit(
            f"Preflight stopped. HTTP {error.response.status_code}"
        ) from None
    except Exception:
        raise SystemExit("Stopped. Check delivery history before any retry.") from None
    if options.resend_once:
        print("PayPal HTTP 202. Delivery pending verification. Do not retry.")
    else:
        print("Subscription and event matched. No delivery requested.")
