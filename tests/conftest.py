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


@pytest.fixture
def free_metadata():
    import httpx

    def respond(request):
        assert (
            str(request.url)
            == "https://openrouter.ai/api/v1/models/fixture/model:free/endpoints"
        )
        assert "authorization" not in request.headers
        return httpx.Response(
            200,
            json={
                "data": {
                    "id": "fixture/model:free",
                    "endpoints": [
                        {
                            "pricing": {"prompt": "0", "completion": "0"},
                            "supported_parameters": [
                                "tools",
                                "tool_choice",
                                "structured_outputs",
                                "max_tokens",
                                "parallel_tool_calls",
                            ],
                        }
                    ],
                }
            },
        )

    return respond
