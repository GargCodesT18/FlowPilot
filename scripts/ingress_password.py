"""First-time activation for the development PayPal receiver. Read-only by default."""

import argparse
import logging
import re
import sys
import warnings
from getpass import GetPassWarning, getpass

from flowpilot.config import is_supabase_pooler
from flowpilot.store import Postgres

PROJECT = "ryyrxqeitjypablxtuzo"
ROLE = "flowpilot_ingress"
CHECK = """
SELECT rolcanlogin,
    NOT (rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR
         rolreplication OR rolinherit)
    AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member=r.oid)
    AND has_table_privilege(r.oid,'flowpilot_hooks.route','SELECT')
    AND has_any_column_privilege(r.oid,'flowpilot_hooks.receipts','INSERT')
    AND (SELECT count(*) FROM pg_class
         WHERE oid IN ('flowpilot_hooks.route'::regclass,'flowpilot_hooks.receipts'::regclass)
           AND relrowsecurity AND relforcerowsecurity)=2
    AND NOT EXISTS (
        SELECT FROM pg_class c JOIN pg_namespace n ON c.relnamespace=n.oid
        WHERE c.relkind IN ('r','p','v','m','f')
          AND n.nspname IN ('public','auth','storage','flowpilot','paypilot','flowpilot_hooks')
          AND has_schema_privilege(r.oid,n.oid,'USAGE')
          AND (has_table_privilege(r.oid,c.oid,'DELETE,TRUNCATE,TRIGGER')
            OR has_any_column_privilege(r.oid,c.oid,'UPDATE,REFERENCES')
            OR (c.oid <> 'flowpilot_hooks.route'::regclass
                AND has_any_column_privilege(r.oid,c.oid,'SELECT'))
            OR (c.oid <> 'flowpilot_hooks.receipts'::regclass
                AND has_any_column_privilege(r.oid,c.oid,'INSERT')))
    ) AS safe
FROM pg_roles r WHERE rolname='flowpilot_ingress'
"""


def activate(host: str, password: str, admin: str) -> None:
    if not admin or admin == password or not is_supabase_pooler(host):
        raise SystemExit("Use a separate administrator password and shared pooler.")
    with Postgres(host, f"postgres.{PROJECT}", admin).connect() as db:
        db.execute("SET LOCAL search_path = pg_catalog")
        db.execute("SET LOCAL statement_timeout = '10s'")
        if db.execute("SELECT session_user").fetchone() != ("postgres",):
            raise SystemExit("Unexpected administrator identity.")
        if db.execute(CHECK).fetchone() != (False, True):
            raise SystemExit("Role already enabled or unsafe. No changes requested.")
        db.execute("SET LOCAL password_encryption = 'scram-sha-256'")
        db.pgconn.change_password(ROLE.encode(), password.encode("ascii"))
        db.execute("ALTER ROLE flowpilot_ingress LOGIN CONNECTION LIMIT 4")
        if db.execute(CHECK).fetchone() != (True, True):
            raise SystemExit("Role check failed. Rolling back.")


def verify(host: str, password: str) -> None:
    with Postgres(host, f"{ROLE}.{PROJECT}", password).connect() as db:
        db.execute("SET TRANSACTION READ ONLY")
        db.execute("SET LOCAL search_path = pg_catalog")
        db.execute("SET LOCAL statement_timeout = '10s'")
        if db.execute(CHECK).fetchone() != (True, True) or db.execute(
            "SELECT session_user,current_user,count(*) FROM flowpilot_hooks.route"
        ).fetchone() != (ROLE, ROLE, 1):
            raise SystemExit(
                "Login scope check failed. Leave the receiver unconfigured."
            )
    print("Restricted login and single route verified.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--enable", action="store_true")
    args = parser.parse_args()
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise SystemExit("A private interactive terminal is required.")
    warnings.simplefilter("error", GetPassWarning)
    logging.disable(logging.CRITICAL)
    try:
        host = input(f"Shared session pooler hostname for {PROJECT}: ").strip()
        if not is_supabase_pooler(host):
            raise SystemExit("Use only the shared pooler hostname.")
        password = getpass("Dedicated ingress password: ")
        if not re.fullmatch("[A-Za-z0-9]{40,48}", password):
            raise SystemExit("Use 40-48 fresh random ASCII letters and digits.")
        if args.enable:
            if password != getpass("Confirm ingress password: "):
                raise SystemExit("Passwords differ.")
            admin = getpass("Existing project database password for postgres: ")
            if input(f"Type ENABLE to activate {ROLE} on {PROJECT}: ") != "ENABLE":
                raise SystemExit("Cancelled.")
            activate(host, password, admin)
            print("Activation committed. Checking independent login.")
        verify(host, password)
    except (Exception, KeyboardInterrupt):
        raise SystemExit(
            "Setup or login check stopped. Verify privately without --enable before retrying."
        ) from None


if __name__ == "__main__":
    main()
