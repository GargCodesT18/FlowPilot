"""Backend-only sandbox draft adapter. No send, payment, or arbitrary URL support."""

import hashlib
import json
import re
import time
from dataclasses import dataclass

import httpx

from .config import settings, valid_contact
from .invoice import Invoice
from .planner import _unique
from .store import Workflow
from .workflow import Outcome

_HOST = "https://api-m.sandbox.paypal.com"
_INVOICES = "/v2/invoicing/invoices"
_INVOICING = "https://uri.paypal.com/services/invoicing"
_ID = re.compile(r"INV2-[A-Z0-9-]{19}")
_UNKNOWN = Outcome("UNKNOWN")
_FAILED = Outcome("FAILED")


def _body(response: httpx.Response) -> dict:
    data = json.loads(response.content, object_pairs_hook=_unique)
    if not isinstance(data, dict):
        raise ValueError("Invalid provider response")
    return data


def _client(transport: httpx.MockTransport | None = None) -> httpx.Client:
    return httpx.Client(
        base_url=_HOST,
        transport=transport,
        trust_env=False,
        follow_redirects=False,
        timeout=httpx.Timeout(8, connect=3),
    )


def _authenticate(
    client: httpx.Client, client_id: str, secret: str, *, read_only: bool = False
) -> None:
    response = client.post(
        "/v1/oauth2/token",
        auth=(client_id, secret),
        data={"grant_type": "client_credentials", "scope": _INVOICING},
    )
    if response.status_code != 200:
        raise ValueError("Authentication failed")
    data = _body(response)
    # The OAuth response can advertise the service or an invoice-specific grant.
    allowed = {_INVOICING, _INVOICING + "/invoices/readwrite"}
    if read_only:
        allowed.add(_INVOICING + "/invoices/read")
    scope = data.get("scope")
    if not isinstance(scope, str) or allowed.isdisjoint(scope.split()):
        raise PermissionError("Missing sandbox invoicing scope")
    token = data["access_token"]
    if not isinstance(token, str) or not re.fullmatch(
        r"[A-Za-z0-9._~+/=-]{1,4096}", token
    ):
        raise ValueError("Invalid token")
    client.headers["Authorization"] = "Bearer " + token


@dataclass(frozen=True, repr=False)
class PayPalSandbox:
    """Inject confirmed sandbox contacts for the single Phase 1 fixture."""

    client_id: str
    secret: str
    merchant: str
    recipient: str
    transport: httpx.MockTransport | None = None
    enable_network: bool = False

    def __post_init__(self) -> None:
        if self.enable_network is not True and not isinstance(
            self.transport, httpx.MockTransport
        ):
            raise ValueError("Sandbox network disabled")
        if not self.client_id.strip() or not self.secret.strip():
            raise ValueError("Missing credentials")
        for address in (self.merchant, self.recipient):
            if not valid_contact(address):
                raise ValueError("Invalid sandbox contact")
        if self.merchant.lower() == self.recipient.lower():
            raise ValueError("Distinct contacts required")

    @classmethod
    def from_environment(
        cls, *, enable_network: bool = False, local: bool = False
    ) -> "PayPalSandbox":
        if enable_network is not True:
            raise ValueError("Sandbox network disabled")
        config = settings("paypal", local=local)
        return cls(
            config["PAYPAL_CLIENT_ID"],
            config["PAYPAL_CLIENT_SECRET"],
            config["PAYPAL_SANDBOX_MERCHANT"],
            config["PAYPAL_SANDBOX_RECIPIENT"],
            enable_network=True,
        )

    @property
    def target(self) -> str:
        binding = [
            self.client_id,
            self.merchant,
            self.recipient,
            self.transport is None,
        ]
        return (
            "paypal-sandbox:" + hashlib.sha256(json.dumps(binding).encode()).hexdigest()
        )

    def _payload(self, w: Workflow) -> dict:
        invoice = Invoice.model_validate(w.proposal.invoice.model_dump())
        if (
            invoice.customer_name != "Demo Studio"
            or invoice.total <= 0
            or not re.fullmatch("[a-f0-9]{32}", w.operation)
        ):
            raise ValueError("Unsupported invoice")
        return {
            "detail": {"currency_code": "USD", "reference": w.operation},
            "invoicer": {"email_address": self.merchant},
            "primary_recipients": [{"billing_info": {"email_address": self.recipient}}],
            "items": [
                {
                    "name": "Services (net of discount)",
                    "quantity": "1",
                    "unit_amount": {
                        "currency_code": "USD",
                        "value": str(invoice.total),
                    },
                }
            ],
        }

    def check_access(self) -> None:
        """OAuth-only preflight before review. A grant cannot prove draft creation."""
        try:
            with _client(self.transport) as client:
                _authenticate(client, self.client_id, self.secret)
        except (httpx.HTTPError, ValueError, KeyError, TypeError, RecursionError):
            raise ValueError("Sandbox OAuth verification failed") from None

    def create_draft(self, workflow: Workflow) -> Outcome:
        if workflow.status != "EXECUTING":
            return _FAILED
        attempted = False
        try:
            with _client(self.transport) as client:
                payload = self._payload(workflow)
                _authenticate(client, self.client_id, self.secret)
                if time.time() >= workflow.proposal.expires:
                    return _FAILED
                attempted = True
                response = client.post(
                    _INVOICES, json=payload, headers={"Prefer": "return=representation"}
                )
                if response.status_code in {400, 401, 403, 404, 422}:
                    return Outcome("FAILED", http_status=response.status_code)
                if response.status_code != 201:
                    return Outcome("UNKNOWN", http_status=response.status_code)
                invoice_id = _body(response)["id"]
                if not _ID.fullmatch(invoice_id):
                    return _UNKNOWN
                return self._verify(client, workflow, invoice_id, created=True)
        except (
            httpx.HTTPError,
            PermissionError,
            ValueError,
            KeyError,
            TypeError,
            RecursionError,
        ):
            return _UNKNOWN if attempted else _FAILED

    def reconcile(self, workflow: Workflow, invoice_id: str) -> Outcome:
        if (
            workflow.status != "UNKNOWN"
            or not isinstance(invoice_id, str)
            or not _ID.fullmatch(invoice_id)
            or (workflow.provider_id and workflow.provider_id != invoice_id)
        ):
            return _UNKNOWN
        try:
            with _client(self.transport) as client:
                _authenticate(client, self.client_id, self.secret, read_only=True)
                return self._verify(client, workflow, invoice_id, created=False)
        except (
            httpx.HTTPError,
            PermissionError,
            ValueError,
            KeyError,
            TypeError,
            RecursionError,
        ):
            return _UNKNOWN

    def _verify(
        self, client: httpx.Client, w: Workflow, invoice_id: str, *, created: bool
    ) -> Outcome:
        uncertain = Outcome("UNKNOWN", invoice_id if created else None)
        for attempt in range(2):
            try:
                response = client.get(f"{_INVOICES}/{invoice_id}")
                uncertain = Outcome(
                    "UNKNOWN", invoice_id if created else None, response.status_code
                )
                if response.status_code == 200:
                    if self._matches(_body(response), w, invoice_id):
                        return Outcome("PROVIDER_DRAFT_CREATED", invoice_id, 200)
                    return uncertain
                if response.status_code not in {502, 503, 504}:
                    return uncertain
            except httpx.TransportError:
                uncertain = Outcome("UNKNOWN", invoice_id if created else None)
            except (ValueError, KeyError, IndexError, TypeError, RecursionError):
                return uncertain
            if attempt == 0:
                time.sleep(0.1)
        return uncertain

    def _matches(self, data: dict, w: Workflow, invoice_id: str) -> bool:
        (recipient,) = data["primary_recipients"]
        (item,) = data["items"]
        expected = self._payload(w)["items"][0]
        return (
            data["id"] == invoice_id
            and data["status"] == "DRAFT"
            and data["detail"]["reference"] == w.operation
            and data["detail"]["currency_code"] == "USD"
            and item["name"] == expected["name"]
            and item["unit_amount"] == expected["unit_amount"]
            and isinstance(item["quantity"], str)
            and re.fullmatch(r"1(?:\.0+)?", item["quantity"]) is not None
            and data["amount"]["currency_code"] == "USD"
            and data["amount"]["value"] == str(w.proposal.invoice.total)
            and data["invoicer"]["email_address"] == self.merchant
            and recipient["billing_info"]["email_address"] == self.recipient
            and not data.get("additional_recipients")
        )
