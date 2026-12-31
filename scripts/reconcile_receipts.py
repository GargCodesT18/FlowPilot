"""One authorized sandbox receipt sweep. Never approve, recover or create."""

import logging
import os
from pathlib import Path
from uuid import UUID

from flowpilot.paypal import PayPalSandbox
from flowpilot.store import Owner, Postgres
from flowpilot.webhooks import process_pending


def main() -> None:
    database = Postgres.from_environment()
    owner = Owner(
        UUID(os.environ["FLOWPILOT_TENANT"]),
        UUID(os.environ["FLOWPILOT_WEBHOOK_ACTOR"]),
    )
    if database.mapped_tenant() != owner.tenant or os.environ[
        "FLOWPILOT_MEMBERS"
    ] != str(owner.actor):
        raise ValueError("Invalid scope")
    provider = PayPalSandbox.from_environment(enable_network=True)
    print(
        "Receipts finalized:",
        process_pending(database, owner, provider, Path(os.environ["FLOWPILOT_DATA"])),
    )


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    try:
        main()
    except Exception:
        raise SystemExit(
            "Sweep stopped. Inspect pending receipt counts before retry."
        ) from None
