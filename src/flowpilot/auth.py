"""Short server-side sessions. Only an opaque handle leaves this process."""

import re
import time
from collections import deque
from dataclasses import dataclass
from secrets import token_urlsafe
from threading import Lock
from uuid import UUID

import httpx
import jwt
from fastapi import HTTPException

from .store import Owner


@dataclass(frozen=True, repr=False)
class SupabaseAuth:
    project: str
    publishable: str
    transport: httpx.MockTransport | None = None

    def __post_init__(self) -> None:
        if not re.fullmatch(
            "[a-z0-9]{20}", self.project
        ) or not self.publishable.startswith("sb_publishable_"):
            raise ValueError("Invalid auth configuration")

    def authenticate(self, email: str, password: str) -> tuple[UUID, float]:
        issuer = f"https://{self.project}.supabase.co/auth/v1"
        try:
            with httpx.Client(
                timeout=6, trust_env=False, transport=self.transport
            ) as client:
                response = client.post(
                    issuer + "/token?grant_type=password",
                    headers={"apikey": self.publishable},
                    json={"email": email, "password": password},
                )
                if response.status_code in (400, 401, 403, 422):
                    raise HTTPException(401)
                token = response.raise_for_status().json()["access_token"]
                keys = (
                    client.get(issuer + "/.well-known/jwks.json")
                    .raise_for_status()
                    .json()
                )
                key_id = jwt.get_unverified_header(token)["kid"]
                key = jwt.PyJWKSet.from_dict(keys)[key_id]
                claims = jwt.decode(
                    token,
                    key,
                    algorithms=["ES256"],
                    issuer=issuer,
                    audience="authenticated",
                    options={
                        "require": ["exp", "iat", "sub", "session_id"],
                        "strict_aud": True,
                    },
                )
                if (
                    key.algorithm_name != "ES256"
                    or claims["role"] != "authenticated"
                    or claims.get("is_anonymous") is not False
                ):
                    raise HTTPException(401)
                UUID(claims["session_id"])
                return UUID(claims["sub"]), float(claims["exp"])
        except httpx.HTTPError:
            raise HTTPException(503) from None
        except (
            jwt.PyJWTError,
            KeyError,
            TypeError,
            ValueError,
            AttributeError,
            OverflowError,
        ):
            raise HTTPException(401) from None


@dataclass(frozen=True)
class Session:
    actor: UUID
    tenant: UUID
    started: float
    until: float


class Sessions:
    def __init__(self, members: dict[UUID, Owner]):
        self.members = members
        self.active: dict[str, Session] = {}
        self.events: dict[Owner, deque[tuple[str, float]]] = {}
        self.lock = Lock()

    def issue(self, actor: UUID, expiry: float) -> str:
        now = time.time()
        if actor not in self.members or expiry <= now:
            raise HTTPException(403)
        with self.lock:
            self.active = {k: s for k, s in self.active.items() if s.until > now}
            if len(self.active) >= 1000:
                raise HTTPException(429)
            handle = token_urlsafe(32)
            self.active[handle] = Session(
                actor, self.members[actor].tenant, now, min(expiry, now + 900)
            )
            self.events.setdefault(self.members[actor], deque(maxlen=20)).appendleft(
                ("Signed in", now)
            )
            return handle

    def activity(self, member: Owner) -> list[tuple[str, float]]:
        with self.lock:
            return list(self.events.get(member, ()))

    def resolve(self, handle: str) -> tuple[Owner, Session]:
        with self.lock:
            session = self.active.get(handle)
            if not session or time.time() >= session.until:
                self.active.pop(handle, None)
                raise HTTPException(401)
            owner = self.members.get(session.actor)
            if (
                not owner
                or owner.actor != session.actor
                or owner.tenant != session.tenant
            ):
                self.active.pop(handle, None)
                raise HTTPException(403)
            return owner, session

    def revoke(self, handle: str) -> None:
        with self.lock:
            session = self.active.pop(handle, None)
            if session:
                self.events[Owner(session.tenant, session.actor)].appendleft(
                    ("Session closed", time.time())
                )
