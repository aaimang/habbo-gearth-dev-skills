"""The entry point always ends the process, even with g-python's threads still alive."""

from __future__ import annotations

import pytest

from __PKG__ import __main__ as entry


class Exited(Exception):
    """Raised by the fake ``os._exit`` so the test process keeps running."""


def test_exit_now_flushes_logs_and_hard_exits(monkeypatch):
    calls = []
    monkeypatch.setattr(entry.logging, "shutdown", lambda: calls.append("shutdown"))

    def fake_exit(code):
        calls.append(("exit", code))
        raise Exited

    monkeypatch.setattr(entry.os, "_exit", fake_exit)
    with pytest.raises(Exited):
        entry.exit_now(3)
    assert calls == ["shutdown", ("exit", 3)]


def test_run_passes_mains_code_to_exit_now(monkeypatch):
    codes = []
    monkeypatch.setattr(entry, "main", lambda: 1)
    monkeypatch.setattr(entry, "exit_now", codes.append)
    entry.run()
    assert codes == [1]
