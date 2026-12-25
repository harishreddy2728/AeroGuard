"""Conditional routing edges for the AeroGuard AI LangGraph workflow."""

from __future__ import annotations

from typing import Any


def route_after_airport(state: dict[str, Any]) -> str:
    """Stop workflow if airport identification failed."""
    return "continue" if state.get("success", False) else "end"


def route_after_flight_search(state: dict[str, Any]) -> str:
    """Stop workflow if alternative flight search failed or returned no options."""
    return "continue" if state.get("success", False) else "end"


def route_after_decision(state: dict[str, Any]) -> str:
    """Stop workflow if flight ranking could not produce valid ranked options."""
    return "continue" if state.get("success", False) else "end"


def route_after_validation(state: dict[str, Any]) -> str:
    """Stop workflow with failure summary if validation found fatal errors."""
    validation_result = state.get("validation_result") or {}
    if not state.get("success", False) or not validation_result.get("valid", False):
        return "end"
    return "continue"
