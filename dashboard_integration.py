"""Bridge between the Streamlit dashboard and the AeroGuard LangGraph workflow."""

from __future__ import annotations

from typing import Any

from graph.workflow import build_workflow


def execute_recovery(
    origin: str,
    destination: str,
    departure_date: Any,
    priority: str | list[str] | None = None,
    policy_question: str | list[str] | None = None,
    selected_priorities: list[str] | None = None,
    selected_policy_questions: list[str] | None = None,
    disrupted_airline: str | None = None,
    disruption_type: str | None = None,
    mct_minutes: int | None = None,
    custom_weights: dict[str, float] | None = None,
    passenger_preferences: dict[str, Any] | None = None,
    max_search_retries: int = 2,
) -> dict[str, Any]:
    """Execute the AeroGuard LangGraph workflow and return the final state."""
    workflow = build_workflow()

    if selected_priorities is None:
        if isinstance(priority, list):
            selected_priorities = priority
        elif priority:
            selected_priorities = [priority]
        else:
            selected_priorities = ["Balanced Option"]

    if not selected_priorities:
        selected_priorities = ["Balanced Option"]

    if selected_policy_questions is None:
        if isinstance(policy_question, list):
            selected_policy_questions = policy_question
        elif policy_question:
            selected_policy_questions = [policy_question]
        else:
            selected_policy_questions = []

    if not selected_policy_questions:
        selected_policy_questions = [
            "What rebooking or refund options may apply after this disruption?"
        ]

    initial_state: dict[str, Any] = {
        "origin": origin,
        "destination": destination,
        "departure_date": str(departure_date),
        "priority": selected_priorities[0],
        "selected_priorities": selected_priorities,
        "policy_question": selected_policy_questions[0] if selected_policy_questions else "",
        "selected_policy_questions": selected_policy_questions,
        "disrupted_airline": disrupted_airline or "",
        "disruption_type": disruption_type or "",
        "mct_minutes": mct_minutes,
        "custom_weights": custom_weights,
        "passenger_preferences": passenger_preferences,
        "max_search_retries": max_search_retries,
        "execution_trace": [],
        "approval_status": "pending",
        "human_approval_required": True,
        "booking_authorized": False,
    }

    return workflow.invoke(initial_state)
