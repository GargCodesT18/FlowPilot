"""A disposable, populated interview workspace. Always loopback and offline."""

from pathlib import Path
from tempfile import TemporaryDirectory
from time import time

import uvicorn

from flowpilot.api import DEMO, LOCAL, build
from flowpilot.ledger import Decision
from flowpilot.planner import interpret
from flowpilot.workflow import Runner


def populate(folder: Path) -> None:
    """Synthetic calendar dates, actual offline review and mock execution paths."""
    for days, customer, amount in [
        (6, "Juniper Lab", 860),
        (5, "Cobalt Design", 1200),
        (4, "Moss Studio", 490),
        (3, "Maple Works", 1850),
        (2, "Arc Studio", 1340),
        (1, "Northstar Lab", 2310),
        (0, "Silver Fern", 580),
        (0, "Atlas Works", 2250),
        (0, "Echo Design", 3200),
        (0, "Harbor Studio", 960),
    ]:
        runner = Runner(
            folder / "ledger.sqlite",
            folder / "graph.sqlite",
            DEMO,
            clock=lambda offset=days: time() - 86400 * offset,
        )
        invoice = interpret(f"Invoice {customer} for USD {amount} with 5% off", None)
        row = runner.prepare(invoice)
        if days or customer == "Silver Fern":
            runner.decide(row.id, row.digest, Decision.APPROVE)
        elif customer == "Atlas Works":
            runner.decide(row.id, row.digest, Decision.REJECT)


def main() -> None:
    Path(".local").mkdir(exist_ok=True)
    with TemporaryDirectory(dir=".local") as tmp:
        folder = Path(tmp)
        populate(folder)
        app = build(folder, folder / "ledger.sqlite", {DEMO.actor: DEMO}, LOCAL)
        uvicorn.run(
            app, host="127.0.0.1", port=8000, access_log=False, proxy_headers=False
        )


if __name__ == "__main__":
    main()
