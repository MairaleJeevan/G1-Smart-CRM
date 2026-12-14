"""Guards for every evaluation test: no network, no real Anthropic client, no settings.

Loopback connections stay allowed because the asyncio event loop on Windows uses a local
socket pair internally. Any other connection, DNS lookup, real SDK client or ``Settings``
(which could read an ``.env`` file) fails the test.
"""

import socket
from collections.abc import Iterator
from typing import Any

import anthropic
import pytest

from g1crm.shared.settings import Settings

LOOPBACK = {"127.0.0.1", "::1", "localhost"}


class Blocked(AssertionError):
    pass


def install_guards(mp: pytest.MonkeyPatch, attempts: list[str]) -> None:
    connect = socket.socket.connect
    connect_ex = socket.socket.connect_ex
    getaddrinfo = socket.getaddrinfo

    def host_of(address: Any) -> str:
        return str(address[0]) if isinstance(address, tuple) else str(address)

    def guarded_connect(self: socket.socket, address: Any) -> None:
        if host_of(address) not in LOOPBACK:
            attempts.append(f"connect {host_of(address)}")
            raise Blocked(f"network access attempted: {host_of(address)}")
        connect(self, address)

    def guarded_connect_ex(self: socket.socket, address: Any) -> int:
        if host_of(address) not in LOOPBACK:
            attempts.append(f"connect_ex {host_of(address)}")
            raise Blocked(f"network access attempted: {host_of(address)}")
        return connect_ex(self, address)

    def guarded_getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
        if host is not None and str(host) not in LOOPBACK:
            attempts.append(f"dns {host}")
            raise Blocked(f"DNS lookup attempted: {host}")
        return getaddrinfo(host, *args, **kwargs)

    def refuse(name: str) -> Any:
        def _refuse(*_: Any, **__: Any) -> None:
            attempts.append(name)
            raise Blocked(f"{name} must not be constructed in the evaluation")

        return _refuse

    mp.setattr(socket.socket, "connect", guarded_connect)
    mp.setattr(socket.socket, "connect_ex", guarded_connect_ex)
    mp.setattr(socket, "getaddrinfo", guarded_getaddrinfo)
    mp.setattr(anthropic.Anthropic, "__init__", refuse("anthropic.Anthropic"))
    mp.setattr(anthropic.AsyncAnthropic, "__init__", refuse("anthropic.AsyncAnthropic"))
    mp.setattr(Settings, "__init__", refuse("Settings"))


@pytest.fixture(autouse=True)
def network_guard(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    attempts: list[str] = []
    install_guards(monkeypatch, attempts)
    yield attempts
    assert not attempts, attempts
