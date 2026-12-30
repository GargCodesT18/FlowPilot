"""Opt-in server configuration. Never populate the process-wide environment."""

import os
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values

_OAUTH = ("PAYPAL_MODE", "PAYPAL_CLIENT_ID", "PAYPAL_CLIENT_SECRET")
_FIELDS = {
    "oauth": _OAUTH,
    "paypal": (
        *_OAUTH,
        "PAYPAL_SANDBOX_MERCHANT",
        "PAYPAL_SANDBOX_RECIPIENT",
    ),
    "postgres": (
        "FLOWPILOT_DB_HOST",
        "FLOWPILOT_DB_USER",
        "FLOWPILOT_DB_PASSWORD",
        "FLOWPILOT_DB_CA",
    ),
}


class ConfigurationError(ValueError):
    """Messages contain field names only."""


def is_supabase_pooler(host: str) -> bool:
    """Match exactly one DNS label beneath the shared pooler domain."""
    return (
        re.fullmatch(
            r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.pooler\.supabase\.com",
            host,
            re.ASCII | re.IGNORECASE,
        )
        is not None
    )


def valid_contact(address: str) -> bool:
    return (
        len(address) <= 254
        and ".." not in address
        and re.fullmatch(r"[A-Za-z0-9_+.-]+@[A-Za-z0-9.-]+[.][A-Za-z]{2,}", address)
        is not None
    )


def _load(names: tuple[str, ...], *, local: bool) -> dict[str, str]:
    source: Mapping[str, str | None]
    if local:
        # Avoid interpolation and automatic parent directory discovery.
        try:
            source = dotenv_values(
                Path(__file__).resolve().parents[2] / ".env", interpolate=False
            )
        except (OSError, UnicodeError):
            raise ConfigurationError(", ".join(names)) from None
    else:
        source = os.environ
    return {name: source.get(name) or "" for name in names}


def settings(
    service: Literal["paypal", "postgres", "oauth"], *, local: bool = False
) -> dict[str, str]:
    names = _FIELDS[service]
    selected = _load(names, local=local)
    invalid = {
        key
        for key, value in selected.items()
        if not value.strip()
        or value != value.strip()
        or not value.isprintable()
        or "${" in value
    }
    if service in {"paypal", "oauth"} and selected["PAYPAL_MODE"] != "sandbox":
        invalid.add("PAYPAL_MODE")
    if service == "paypal":
        for key in names[-2:]:
            if not valid_contact(selected[key]):
                invalid.add(key)
        if selected[names[-1]].lower() == selected[names[-2]].lower():
            invalid.update(names[-2:])
    elif service == "postgres":
        if not re.fullmatch(r"[A-Za-z0-9.-]+", selected["FLOWPILOT_DB_HOST"]):
            invalid.add("FLOWPILOT_DB_HOST")
        if selected["FLOWPILOT_DB_USER"].lower().split(".")[0] in {
            "postgres",
            "supabase_admin",
            "service_role",
        }:
            invalid.add("FLOWPILOT_DB_USER")
        ca = selected["FLOWPILOT_DB_CA"]
        if ca == "" and is_supabase_pooler(selected["FLOWPILOT_DB_HOST"]):
            invalid.discard("FLOWPILOT_DB_CA")
        elif "FLOWPILOT_DB_CA" not in invalid and not Path(ca).is_file():
            invalid.add("FLOWPILOT_DB_CA")
    if invalid:
        raise ConfigurationError(", ".join(sorted(invalid)))
    return selected
