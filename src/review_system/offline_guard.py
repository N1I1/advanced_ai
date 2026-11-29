"""Deny outbound Python socket/HTTP operations in all threads during an offline command."""

import sys
from contextlib import contextmanager

_guards = {}


def _deny(event, args):
    if _guards and event in {
        "socket.connect",
        "socket.sendto",
        "socket.getaddrinfo",
        "urllib.Request",
        "model.request",
    }:
        for counter in tuple(_guards.values()):
            counter["blocked"] += 1
        raise RuntimeError(f"Offline execution forbids {event}")


sys.addaudithook(_deny)


@contextmanager
def no_network():
    counter = {"blocked": 0}
    _guards[id(counter)] = counter
    try:
        yield counter
    finally:
        del _guards[id(counter)]


def check_model_access(cfg):
    _deny("model.request", ())
    if cfg["api"].get("offline"):
        raise RuntimeError("Model requests are disabled in offline mode")
