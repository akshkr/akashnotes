# tests/test_renderer.py: Day 80's card validation and escaping tests. No key, no services.
# Run: uv run pytest tests/test_renderer.py -q
import json

import pytest

from atlas.ui.components import render_html, to_ui_event

HOSTILE = "<img src=x onerror=alert(1)>"
CARD = {"issue_id": 999, "title": HOSTILE, "state": "open", "labels": ["type:bug"],
        "url": "https://issues.orbit.example/999"}

def test_strings_are_escaped() -> None:
    page = render_html("IssueCard", CARD)
    assert "<img" not in page and "&lt;img src=x onerror=alert(1)&gt;" in page

def test_javascript_url_is_not_a_link() -> None:
    page = render_html("IssueCard", {**CARD, "url": "javascript:alert(document.cookie)"})
    assert "javascript:" not in page

def test_unknown_component_falls_back() -> None:
    assert "atlas-fallback" in render_html("ShellCommand", {"cmd": "rm -rf /"})
    assert to_ui_event("show_shell_command", "{}").type == "token"

def test_bad_types_fall_back() -> None:
    event = to_ui_event("show_issue_card", json.dumps({**CARD, "labels": "bug"}))
    assert event.type == "token" and event.data["fallback"] is True

def test_oversize_props_are_capped() -> None:
    rows = [{"issue_id": i, "title": "x" * 5000, "confidence": "low", "reason": "r"} for i in range(50)]
    props = to_ui_event("show_duplicate_candidates", json.dumps({"issue_id": 1, "candidates": rows})).data["props"]
    assert len(props["candidates"]) == 10 and len(props["candidates"][0]["title"]) == 801

def test_valid_card_renders() -> None:
    page = render_html("IssueCard", {**CARD, "title": "Reconnect storm"})
    assert '<a href="https://issues.orbit.example/999"' in page and "Reconnect storm" in page
