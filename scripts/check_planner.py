"""One explicitly approved synthetic tool proposal. No ledger or payment access."""

import logging
import sys
import warnings
from getpass import GetPassWarning, getpass

from flowpilot.planner import EXAMPLE, free_router, interpret


def main() -> None:
    warnings.simplefilter("error", GetPassWarning)
    if (
        not sys.stdin.isatty()
        or input("Type ONE FREE CALL to authorize: ") != "ONE FREE CALL"
    ):
        raise SystemExit("Cancelled")
    logger = logging.getLogger("flowpilot.planner")
    logger.propagate = False
    logger.setLevel(logging.INFO)
    logger.addHandler(logging.StreamHandler())
    try:
        provider = free_router(getpass("OpenRouter key: "), "auto")
        proposal = interpret(EXAMPLE, provider)
    except Exception:
        raise SystemExit("No verified proposal. Stop without retrying.") from None
    print("Validated one invoice tool call. USD", proposal.total, "No execution.")


if __name__ == "__main__":
    main()
