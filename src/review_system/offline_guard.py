"""Fail closed on outbound networking inside an offline command."""

import sys
from contextlib import contextmanager
from contextvars import ContextVar

_active = ContextVar("offline_network_guard", default=None)


def _deny(event, args):
    counter = _active.get()
    if counter is not None and event in {
        "socket.connect",
        "socket.sendto",
        "socket.getaddrinfo",
        "urllib.Request",
    }:
        counter["blocked"] += 1
        raise RuntimeError(f"Offline execution forbids {event}")


sys.addaudithook(_deny)


@contextmanager
def no_network():
    counter = {"blocked": 0}
    token = _active.set(counter)
    try:
        yield counter
    finally:
        _active.reset(token)


def check_model_access(cfg):
    if cfg["api"].get("offline") or _active.get() is not None:
        raise RuntimeError("Model requests are disabled in offline mode")
