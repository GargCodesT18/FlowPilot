"""Interactive Supabase tenant password setup. Run from a private terminal."""

import argparse
import re
import sys
import warnings
from getpass import GetPassWarning, getpass
from uuid import UUID

from flowpilot.config import is_supabase_pooler
from flowpilot.store import Postgres

ROLES = ("flowpilot_tenant_a", "flowpilot_tenant_b")


def read_passwords() -> tuple[str, str]:
    passwords = []
    for role in ROLES:
        password = getpass(f"Password for {role}: ")
        if not re.fullmatch(r"[A-Za-z0-9]{40,48}", password):
            raise SystemExit("Use 40–48 random ASCII letters and digits per password.")
        if password in passwords or password != getpass("Confirm password: "):
            raise SystemExit(
                "Passwords must be distinct and match their confirmations."
            )
        passwords.append(password)
    return passwords[0], passwords[1]


def change_passwords(host: str, ref: str, passwords: tuple[str, str]) -> None:
    admin = getpass("Project postgres database password: ")
    if not admin or admin in passwords:
        raise SystemExit("A separate administrator password is required.")
    with Postgres(host, f"postgres.{ref}", admin).connect() as db:
        db.execute("SET LOCAL search_path = pg_catalog")
        db.execute("SET LOCAL statement_timeout = '10s'")
        db.execute("SET LOCAL password_encryption = 'scram-sha-256'")
        ready = db.execute(
            """SELECT count(DISTINCT t.tenant)
               FROM flowpilot.tenant_logins t JOIN pg_roles r ON r.rolname=t.login
               WHERE session_user='postgres' AND t.login IN (%s,%s)
                 AND r.rolcanlogin AND NOT (r.rolsuper OR r.rolbypassrls OR
                     r.rolcreaterole OR r.rolcreatedb OR r.rolreplication OR r.rolinherit)
                 AND pg_has_role(r.oid,'flowpilot_worker','SET')""",
            ROLES,
        ).fetchone()
        if ready != (2,):
            raise SystemExit("Tenant role checks failed. No passwords changed.")
        # libpq builds a SCRAM verifier locally. Both changes share one transaction.
        for role, password in zip(ROLES, passwords, strict=True):
            db.pgconn.change_password(role.encode("ascii"), password.encode("ascii"))


def verify(host: str, ref: str, passwords: tuple[str, str]) -> None:
    tenants = set()
    for role, password in zip(ROLES, passwords, strict=True):
        with Postgres(host, f"{role}.{ref}", password).connect() as db:
            db.execute("SET TRANSACTION READ ONLY")
            db.execute("SET LOCAL ROLE flowpilot_worker")
            rows = db.execute(
                "SELECT session_user, current_user, login, tenant FROM flowpilot.tenant_logins"
            ).fetchall()
            if len(rows) != 1 or rows[0][:3] != (role, "flowpilot_worker", role):
                raise SystemExit("Unexpected role or tenant visibility. Check RLS.")
            tenants.add(UUID(rows[0][3]))
    if len(tenants) != 2:
        raise SystemExit("Expected distinct tenants.")
    print("Both logins verified. Each sees only its own distinct mapping.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--set", action="store_true", help="Set both passwords before verification"
    )
    args = parser.parse_args()
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise SystemExit("A private interactive terminal is required.")
    warnings.simplefilter("error", GetPassWarning)
    host = input("Shared session pooler hostname only: ").strip()
    ref = input("FlowPilot project reference: ").strip()
    if not is_supabase_pooler(host) or not re.fullmatch("[a-z0-9]{20}", ref):
        raise SystemExit(
            "Check the hostname and project reference in Supabase Connect."
        )
    try:
        passwords = read_passwords()
        if args.set:
            if input(f"Type SET to update both tenant passwords on {ref}: ") != "SET":
                raise SystemExit("Cancelled.")
            change_passwords(host, ref, passwords)
            print("Password changes committed. Starting independent login checks.")
        verify(host, ref, passwords)
    except (Exception, KeyboardInterrupt):
        raise SystemExit(
            "Setup or verification stopped. Check the pooler and credentials privately. "
            "Run without --set to verify before retrying a change."
        ) from None


if __name__ == "__main__":
    main()
