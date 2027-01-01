"""Tests for plato_cli.py — the PLATO gate HTTP client.

No live server needed: _get is stubbed for output tests, and the one
network test points at a closed localhost port and asserts the client
degrades to an error dict instead of raising.
"""
import io
import json
import sys
import contextlib

sys.path.insert(0, ".")

import plato_cli
from plato_cli import PlatoCLI

STATUS = {
    "version": "0.9.1",
    "gate_stats": {"accepted": 1234, "rejected": 5},
    "rooms": {
        "math": {"tile_count": 10, "created": "2026-01-02T03:04:05"},
        "physics": {"tile_count": 42, "created": "2026-02-02T03:04:05"},
        "empty-room": {"tile_count": 0, "created": "2026-03-02"},
    },
}


def stub(monkeypatch, payload):
    monkeypatch.setattr(PlatoCLI, "_get", lambda self, ep: payload)


def test_url_trailing_slash_normalized():
    assert PlatoCLI("http://host:1234/").url == "http://host:1234"


def test_get_unreachable_returns_error_dict():
    cli = PlatoCLI("http://127.0.0.1:9")
    d = cli._get("/status")
    assert "error" in d and isinstance(d["error"], str)


def test_status_prints_counts(monkeypatch, capsys):
    stub(monkeypatch, STATUS)
    PlatoCLI().status()
    out = capsys.readouterr().out
    assert "0.9.1" in out and "3" in out and "1,234" in out and "5" in out


def test_status_error_path(monkeypatch, capsys):
    stub(monkeypatch, {"error": "boom"})
    PlatoCLI().status()
    assert "boom" in capsys.readouterr().out


def test_rooms_sorted_desc_and_limited(monkeypatch, capsys):
    stub(monkeypatch, STATUS)
    PlatoCLI().rooms(limit=2)
    lines = capsys.readouterr().out.strip().splitlines()
    assert "physics" in lines[2] and "math" in lines[3]
    assert all("empty-room" not in ln for ln in lines)


def test_search_matches_room_names(monkeypatch, capsys):
    stub(monkeypatch, STATUS)
    PlatoCLI().search("phys")
    assert "physics: 42 tiles" in capsys.readouterr().out


def test_search_room_filter_and_no_match(monkeypatch, capsys):
    stub(monkeypatch, STATUS)
    PlatoCLI().search("math", room="physics")
    assert "No rooms matching" in capsys.readouterr().out
    PlatoCLI().search("phy", room="physics")
    assert "physics: 42 tiles" in capsys.readouterr().out


def test_deadband_states(monkeypatch, capsys):
    stub(monkeypatch, STATUS)
    cli = PlatoCLI()
    cli.deadband("physics")
    assert "Above deadband" in capsys.readouterr().out
    cli.deadband("empty-room")
    assert "Below deadband" in capsys.readouterr().out
    cli.deadband("nope")
    assert "not found" in capsys.readouterr().out


class FakeResp:
    def __init__(self, obj):
        self._b = json.dumps(obj).encode()

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_submit_success(monkeypatch, capsys):
    sent = {}

    def fake_urlopen(req, timeout=None):
        sent["url"] = req.full_url
        sent["payload"] = json.loads(req.data.decode())
        return FakeResp({"status": "accepted"})

    monkeypatch.setattr(plato_cli.urllib.request, "urlopen", fake_urlopen)
    PlatoCLI("http://x:1").submit("q?", "a!", "agent-1", "math")
    assert sent["url"] == "http://x:1/submit"
    assert sent["payload"] == {"question": "q?", "answer": "a!", "agent": "agent-1", "room": "math"}
    assert "accepted" in capsys.readouterr().out


def test_submit_network_error_does_not_raise(monkeypatch, capsys):
    def boom(req, timeout=None):
        raise OSError("down")

    monkeypatch.setattr(plato_cli.urllib.request, "urlopen", boom)
    PlatoCLI("http://x:1").submit("q", "a", "ag", "r")
    assert "down" in capsys.readouterr().out


def test_main_dispatch_status(monkeypatch, capsys):
    stub(monkeypatch, STATUS)
    monkeypatch.setattr(sys, "argv", ["plato", "status"])
    plato_cli.main()
    assert "PLATO Gate" in capsys.readouterr().out
