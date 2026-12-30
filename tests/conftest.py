"""Offline suite. No external HTTP sockets or native libpq connections."""

import socket
from contextvars import ContextVar

import psycopg
import pytest


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Unexpected network access")

    # Windows implements asyncio's internal socketpair using loopback TCP.
    pairing = ContextVar("pairing", default=False)
    pair, connect = socket.socketpair, socket.socket.connect

    def local_pair(*args, **kwargs):
        token = pairing.set(True)
        try:
            return pair(*args, **kwargs)
        finally:
            pairing.reset(token)

    def guarded(sock, address):
        if pairing.get() and address[0] in {"127.0.0.1", "::1"}:
            return connect(sock, address)
        forbidden()

    monkeypatch.setattr(socket, "socketpair", local_pair)
    monkeypatch.setattr(socket.socket, "connect", guarded)
    monkeypatch.setattr(psycopg, "connect", forbidden)
