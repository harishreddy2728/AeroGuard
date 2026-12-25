"""State schema for the AeroGuard AI LangGraph recovery workflow."""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


class AeroGuardState(TypedDict, total=False):
    """Shared state passed across all LangGraph recovery nodes."""

    # ==========================================
    # PASSENGER AND FLIGHT INPUT
    # ==========================================
    origin: str
    destination: str
    departure_date: str

    # Original disrupted flight information
    disrupted_airline: str
    airline: str
    disruption_type: str

    # ==========================================
    # PASSENGER PREFERENCES & CONSTRAINTS
    # ==========================================
    priority: str
    selected_priorities: list[str]
    custom_weights: dict[str, float] | None
    passenger_preferences: dict[str, Any] | None
    mct_minutes: int | None
    airport_mct: dict[str, int] | None

    # ==========================================
    # WORKFLOW EXECUTION SETTINGS
    # ==========================================
    max_search_retries: int
    retry_backoff_seconds: float
    search_attempts: int
    execution_trace: Annotated[list[dict[str, Any]], operator.add]

    # ==========================================
    # POLICY QUESTIONS
    # ==========================================
    policy_question: str
    selected_policy_questions: list[str]

    # ==========================================
    # AIRPORT INFORMATION
    # ==========================================
    origin_code: str
    destination_code: str
    origin_name: str
    destination_name: str

    # ==========================================
    # FLIGHT SEARCH RESULTS
    # ==========================================
    flight_result: dict[str, Any]
    flights: list[dict[str, Any]]

    # ==========================================
    # POLICY AGENT RESULTS
    # ==========================================
    policy_result: dict[str, Any]

    # ==========================================
    # DECISION AGENT RESULTS
    # ==========================================
    ranked_flights: list[dict[str, Any]]
    rejected_flights: list[dict[str, Any]]
    total_valid_flights: int

    # ==========================================
    # VALIDATION RESULTS
    # ==========================================
    validation_result: dict[str, Any]

    # ==========================================
    # FINAL RECOVERY REPORT
    # ==========================================
    recovery_report: dict[str, Any]

    # ==========================================
    # WORKFLOW STATUS
    # ==========================================
    success: bool
    error: str
    failed_stage: str

    # ==========================================
    # HUMAN APPROVAL CHECKPOINT
    # ==========================================
    human_approval_required: bool
    booking_authorized: bool
    approval_status: str
    approved_flight_number: str
    approval_timestamp: str
