"""LangGraph workflow builder for AeroGuard AI."""

from __future__ import annotations

import logging
from typing import Any

from langgraph.graph import END, START, StateGraph

from graph.edges import (
    route_after_airport,
    route_after_decision,
    route_after_flight_search,
    route_after_validation,
)
from graph.nodes import (
    airport_node,
    decision_node,
    flight_search_node,
    policy_retrieval_node,
    report_node,
    validation_node,
)
from graph.state import AeroGuardState

logger = logging.getLogger(__name__)


def build_workflow(checkpointer: Any = None):
    """Compile and return the AeroGuard AI multi-agent LangGraph application."""
    logger.info("Building AeroGuard AI multi-agent workflow...")

    workflow = StateGraph(AeroGuardState)

    workflow.add_node("airport", airport_node)
    workflow.add_node("flight_search", flight_search_node)
    workflow.add_node("policy", policy_retrieval_node)
    workflow.add_node("decision", decision_node)
    workflow.add_node("validation", validation_node)
    workflow.add_node("report", report_node)

    workflow.add_edge(START, "airport")

    workflow.add_conditional_edges(
        "airport",
        route_after_airport,
        {"continue": "flight_search", "end": END},
    )

    workflow.add_conditional_edges(
        "flight_search",
        route_after_flight_search,
        {"continue": "policy", "end": END},
    )

    workflow.add_edge("policy", "decision")

    workflow.add_conditional_edges(
        "decision",
        route_after_decision,
        {"continue": "validation", "end": END},
    )

    workflow.add_conditional_edges(
        "validation",
        route_after_validation,
        {"continue": "report", "end": END},
    )

    workflow.add_edge("report", END)

    app = workflow.compile(checkpointer=checkpointer)
    logger.info("AeroGuard AI workflow compiled successfully.")
    return app
