import html
import json
import math
import os
import time
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import streamlit as st
import streamlit.components.v1 as components

from agents.chat_agent import RecoveryChatAgent
from agents.flight_agent import search_flights
from auth.auth_manager import AuthManager, PermissionErrorRBAC
from dashboard_integration import execute_recovery
from database.approval_manager import ApprovalManager
from database.db import get_db_path
from database.passenger_memory import PassengerMemoryStore
from providers.registry import ProviderRegistry
from tools.email_tool import EmailNotificationService
from ui.animations import render_route_radar, render_takeoff_animation
from ui.cinematic_login import (
    render_login_and_cinematic_experience,
    render_post_login_transition,
    render_real_flight_gallery,
)
from ui.command_center import render_operations_command_center
from ui.maps import get_airport_info, render_geographic_map
from ui.portals import (
    render_admin_portal_page,
    render_airports_page,
    render_first_login_airport_selector,
    render_flight_monitoring_page,
    render_global_flights_page,
    render_settings_page,
)
from ui.theme import (
    inject_design_system,
    render_top_navigation,
    render_top_operational_bar,
    status_pill,
)
from utils.ranking import format_duration_minutes
from utils.report_generator import (
    compute_recovery_analytics,
    generate_case_json,
    generate_case_markdown,
    generate_cases_csv,
)


@st.cache_resource
def _get_auth_manager(db_path: str) -> AuthManager:
    """Return shared SQLite-backed RBAC authentication manager."""
    return AuthManager(db_path=db_path)


@st.cache_resource
def _get_provider_registry() -> ProviderRegistry:
    """Return shared multi-provider flight surveillance & weather registry."""
    return ProviderRegistry()


@st.cache_resource
def _get_memory_store(db_path: str) -> PassengerMemoryStore:
    """Return shared SQLite-backed passenger preference memory store."""
    return PassengerMemoryStore(db_path=db_path)


@st.cache_resource
def _get_chat_agent() -> RecoveryChatAgent:
    """Return shared grounded recovery chat assistant."""
    return RecoveryChatAgent()


@st.cache_resource
def _get_approval_manager(db_path: str) -> ApprovalManager:
    """Return shared SQLite-backed approval safeguard manager."""
    return ApprovalManager(db_path=db_path)


def _get_email_service() -> EmailNotificationService:
    """Create configurable SMTP email notification service from environment."""
    return EmailNotificationService()

# ==========================================
# AEROGUARD AI - FLIGHT RECOVERY COMMAND CENTER
# ==========================================

st.set_page_config(
    page_title="AeroGuard AI · Airport Operations & Recovery Platform",
    page_icon="✈️",
    layout="wide",
    initial_sidebar_state="collapsed",
)


def _load_env() -> None:
    """Load environment variables via python-dotenv or local .env parser."""
    try:
        from dotenv import load_dotenv

        load_dotenv()
        return
    except ImportError:
        pass

    env_path = Path(__file__).resolve().parent / ".env"
    if env_path.is_file():
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val


_load_env()
APP_PASSWORD = os.getenv("AEROGUARD_PASSWORD", "").strip()


# ==========================================
# SESSION STATE
# ==========================================

STATE_DEFAULTS = {
    "authenticated": False,
    "auth_user": None,
    "ui_prefs": None,
    "post_login_cinematic": False,
    "post_login_short": False,
    "takeoff": False,
    "cases": [],
    "page": "Dashboard",
    "mct_minutes": 75,
    "custom_weights": None,
    "last_created_case_id": None,
    "chat_histories": {},
}

for _k, _v in STATE_DEFAULTS.items():
    if _k not in st.session_state:
        st.session_state[_k] = _v


# ==========================================
# ADAPTIVE AIRPORT GLASS DESIGN SYSTEM
# ==========================================

_active_prefs = st.session_state.get("ui_prefs") or {}
inject_design_system(
    theme=_active_prefs.get("theme", "light"),
    reduced_motion=bool(_active_prefs.get("reduced_motion", False)),
)


# ==========================================
# AIRPORT KNOWLEDGE, WEATHER & MULTI-AGENT ENGINE
# ==========================================


@dataclass(frozen=True)
class Airport:
    code: str
    city: str
    country: str
    region: str
    lat: float
    lon: float
    is_hub: bool = False
    wx_status: str = "CAVOK"
    metar: str = "27010KT 10SM FEW040"
    delay_risk: str = "LOW"


AIRPORTS: dict[str, Airport] = {
    "JFK": Airport("JFK", "New York", "USA", "US", 40.6413, -73.7781, True, "GUSTY", "29018G26KT 10SM SCT045", "MODERATE"),
    "EWR": Airport("EWR", "Newark", "USA", "US", 40.6895, -74.1745, True, "LOW CEILING", "26014KT 6SM BKN018", "MODERATE"),
    "ORD": Airport("ORD", "Chicago", "USA", "US", 41.9742, -87.9073, True, "CROSSWIND", "31021G30KT 8SM SCT032", "HIGH"),
    "ATL": Airport("ATL", "Atlanta", "USA", "US", 33.6407, -84.4277, True, "CLEAR", "21009KT 10SM FEW055", "LOW"),
    "LAX": Airport("LAX", "Los Angeles", "USA", "US", 33.9416, -118.4085, True, "CLEAR", "25011KT 10SM SKC", "LOW"),
    "SFO": Airport("SFO", "San Francisco", "USA", "US", 37.6213, -122.3790, True, "MARINE FOG", "28014KT 3SM BR OVC009", "MODERATE"),
    "LHR": Airport("LHR", "London", "UK", "UK", 51.4700, -0.4543, True, "LIGHT RAIN", "24015KT 7SM -RA BKN022", "MODERATE"),
    "CDG": Airport("CDG", "Paris", "France", "EU", 49.0097, 2.5479, True, "CLEAR", "22008KT 10SM FEW042", "LOW"),
    "FRA": Airport("FRA", "Frankfurt", "Germany", "EU", 50.0379, 8.5622, True, "CLEAR", "25011KT 10SM SCT048", "LOW"),
    "AMS": Airport("AMS", "Amsterdam", "Netherlands", "EU", 52.3105, 4.7683, True, "CROSSWIND", "27022G31KT 9SM SCT028", "HIGH"),
    "MAD": Airport("MAD", "Madrid", "Spain", "EU", 40.4983, -3.5676, True, "CAVOK", "19007KT CAVOK", "LOW"),
    "DXB": Airport("DXB", "Dubai", "UAE", "ME", 25.2532, 55.3657, True, "CAVOK", "32012KT CAVOK", "LOW"),
    "DOH": Airport("DOH", "Doha", "Qatar", "ME", 25.2731, 51.6081, True, "CLEAR", "33010KT 10SM SKC", "LOW"),
    "SIN": Airport("SIN", "Singapore", "Singapore", "APAC", 1.3644, 103.9915, True, "VCTS", "18012KT 8SM VCTS SCT020CB", "MODERATE"),
    "HND": Airport("HND", "Tokyo", "Japan", "APAC", 35.5494, 139.7798, True, "CLEAR", "04011KT 10SM FEW035", "LOW"),
    "DEL": Airport("DEL", "Delhi", "India", "APAC", 28.5562, 77.1000, True, "HAZE", "29006KT 4SM HZ", "MODERATE"),
    "BOM": Airport("BOM", "Mumbai", "India", "APAC", 19.0896, 72.8656, True, "CLEAR", "27010KT 8SM SCT028", "LOW"),
    "SYD": Airport("SYD", "Sydney", "Australia", "APAC", -33.9399, 151.1753, True, "CLEAR", "16013KT 10SM FEW045", "LOW"),
    "YYZ": Airport("YYZ", "Toronto", "Canada", "OTHER", 43.6777, -79.6248, True, "CLEAR", "28012KT 10SM SCT040", "LOW"),
}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> int:
    """Compute great-circle distance in kilometers."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return max(250, int(round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)))))


def _format_flight_duration(minutes: Any) -> str:
    """Convert a duration in minutes to a compact display string."""
    formatted = format_duration_minutes(minutes)
    return "Duration unavailable" if formatted == "Unavailable" else formatted


def _normalise_workflow_flight(flight: dict[str, Any], validation_result: Any) -> dict[str, Any]:
    """Adapt a LangGraph flight result to the dashboard's display schema."""
    flight = dict(flight or {})
    number = str(flight.get("flight_number") or flight.get("flight_code") or "Flight unavailable")
    airline = str(flight.get("airline") or "Airline unavailable")
    price = flight.get("price")
    duration = flight.get("duration")
    stops = flight.get("stops", 0)

    try:
        price = float(price)
    except (TypeError, ValueError):
        price = None
    try:
        duration = int(float(duration))
    except (TypeError, ValueError):
        duration = None
    try:
        stops = int(float(stops))
    except (TypeError, ValueError):
        stops = 0

    score = flight.get("score")
    try:
        score = round(float(score), 1)
    except (TypeError, ValueError):
        score = None

    breakdown = flight.get("score_breakdown") or {}
    # Preserve the actual DecisionAgent factor keys instead of inventing legacy labels.
    price_score = breakdown.get("price")
    duration_score = breakdown.get("duration", breakdown.get("speed"))
    stops_score = breakdown.get("stops", breakdown.get("layovers"))
    arrival_score = breakdown.get("arrival")

    normalised_breakdown: dict[str, Any] = {
        "price": price_score,
        "duration": duration_score,
        "stops": stops_score,
        "arrival": arrival_score,
    }
    for extra_key in ("waiting_time", "preferences", "policy"):
        if extra_key in breakdown:
            normalised_breakdown[extra_key] = breakdown[extra_key]

    validation_notes = [
        "Automated validation output is available in the Validation Report.",
        "Live inventory, fare rules and airline rebooking eligibility must be confirmed with the carrier."
    ]
    validation_status = "REVIEW REQUIRED"

    # Preserve any explicit per-flight validation information if the agent provides it.
    if isinstance(validation_result, dict):
        candidate_lists = [
            validation_result.get("validated_flights"),
            validation_result.get("results"),
            validation_result.get("recommendations"),
            validation_result.get("flights"),
        ]
        candidates = next((items for items in candidate_lists if isinstance(items, list)), [])
        for idx, candidate in enumerate(candidates):
            if not isinstance(candidate, dict):
                continue
            candidate_number = str(candidate.get("flight_number") or candidate.get("flight_code") or "")
            same_flight = bool(candidate_number and candidate_number == number)
            same_rank = (
                not candidate_number
                and candidate.get("rank") is not None
                and candidate.get("rank") == flight.get("rank")
            )
            if same_flight or same_rank:
                validation_status = str(candidate.get("validation_status") or candidate.get("status") or validation_status).upper()
                notes = candidate.get("validation_notes") or candidate.get("issues")
                if isinstance(notes, list) and notes:
                    validation_notes = [str(item) for item in notes]
                break

    route = f"{flight.get('departure', 'Origin')} → {flight.get('arrival', 'Destination')}"
    hub_code = flight.get("hub_code")
    layover_min = flight.get("waiting_time", flight.get("layover_min"))
    if stops == 0:
        hub_wx = "Nonstop itinerary"
    elif hub_code and layover_min is not None:
        hub_wx = f"Layover via {hub_code} ({int(float(layover_min))} min total wait)"
    elif layover_min is not None:
        hub_wx = f"Connecting itinerary ({int(float(layover_min))} min total wait)"
    else:
        hub_wx = "Connection / weather details not supplied by flight search"

    return {
        **flight,
        "option_id": f"AG-{flight.get('rank', 'X')}-{number}",
        "airline": airline,
        "flight_code": number,
        "aircraft": None,
        "route": route,
        "hub_code": hub_code,
        "hub_wx": hub_wx,
        "stops": stops,
        "layover_min": layover_min,
        "duration_min": duration,
        "duration_label": _format_flight_duration(duration) if duration is not None else "Unavailable",
        "price_inr": price,
        "score": score,
        "score_breakdown": normalised_breakdown,
        "validation_status": validation_status,
        "validation_notes": validation_notes,
        "seats_left": None,
        "gate": None,
        "on_time_pct": None,
        "rebook_eligible": None,
    }


def run_recovery_pipeline(
    passenger: str,
    email: str,
    pnr: str,
    source: str,
    destination: str,
    flight_number: str,
    travel_date: str,
    disruption: str,
    priority: str | list[str],
    notes: str = "",
    cabin: str = "Economy",
    delay_hours: float = 4.0,
    mct_minutes: int = 75,
    custom_weights: dict[str, float] | None = None,
    disrupted_airline: str = "",
    selected_policy_questions: list[str] | None = None,
    passenger_preferences: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run the real LangGraph recovery workflow and adapt its output for Streamlit."""
    priorities = priority if isinstance(priority, list) else [priority]
    priorities = [item for item in priorities if item] or ["Balanced Option"]

    policy_questions = selected_policy_questions or [
        "What rebooking or refund options may apply to this disruption?"
    ]

    effective_prefs = passenger_preferences
    if effective_prefs is None and email.strip():
        stored_profile = _get_memory_store(str(get_db_path())).get_preferences(email.strip())
        effective_prefs = PassengerMemoryStore.to_decision_preferences(stored_profile)

    workflow_result = execute_recovery(
        origin=source,
        destination=destination,
        departure_date=str(travel_date),
        selected_priorities=priorities,
        selected_policy_questions=policy_questions,
        disrupted_airline=disrupted_airline,
        disruption_type=disruption,
        mct_minutes=mct_minutes,
        custom_weights=custom_weights,
        passenger_preferences=effective_prefs,
    )

    if not isinstance(workflow_result, dict):
        raise RuntimeError("LangGraph returned an unexpected result.")

    report = workflow_result.get("recovery_report") or {}
    if not workflow_result.get("success") or not report:
        stage = workflow_result.get("failed_stage", "Recovery workflow")
        error = workflow_result.get("error", "The workflow did not produce a recovery report.")
        raise RuntimeError(f"{stage}: {error}")

    recommended_raw = report.get("recommended_flight")
    if not isinstance(recommended_raw, dict):
        raise RuntimeError("No recommended flight was returned by the Decision Agent.")

    validation_result = report.get("validation") or workflow_result.get("validation_result") or {}
    recommended = _normalise_workflow_flight(recommended_raw, validation_result)
    alternatives_raw = report.get("alternative_flights") or []
    alternatives = [
        _normalise_workflow_flight(item, validation_result)
        for item in alternatives_raw if isinstance(item, dict)
    ]

    route = report.get("route") or {}
    origin_code = workflow_result.get("origin_code", "")
    destination_code = workflow_result.get("destination_code", "")
    origin_name = workflow_result.get("origin_name") or route.get("origin") or source
    destination_name = workflow_result.get("destination_name") or route.get("destination") or destination

    # Only use coordinates from the dashboard's explicitly known airport table.
    origin_airport = AIRPORTS.get(str(origin_code).upper())
    destination_airport = AIRPORTS.get(str(destination_code).upper())
    origin_coords = (origin_airport.lat, origin_airport.lon) if origin_airport else None
    destination_coords = (destination_airport.lat, destination_airport.lon) if destination_airport else None

    policy_result = workflow_result.get("policy_result") or {}
    policy = {
        "framework": "RAG policy retrieval — official verification required",
        "distance_km": None,
        "compensation_eur": None,
        "care_entitlements": [],
        "gate_script": (
            "Contact the operating airline and request written confirmation of available "
            "rerouting, refund, care and compensation options. Verify the applicable policy "
            "and ticket conditions before relying on an entitlement."
        ),
        "claim_letter": (
            f"Subject: Request for assistance following flight disruption — {flight_number}\n\n"
            f"Dear Airline Customer Support,\n\n"
            f"My booking reference is {pnr or 'not provided'} and my disrupted flight is "
            f"{flight_number} on {source} to {destination}, travel date {travel_date}. "
            f"The disruption was: {disruption}.\n\n"
            "Please confirm the available rerouting, refund, care and compensation options "
            "under the applicable fare conditions and passenger-rights rules. Please provide "
            "the relevant policy terms in writing.\n\nRegards,\n"
            f"{passenger}"
        ),
        "retrieved_policies": policy_result.get("retrieved_policies", []),
        "question_results": policy_result.get("question_results", []),
        "citations": policy_result.get("citations", []),
        "official_urls": policy_result.get("official_urls", []),
        "missing_information": policy_result.get("missing_information", []),
        "generated_explanation": policy_result.get("generated_explanation", ""),
        "verification_required": policy_result.get("verification_required", True),
        "official_verification_completed": policy_result.get("official_verification_completed", False),
        "success": policy_result.get("success", False),
        "message": policy_result.get("message") or policy_result.get("error") or "",
    }

    summary = report.get("flight_summary") or {}
    raw_trace = workflow_result.get("execution_trace") or report.get("execution_trace") or []
    if raw_trace:
        trace = [
            {
                "agent": step.get("agent", "Workflow Node"),
                "status": step.get("status", "COMPLETED"),
                "summary": (
                    f"{step.get('summary', '')}"
                    + (f" ({step['duration_ms']} ms)" if step.get("duration_ms") is not None else "")
                ),
            }
            for step in raw_trace
            if isinstance(step, dict)
        ]
    else:
        trace = [
            {"agent": "01 | Airport Identification", "status": "COMPLETED", "summary": f"Resolved route to {origin_code} → {destination_code}."},
            {"agent": "02 | Flight Search Agent", "status": "COMPLETED", "summary": f"Retrieved {summary.get('total_flights_found', len(workflow_result.get('flights', [])))} flight search results."},
            {"agent": "03 | Policy Retrieval Agent", "status": "COMPLETED" if policy["success"] else "REVIEW", "summary": f"Retrieved {len(policy['retrieved_policies'])} policy references; official verification is still required."},
            {"agent": "04 | Decision Agent", "status": "COMPLETED", "summary": f"Ranked {summary.get('ranked_flights', len(alternatives) + 1)} options using: {', '.join(priorities)}."},
            {"agent": "05 | Validation Agent", "status": "REVIEW", "summary": "Validation output attached; verify live inventory, fare and rebooking eligibility before approval."},
            {"agent": "06 | Recovery Report", "status": "COMPLETED", "summary": "Prepared recovery recommendation and supporting policy references."},
        ]

    case_id = f"AG-{datetime.now().strftime('%y%m%d%H%M%S')}"
    return {
        "Case ID": case_id,
        "Created At": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "Passenger": passenger.strip(),
        "Email": email.strip(),
        "Booking Reference": pnr.strip().upper(),
        "Departure": origin_code,
        "Departure City": origin_name,
        "Destination": destination_code,
        "Destination City": destination_name,
        "Origin Coords": origin_coords,
        "Dest Coords": destination_coords,
        "Flight": flight_number.strip().upper(),
        "Date": str(travel_date),
        "Cabin": cabin,
        "Disruption": disruption,
        "Delay Hours": delay_hours,
        "Priority": priorities,
        "Notes": notes.strip(),
        "Disrupted Airline": disrupted_airline,
        "Passenger Preferences": effective_prefs or {},
        "Status": "Analyzed · Awaiting Approval",
        "Recommended": recommended,
        "Alternatives": alternatives,
        "Policy": policy,
        "Validation": validation_result,
        "Recovery Report": report,
        "Workflow Result": workflow_result,
        "Agent Trace": trace,
        "Booking Authorized": False,
    }


def get_sample_scenarios() -> list[dict[str, Any]]:
    """Return realistic sample disruption payloads for instant testing."""
    today_str = str(date.today())
    return [
        {
            "label": "LH401 · FRA → JFK (Cancelled)",
            "passenger": "Elena Vance",
            "email": "elena.vance@example.com",
            "pnr": "X9K4M2",
            "source": "FRA",
            "destination": "JFK",
            "flight_number": "LH401",
            "disrupted_airline": "Lufthansa",
            "selected_policy_questions": ["What rebooking options are available after this disruption?", "Am I eligible for a refund?"],
            "travel_date": today_str,
            "disruption": "Flight Cancelled by Airline",
            "priority": "Earliest Arrival",
            "cabin": "Business",
            "delay_hours": 6.0,
            "notes": "Attending morning board meeting in Manhattan.",
        },
        {
            "label": "BA178 · LHR → SIN (Missed Connection)",
            "passenger": "Marcus Chen",
            "email": "m.chen@example.com",
            "pnr": "Q7P2L8",
            "source": "LHR",
            "destination": "SIN",
            "flight_number": "BA178",
            "disrupted_airline": "British Airways",
            "selected_policy_questions": ["What happens if I miss a connecting flight?", "What rebooking options are available after this disruption?"],
            "travel_date": today_str,
            "disruption": "Missed Connecting Flight",
            "priority": "Balanced Option",
            "cabin": "Premium Economy",
            "delay_hours": 4.5,
            "notes": "Inbound delay caused missed onward departure.",
        },
        {
            "label": "DL44 · JFK → LAX (Delayed 4h)",
            "passenger": "Sophia Patel",
            "email": "sophia.p@example.com",
            "pnr": "R4T9W1",
            "source": "JFK",
            "destination": "LAX",
            "flight_number": "DL44",
            "disrupted_airline": "Delta Air Lines",
            "selected_policy_questions": ["What passenger assistance may apply during a delay?", "What rebooking options are available after this disruption?"],
            "travel_date": today_str,
            "disruption": "Flight Delayed",
            "priority": "Lowest Ticket Price",
            "cabin": "Economy",
            "delay_hours": 4.0,
            "notes": "Flexible arrival, minimize out-of-pocket cost.",
        },
    ]


# ==========================================
# UI HELPERS & BOARDING PASS
# ==========================================


def _validation_pill(status: str) -> str:
    return status_pill(status)


def _risk_pill(risk: str) -> str:
    return status_pill(risk)


def _render_airport_fids_board(cases: list[dict[str, Any]], mct_minutes: int) -> None:
    """Render an airport-style Flight Information Display System (FIDS) recovery board."""
    utc_stamp = datetime.now(timezone.utc).strftime("%H:%M Z")
    header_html = f"""
    <div class="fids-board">
        <div class="fids-titlebar">
            <span class="fids-heading">✈ TERMINAL RECOVERY BOARD · DISRUPTIONS & REROUTES</span>
            <span class="fids-sub">MCT GUARDRAIL: {int(mct_minutes)} MIN · CLOCK: {utc_stamp}</span>
        </div>
    """

    if not cases:
        st.markdown(
            header_html
            + """
            <div class="fids-empty">
                STANDBY · NO ACTIVE DISRUPTION CASES ON TERMINAL BOARD. SUBMIT A CASE OR RUN A SAMPLE SCENARIO BELOW.
            </div>
        </div>
        """,
            unsafe_allow_html=True,
        )
        return

    rows_html: list[str] = []
    for c in reversed(cases[-8:]):
        rec = c.get("Recommended") or {}
        fare = rec.get("price_inr")
        fare_str = f"₹{fare:,.0f}" if isinstance(fare, (int, float)) else "N/A"
        score = rec.get("score")
        score_str = f"{score}/100" if isinstance(score, (int, float)) else "N/A"
        val_status = str(rec.get("validation_status") or "REVIEW REQUIRED").upper()
        gate_status = "APPROVED · NOT BOOKED" if c.get("Status") == "Recovered" else "GATE HOLD · AWAITING APPROVAL"

        rows_html.append(
            "<tr>"
            f"<td class='fids-amber'>{html.escape(str(c.get('Flight', '---')))}</td>"
            f"<td>{html.escape(str(c.get('Departure', '---')))} → {html.escape(str(c.get('Destination', '---')))}</td>"
            f"<td>{html.escape(str(c.get('Disruption', 'Disruption')))}</td>"
            f"<td class='fids-teal'>{html.escape(str(rec.get('airline', 'Airline')))} {html.escape(str(rec.get('flight_code', '---')))} ({html.escape(fare_str)})</td>"
            f"<td>{html.escape(score_str)}</td>"
            f"<td>{_validation_pill(val_status)}</td>"
            f"<td>{html.escape(gate_status)}</td>"
            "</tr>"
        )

    table_html = (
        header_html
        + """
        <div class="fids-scroll">
            <table class="fids-table">
                <thead>
                    <tr>
                        <th>DISRUPTED FLT</th>
                        <th>SECTOR</th>
                        <th>IRREGULARITY</th>
                        <th>TOP REROUTE (SEARCH FARE)</th>
                        <th>AI SCORE</th>
                        <th>VALIDATION</th>
                        <th>TERMINAL STATUS</th>
                    </tr>
                </thead>
                <tbody>
        """
        + "".join(rows_html)
        + """
                </tbody>
            </table>
        </div>
    </div>
    """
    )
    st.markdown(table_html, unsafe_allow_html=True)


def _render_boarding_pass(case: dict[str, Any]) -> None:
    """Render a recommendation card without implying a confirmed booking."""
    rec = case["Recommended"]
    fare = rec.get("price_inr")
    fare_text = f"₹{fare:,.0f}" if isinstance(fare, (int, float)) else "Not returned"
    score = rec.get("score")
    score_text = f"{score}/100" if isinstance(score, (int, float)) else "Not available"

    case_id = html.escape(str(case.get("Case ID", "N/A")))
    dep_code = html.escape(str(case.get("Departure") or "---"))
    dep_city = html.escape(str(case.get("Departure City", "")))
    dest_code = html.escape(str(case.get("Destination") or "---"))
    dest_city = html.escape(str(case.get("Destination City", "")))
    airline_name = html.escape(str(rec.get("airline", "Airline")))
    flight_code = html.escape(str(rec.get("flight_code", "Flight")))
    dur_label = html.escape(str(rec.get("duration_label", "Duration unavailable")))
    passenger_name = html.escape(str(case.get("Passenger", "")).upper())
    pnr_val = html.escape(str(case.get("Booking Reference") or "NOT PROVIDED"))
    travel_date = html.escape(str(case.get("Date", "")))
    stops_val = html.escape(str(rec.get("stops", 0)))

    st.markdown(
        f"""
        <div class="boarding-pass">
            <div class="bp-main">
                <div style="display:flex;justify-content:space-between;align-items:center;">
                    <span class="eyebrow">AEROGUARD RECOVERY RECOMMENDATION · {case_id}</span>
                    {_validation_pill(rec.get('validation_status', 'REVIEW REQUIRED'))}
                </div>
                <div class="bp-route">
                    <div>
                        <div class="bp-iata">{dep_code}</div>
                        <div class="bp-city">{dep_city}</div>
                    </div>
                    <div class="bp-arc">
                        ✈ &nbsp; {airline_name} {flight_code} &nbsp; · &nbsp; {dur_label}
                    </div>
                    <div style="text-align:right;">
                        <div class="bp-iata">{dest_code}</div>
                        <div class="bp-city">{dest_city}</div>
                    </div>
                </div>
                <div class="bp-meta">
                    <div><strong>PASSENGER:</strong> {passenger_name}</div>
                    <div><strong>PNR:</strong> {pnr_val}</div>
                    <div><strong>TRAVEL DATE:</strong> {travel_date}</div>
                    <div><strong>STOPS:</strong> {stops_val}</div>
                </div>
            </div>
            <div class="bp-stub">
                <div>
                    <div class="eyebrow">AI RANKING SCORE</div>
                    <div style="font-size:30px;font-weight:900;color:#43d4c3;margin-top:4px;">{score_text}</div>
                    <div style="font-size:12px;color:#dbe8f4;margin-top:4px;">Search fare: <strong>{fare_text}</strong></div>
                    <div style="font-size:11px;color:#f1c89d;margin-top:4px;">Recommendation only · Not booked</div>
                </div>
                <div class="bp-barcode"></div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )



def _execute_case_with_ui(payload: dict[str, Any]) -> dict[str, Any]:
    """Run the LangGraph recovery workflow with honest stage telemetry."""
    try:
        with st.status("Deploying AeroGuard LangGraph workflow...", expanded=True) as status_box:
            st.write("🛬 **01 | Airport Identification** — Resolving origin and destination...")
            st.write("🛰️ **02 | Flight Search Agent** — Searching alternative itineraries...")
            st.write("📚 **03 | Policy Retrieval Agent** — Retrieving relevant policy evidence...")
            st.write("🧠 **04 | Decision Agent** — Ranking available flight results...")
            st.write("🛡️ **05 | Validation Agent** — Checking recommendation and policy context...")
            st.write("📄 **06 | Recovery Report** — Preparing passenger recovery report...")

            case = run_recovery_pipeline(
                passenger=payload["passenger"],
                email=payload.get("email", ""),
                pnr=payload.get("pnr", ""),
                source=payload["source"],
                destination=payload["destination"],
                flight_number=payload["flight_number"],
                travel_date=str(payload["travel_date"]),
                disruption=payload["disruption"],
                priority=payload.get("selected_priorities") or payload.get("priority", "Balanced Option"),
                notes=payload.get("notes", ""),
                cabin=payload.get("cabin", "Economy"),
                delay_hours=float(payload.get("delay_hours", 4.0)),
                mct_minutes=st.session_state.mct_minutes,
                custom_weights=st.session_state.custom_weights,
                disrupted_airline=payload.get("disrupted_airline", ""),
                selected_policy_questions=payload.get("selected_policy_questions"),
                passenger_preferences=payload.get("passenger_preferences"),
            )
            status_box.update(
                label=f"Recovery analysis completed — {case['Case ID']}",
                state="complete",
                expanded=False,
            )
    except Exception as exc:
        st.error(f"Recovery workflow failed: {exc}")
        st.info("Check the terminal output for the failing workflow stage. No recovery case was saved.")
        return {}

    st.session_state.cases.append(case)
    st.session_state.last_created_case_id = case["Case ID"]
    return case



def _render_case_details(case: dict[str, Any], key_prefix: str) -> None:
    """Render the real workflow recommendation, alternatives, policy evidence and validation."""
    rec = case["Recommended"]
    policy = case["Policy"]
    _render_boarding_pass(case)

    if case.get("Origin Coords") and case.get("Dest Coords"):
        render_route_radar(
            origin_code=case["Departure"],
            dest_code=case["Destination"],
            origin_coords=tuple(case["Origin Coords"]),
            dest_coords=tuple(case["Dest Coords"]),
            flight_code=rec.get("flight_code", "AG-REC"),
            distance_km=haversine_km(*case["Origin Coords"], *case["Dest Coords"]),
            height=300,
        )
    else:
        st.caption("The 3D route globe is unavailable for this airport pair in the dashboard's local coordinate reference.")

    col_a, col_b = st.columns([1.5, 1])
    with col_a:
        st.markdown("#### Agent Execution Trace")
        for step in case.get("Agent Trace", []):
            safe_summary = html.escape(str(step.get("summary", "")))
            st.markdown(
                f"**{html.escape(str(step.get('agent', 'Node')))}**  \n"
                f"<span style='color:#9db5ca;font-size:12px;'>{safe_summary}</span>",
                unsafe_allow_html=True,
            )
    with col_b:
        st.markdown("#### Passenger Approval & Safeguards")
        st.warning(
            "This is an AI recommendation, not a confirmed reservation. "
            "Approval records your selection locally; it does not issue a ticket."
        )
        approval_mgr = _get_approval_manager(str(get_db_path()))
        existing_approval = approval_mgr.get_approval(case["Case ID"])

        rec_fare = rec.get("price_inr")
        rec_fare_label = f"₹{rec_fare:,.0f}" if isinstance(rec_fare, (int, float)) else "Unavailable"
        st.caption(
            f"**Selected:** {rec.get('airline', 'Airline')} {rec.get('flight_code', 'Flight')} · "
            f"**Search Fare:** {rec_fare_label} · **Validation:** {rec.get('validation_status', 'REVIEW REQUIRED')}"
        )

        if st.button(
            "Recheck Validation & Search Availability",
            key=f"{key_prefix}_recheck_{case['Case ID']}",
            use_container_width=True,
        ):
            recheck = approval_mgr.recheck_before_approval(
                case,
                rec,
                flight_search_fn=search_flights,
                mct_minutes=st.session_state.mct_minutes,
            )
            st.info(recheck["live_recheck"]["note"])
            st.caption(f"Rechecked validation status: {recheck['validation']['status']}")

        if existing_approval is None and case["Status"] != "Recovered":
            explicit_confirm = st.checkbox(
                "I have reviewed the flight, search fare, and validation warnings, and confirm my selection.",
                key=f"{key_prefix}_confirm_chk_{case['Case ID']}",
            )
            if st.button(
                f"APPROVE RECOMMENDATION {rec['flight_code']} ✓",
                key=f"{key_prefix}_approve_{case['Case ID']}",
                use_container_width=True,
            ):
                res = approval_mgr.record_approval(
                    case["Case ID"],
                    rec,
                    explicit_confirmation=explicit_confirm,
                    passenger_key=case.get("Email") or case.get("Passenger", ""),
                )
                if res.get("approved"):
                    case["Status"] = "Recovered"
                    case["Approval Status"] = "approved"
                    case["Approval Record"] = res["approval"]
                    case["Booking Authorized"] = False
                    st.success("Approval recorded locally. No airline booking has been made.")
                    st.rerun()
                else:
                    st.error(res.get("error", "Approval could not be recorded."))
        else:
            approved_info = existing_approval or case.get("Approval Record") or {}
            approved_code = approved_info.get("selected_flight_number") or rec.get("flight_code")
            st.success(
                f"Approval recorded for {approved_code} — duplicate approval blocked; booking still not issued."
            )

        with st.expander("Email Notification"):
            recipient_email = st.text_input(
                "Recipient Email",
                value=case.get("Email", ""),
                key=f"{key_prefix}_notify_email_{case['Case ID']}",
            )
            email_svc = _get_email_service()
            if not email_svc.is_configured():
                st.caption("SMTP credentials not configured in .env; sending will display a safe preview.")
            n1, n2 = st.columns(2)
            if n1.button("Send Recommendation", key=f"{key_prefix}_mail_rec_{case['Case ID']}", use_container_width=True):
                mail_res = email_svc.send_recovery_recommendation(recipient_email, case)
                if mail_res.get("sent"):
                    st.success(f"Recommendation email sent to {recipient_email}.")
                else:
                    st.info(mail_res.get("error"))
                    if mail_res.get("preview"):
                        st.text(mail_res["preview"]["body"])
            if n2.button("Send Approval Status", key=f"{key_prefix}_mail_app_{case['Case ID']}", use_container_width=True):
                if existing_approval:
                    mail_res = email_svc.send_approval_status(recipient_email, existing_approval)
                    if mail_res.get("sent"):
                        st.success(f"Approval email sent to {recipient_email}.")
                    else:
                        st.info(mail_res.get("error"))
                        if mail_res.get("preview"):
                            st.text(mail_res["preview"]["body"])
                else:
                    st.warning("Record passenger approval first before sending an approval status email.")

    tab_alts, tab_compare, tab_policy, tab_validation, tab_raw = st.tabs(
        ["Ranked Alternatives", "Score Comparison", "Policy Evidence", "Validation Report", "Raw Case JSON"]
    )

    with tab_alts:
        for alt in [rec] + case.get("Alternatives", []):
            c1, c2, c3, c4 = st.columns([2.2, 1, 1.1, 1])
            fare = alt.get("price_inr")
            fare_label = f"₹{fare:,.0f}" if isinstance(fare, (int, float)) else "Not returned"
            with c1:
                st.markdown(
                    f"**#{alt.get('rank', '?')} · {alt.get('airline', 'Airline')} {alt.get('flight_code', 'Flight')}**  \n"
                    f"{alt.get('route', 'Route unavailable')} · {alt.get('duration_label', 'Duration unavailable')} · "
                    f"{alt.get('stops', 0)} stop(s)"
                )
                st.caption(" · ".join(alt.get("validation_notes", [])))
                reason = alt.get("recommendation_reason")
                if reason:
                    st.caption(f"Ranking rationale: {reason}")
            with c2:
                score = alt.get("score")
                st.metric("AI Score", f"{score}/100" if isinstance(score, (int, float)) else "N/A")
            with c3:
                st.metric("Search fare", fare_label)
            with c4:
                st.markdown(_validation_pill(alt.get("validation_status", "REVIEW REQUIRED")), unsafe_allow_html=True)
                if alt.get("flight_code") != rec.get("flight_code") and st.button(
                    "Select",
                    key=f"{key_prefix}_pick_{case['Case ID']}_{alt.get('option_id')}",
                ):
                    case["Recommended"] = alt
                    case["Status"] = "Analyzed · Awaiting Approval"
                    st.rerun()
            st.divider()

    with tab_compare:
        st.caption("Decision Agent score breakdown. Missing dimensions are not fabricated.")
        chart_rows = {}
        for alt in [rec] + case.get("Alternatives", []):
            breakdown = alt.get("score_breakdown") or {}
            row = {"Composite": alt.get("score") or 0}
            for key, label in (
                ("price", "Price"),
                ("duration", "Duration"),
                ("stops", "Stops"),
                ("arrival", "Arrival"),
                ("waiting_time", "Waiting Time"),
                ("preferences", "Preferences"),
                ("policy", "Policy"),
                ("speed", "Duration"),
                ("layovers", "Stops"),
                ("reliability", "Arrival"),
            ):
                value = breakdown.get(key)
                if isinstance(value, (int, float)) and label not in row:
                    row[label] = value
            chart_rows[alt.get("flight_code", "Unknown")] = row
        if chart_rows:
            st.bar_chart(chart_rows)
        else:
            st.info("No score breakdown was returned.")

    with tab_policy:
        st.caption("RAG retrieval provides supporting text, not a final legal eligibility decision.")
        st.markdown(f"**Status:** {'Retrieved' if policy.get('success') else 'No successful retrieval'}")
        st.warning("Official airline terms, ticket conditions and passenger-rights eligibility still require verification.")
        if policy.get("generated_explanation"):
            st.markdown("**Evidence-Grounded Summary (Generated from Retrieved Excerpts)**")
            st.info(policy["generated_explanation"])
        if policy.get("missing_information"):
            st.markdown("**Missing Information / Verification Checklist**")
            for item in policy["missing_information"]:
                st.markdown(f"- {item}")
        if policy.get("official_urls"):
            st.markdown("**Official Reference Links**")
            for url in policy["official_urls"]:
                st.markdown(f"- {url}")
        for item in policy.get("question_results", []):
            with st.expander(f"Question: {item.get('question', 'Not specified')}"):
                st.write(item.get("message") or item.get("error") or "No summary returned.")
        for ref in policy.get("retrieved_policies", []):
            section_label = f" · {ref['section']}" if ref.get("section") else ""
            with st.expander(f"{ref.get('source', 'Policy source')}{section_label} · Chunk {ref.get('chunk_id', 'N/A')}"):
                st.caption(
                    f"Similarity: {ref.get('similarity', 'N/A')} · "
                    f"Matched question(s): {', '.join(ref.get('matched_questions', [])) or ref.get('question', 'N/A')}"
                )
                st.write(ref.get("content", "No chunk content returned."))
        st.markdown("**Neutral airline enquiry draft**")
        st.text_area(
            "Copy and send to airline support",
            value=policy.get("claim_letter", ""),
            height=220,
            key=f"{key_prefix}_claim_{case['Case ID']}",
        )

    with tab_validation:
        val_payload = case.get("Validation") or {}
        if val_payload:
            val_status = val_payload.get("status", "REVIEW REQUIRED")
            st.markdown(f"**Overall Status:** {_validation_pill(val_status)}", unsafe_allow_html=True)
            checks_summary = val_payload.get("checks_summary") or {}
            if checks_summary:
                sc1, sc2, sc3, sc4 = st.columns(4)
                sc1.metric("PASS", checks_summary.get("pass_count", 0))
                sc2.metric("WARNING", checks_summary.get("warning_count", 0))
                sc3.metric("REVIEW", checks_summary.get("review_required_count", 0))
                sc4.metric("FAIL", checks_summary.get("fail_count", 0))
            if val_payload.get("errors"):
                st.error("\n".join(f"- {err}" for err in val_payload["errors"]))
            if val_payload.get("warnings"):
                st.warning("\n".join(f"- {warn}" for warn in val_payload["warnings"]))
            with st.expander("Raw Validation JSON"):
                st.json(val_payload)
        else:
            st.info("No validation payload returned.")
        st.caption("A search result does not confirm seats, fare availability, ticketing or rebooking eligibility.")

    with tab_raw:
        st.json(case)

    exp_col1, exp_col2 = st.columns(2)
    exp_col1.download_button(
        "EXPORT CASE REPORT (.MD)",
        data=generate_case_markdown(case),
        file_name=f"{case['Case ID']}_recovery_report.md",
        mime="text/markdown",
        key=f"{key_prefix}_dl_md_{case['Case ID']}",
        use_container_width=True,
    )
    exp_col2.download_button(
        "EXPORT CASE DATA (.JSON)",
        data=generate_case_json(case),
        file_name=f"{case['Case ID']}_recovery_case.json",
        mime="application/json",
        key=f"{key_prefix}_dl_json_{case['Case ID']}",
        use_container_width=True,
    )


def passenger_portal_dashboard(
    auth: AuthManager,
    user: dict[str, Any],
    prefs: dict[str, Any],
    registry: ProviderRegistry,
) -> None:
    """Passenger Portal overview with airport status, quick disruption recovery, and active pass."""
    selected_apt = prefs.get("last_airport") or prefs.get("preferred_airport") or "DEL"
    apt_info = get_airport_info(selected_apt) or get_airport_info("DEL")
    cases = st.session_state.cases

    st.markdown(
        f"""
        <div class="ag-hero">
            <div class="ag-eyebrow">PASSENGER RECOVERY PORTAL · HOME HUB {html.escape(apt_info['code'])}</div>
            <div class="ag-hero-title">Welcome, {html.escape(str(user.get('full_name') or user['username']))}</div>
            <p style="margin-top:6px;">
                Submit a flight disruption, compare ranked alternatives, review RAG-cited airline &amp; DGCA rights,
                and approve your preferred reroute safely.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    c1, c2, c3, c4 = st.columns(4)
    awaiting = sum(1 for c in cases if c.get("Status") != "Recovered")
    approved = sum(1 for c in cases if c.get("Status") == "Recovered")
    c1.markdown(
        f"<div class='ag-metric'><div class='ag-metric-label'>HOME AIRPORT</div>"
        f"<div class='ag-metric-val'>{html.escape(apt_info['code'])}</div>"
        f"<div class='ag-metric-sub'>{html.escape(apt_info['city'])}</div></div>",
        unsafe_allow_html=True,
    )
    c2.markdown(
        f"<div class='ag-metric'><div class='ag-metric-label'>MY RECOVERY CASES</div>"
        f"<div class='ag-metric-val'>{len(cases)}</div><div class='ag-metric-sub'>Session requests</div></div>",
        unsafe_allow_html=True,
    )
    c3.markdown(
        f"<div class='ag-metric'><div class='ag-metric-label'>AWAITING APPROVAL</div>"
        f"<div class='ag-metric-val'>{awaiting}</div><div class='ag-metric-sub'>Action required</div></div>",
        unsafe_allow_html=True,
    )
    c4.markdown(
        f"<div class='ag-metric'><div class='ag-metric-label'>APPROVED REROUTES</div>"
        f"<div class='ag-metric-val'>{approved}</div><div class='ag-metric-sub'>Recorded locally</div></div>",
        unsafe_allow_html=True,
    )

    col_l, col_r = st.columns([1.4, 1.0])
    with col_l:
        st.markdown("#### 🛫 Flight Animations & Live Airport Radar")
        t_real, t_takeoff, t_radar, t_map = st.tabs(
            [
                "🎥 Real Flight Footage (HD)",
                "🛫 3D Dawn Takeoff (RWY 27L)",
                "🛰️ Route Radar Globe",
                "🗺️ Live Hub Map",
            ]
        )
        with t_real:
            render_real_flight_gallery(key_prefix="pax_dash")
        with t_takeoff:
            render_takeoff_animation(height=420, auto_loop=True)
        with t_radar:
            active_case = cases[-1] if cases else None
            if active_case and active_case.get("Origin Coords") and active_case.get("Dest Coords"):
                rec = active_case.get("Recommended") or {}
                render_route_radar(
                    origin_code=active_case["Departure"],
                    dest_code=active_case["Destination"],
                    origin_coords=tuple(active_case["Origin Coords"]),
                    dest_coords=tuple(active_case["Dest Coords"]),
                    flight_code=rec.get("flight_code", "AG-REC"),
                    distance_km=haversine_km(*active_case["Origin Coords"], *active_case["Dest Coords"]),
                    height=380,
                )
            else:
                dest_code = "BOM" if apt_info["code"] != "BOM" else "DEL"
                dest_info = get_airport_info(dest_code) or apt_info
                render_route_radar(
                    origin_code=apt_info["code"],
                    dest_code=dest_info["code"],
                    origin_coords=(apt_info["lat"], apt_info["lon"]),
                    dest_coords=(dest_info["lat"], dest_info["lon"]),
                    flight_code="AG-CORRIDOR",
                    distance_km=haversine_km(apt_info["lat"], apt_info["lon"], dest_info["lat"], dest_info["lon"]),
                    height=380,
                )
        with t_map:
            air_res = registry.fetch_live_airspace(
                f"pass_{apt_info['code']}",
                bbox=(
                    round(max(-85.0, apt_info["lat"] - 3.0), 3),
                    round(max(-179.0, apt_info["lon"] - 3.0), 3),
                    round(min(85.0, apt_info["lat"] + 3.0), 3),
                    round(min(179.0, apt_info["lon"] + 3.0), 3),
                ),
                limit=80,
            )
            render_geographic_map(
                map_mode="Light Geographical Map",
                view_scope="Individual Airport",
                selected_airport=apt_info["code"],
                aircraft=air_res.get("records") or [],
                height=370,
            )
    with col_r:
        st.markdown("#### Start Flight Disruption Recovery")
        st.info("Need help with a cancelled flight, delay, or missed connection? Launch AI Recovery or run a sample scenario.")
        if st.button("OPEN AI RECOVERY WORKSPACE →", type="primary", use_container_width=True):
            st.session_state.page = "AI Recovery"
            st.rerun()
        scenarios = get_sample_scenarios()
        chosen_lbl = st.selectbox("Sample Scenario", [s["label"] for s in scenarios], label_visibility="collapsed")
        if st.button("RUN SAMPLE RECOVERY ⚡", use_container_width=True):
            chosen = next(s for s in scenarios if s["label"] == chosen_lbl)
            _execute_case_with_ui(chosen)
            st.rerun()

        if apt_info.get("icao"):
            wx = registry.fetch_airport_weather([apt_info["icao"]])
            if wx.get("records"):
                w = wx["records"][0]
                st.caption(f"Live {apt_info['code']} Weather ({w['flight_category']}): `{w['raw_metar']}`")

    if cases:
        st.markdown("### Latest Recovery Recommendation")
        _render_boarding_pass(cases[-1])


def render_ai_recovery_workspace() -> None:
    """Unified AI Recovery workspace housing Case Dispatch, Chat Assistant, and Preference Memory."""
    st.markdown("## ✈️ AI Disruption Recovery Workspace")
    tab_new, tab_chat, tab_prefs = st.tabs(
        ["New Recovery Case", "Recovery Assistant", "Passenger Preferences"]
    )
    with tab_new:
        new_case()
    with tab_chat:
        recovery_assistant_page()
    with tab_prefs:
        passenger_preferences_page()


# ==========================================
# NEW RECOVERY CASE
# ==========================================


def new_case() -> None:
    st.title("New Flight Recovery Case")
    st.write("Enter passenger and disrupted flight details to dispatch the LangGraph recovery workflow.")

    airport_hint = ", ".join(sorted(AIRPORTS.keys())[:12]) + "..."
    st.caption(f"Supported IATA hubs (or enter any city/code): {airport_hint}")

    with st.form("flight_form"):
        st.subheader("Passenger Information")
        p1, p2, p3 = st.columns(3)
        with p1:
            passenger = st.text_input("Passenger Name *")
        with p2:
            email = st.text_input("Email Address")
        with p3:
            pnr = st.text_input("Booking Reference (PNR)")

        st.divider()
        st.subheader("Flight Information")

        f1, f2, f3 = st.columns(3)
        with f1:
            source = st.text_input("Departure Airport / City *", placeholder="e.g. FRA or London")
        with f2:
            destination = st.text_input("Destination Airport / City *", placeholder="e.g. JFK or Singapore")
        with f3:
            flight_number = st.text_input("Flight Number *", placeholder="e.g. LH401")

        f4, f5, f6 = st.columns(3)
        with f4:
            travel_date = st.date_input("Travel Date", value=date.today())
        with f5:
            cabin = st.selectbox("Cabin Class", ["Economy", "Premium Economy", "Business"])
        with f6:
            delay_hours = st.number_input("Estimated Disruption / Delay (Hours)", min_value=0.5, max_value=72.0, value=4.0, step=0.5)

        disruption = st.selectbox(
            "Disruption Type",
            [
                "Flight Cancelled by Airline",
                "Missed Connecting Flight",
                "Flight Delayed",
                "Connection at Risk",
            ],
        )

        st.divider()
        st.subheader("Passenger Preferences")

        priority = st.multiselect(
            "Flight Ranking Priorities (select one or more)",
            [
                "Balanced Option",
                "Earliest Arrival",
                "Lowest Ticket Price",
                "Fewest Layovers",
            ],
            default=["Balanced Option"],
        )
        disrupted_airline = st.text_input(
            "Disrupted Airline (optional)",
            placeholder="e.g. IndiGo, Akasa Air, Air India",
        )
        selected_policy_questions = st.multiselect(
            "Policy Questions to Investigate",
            [
                "What rebooking options are available after this disruption?",
                "Am I eligible for a refund?",
                "What compensation or passenger assistance may apply?",
                "What happens if I miss a connecting flight?",
                "What are the airline's cancellation conditions?",
            ],
            default=["What rebooking options are available after this disruption?"],
        )
        notes = st.text_area("Additional Information / Constraints")

        with st.expander("Optional Travel Preferences & Accessibility (fed to Decision Agent)"):
            pr1, pr2 = st.columns(2)
            with pr1:
                pref_airlines = st.text_input(
                    "Preferred Airlines (comma-separated)",
                    placeholder="e.g. IndiGo, Akasa Air",
                )
                pref_window = st.selectbox(
                    "Preferred Departure Window",
                    ["", "morning", "afternoon", "evening", "night"],
                    format_func=lambda x: x.title() if x else "Any Time",
                )
                pref_accessibility = st.text_input(
                    "Accessibility Requirements",
                    placeholder="e.g. Wheelchair assistance, aisle seat",
                )
            with pr2:
                pref_budget = st.number_input(
                    "Max Budget (INR, 0 = no cap)",
                    min_value=0,
                    max_value=500000,
                    value=0,
                    step=500,
                )
                pref_max_stops = st.selectbox(
                    "Maximum Layovers",
                    ["No limit", "0", "1", "2"],
                )
                consent_save_prefs = st.checkbox(
                    "Consent to store these preferences in local memory (linked to Email)"
                )

        submit = st.form_submit_button("DISPATCH AI RECOVERY AGENTS →", use_container_width=True)

    if submit:
        if not all([passenger.strip(), source.strip(), destination.strip(), flight_number.strip()]):
            st.warning("Please complete all required fields marked with *.")
            return

        inline_prefs: dict[str, Any] = {}
        if pref_airlines.strip():
            inline_prefs["preferred_airlines"] = [a.strip() for a in pref_airlines.split(",") if a.strip()]
        if pref_window:
            inline_prefs["preferred_departure_window"] = pref_window
        if pref_budget > 0:
            inline_prefs["max_budget"] = float(pref_budget)
        if pref_max_stops != "No limit":
            inline_prefs["max_layovers"] = int(pref_max_stops)
        if pref_accessibility.strip():
            inline_prefs["accessibility_requirements"] = pref_accessibility.strip()
        if cabin:
            inline_prefs["preferred_cabin"] = cabin

        if consent_save_prefs:
            if email.strip():
                save_res = _get_memory_store(str(get_db_path())).save_preferences(
                    email.strip(),
                    consent_granted=True,
                    passenger_name=passenger.strip(),
                    email=email.strip(),
                    preferred_airlines=inline_prefs.get("preferred_airlines", []),
                    preferred_departure_window=pref_window,
                    max_budget=inline_prefs.get("max_budget"),
                    max_layovers=inline_prefs.get("max_layovers"),
                    preferred_cabin=cabin,
                    accessibility_requirements=pref_accessibility.strip(),
                )
                if save_res.get("saved"):
                    st.toast("Consented passenger preferences saved.")
                else:
                    st.warning(save_res.get("error", "Could not save preferences."))
            else:
                st.warning("Enter an Email Address to store preferences with consent.")

        _execute_case_with_ui(
            {
                "passenger": passenger,
                "email": email,
                "pnr": pnr,
                "source": source,
                "destination": destination,
                "flight_number": flight_number,
                "travel_date": travel_date,
                "disruption": disruption,
                "priority": priority,
                "notes": notes,
                "cabin": cabin,
                "delay_hours": delay_hours,
                "disrupted_airline": disrupted_airline,
                "selected_policy_questions": selected_policy_questions,
                "passenger_preferences": inline_prefs or None,
            }
        )

    if st.session_state.last_created_case_id and st.session_state.cases:
        latest = next(
            (c for c in reversed(st.session_state.cases) if c["Case ID"] == st.session_state.last_created_case_id),
            None,
        )
        if latest:
            st.divider()
            _render_case_details(latest, key_prefix="new")


# ==========================================
# RECOVERY CHAT ASSISTANT
# ==========================================


def recovery_assistant_page() -> None:
    st.title("Recovery Assistant")
    st.caption(
        "Interactive passenger assistant grounded in your active recovery case and retrieved policy evidence. "
        "It cannot fabricate or confirm airline bookings."
    )

    cases = st.session_state.cases
    active_case: dict[str, Any] | None = None
    if cases:
        case_labels = [
            f"{c['Case ID']} · {c['Departure']} → {c['Destination']} ({c['Status']})"
            for c in reversed(cases)
        ]
        selected_label = st.selectbox("Active Recovery Case Context", case_labels)
        selected_id = selected_label.split(" · ", 1)[0]
        active_case = next((c for c in cases if c["Case ID"] == selected_id), cases[-1])
    else:
        st.info("No recovery case is active yet. You can still ask disruption or policy questions below.")

    history_key = active_case["Case ID"] if active_case else "general"
    histories = st.session_state.chat_histories
    messages = histories.setdefault(history_key, [])

    st.markdown("**Quick Prompts:**")
    q_cols = st.columns(4)
    quick_prompts = [
        "Why was this flight ranked #1?",
        "Explain alternative options",
        "Am I eligible for a refund?",
        "Guide me through approval",
    ]
    chosen_quick: str | None = None
    for idx, prompt_text in enumerate(quick_prompts):
        if q_cols[idx].button(prompt_text, key=f"quick_chat_{history_key}_{idx}", use_container_width=True):
            chosen_quick = prompt_text

    for msg in messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("citations"):
                with st.expander(f"Policy Citations ({len(msg['citations'])})"):
                    for cite in msg["citations"]:
                        st.caption(
                            f"[{cite.get('citation_id')}] {cite.get('source')} · "
                            f"{cite.get('section')} (sim {cite.get('similarity')})"
                        )

    typed_prompt = st.chat_input("Ask about your disruption, alternatives, policy rights, or approval...")
    prompt = chosen_quick or typed_prompt

    if prompt:
        messages.append({"role": "user", "content": prompt})
        response = _get_chat_agent().respond(prompt, case=active_case)
        messages.append(
            {
                "role": "assistant",
                "content": response["reply"],
                "citations": response.get("citations", []),
            }
        )
        st.rerun()


# ==========================================
# PASSENGER PREFERENCE MEMORY
# ==========================================


def passenger_preferences_page() -> None:
    st.title("Passenger Preference Memory")
    st.write(
        "View, save, update, or delete stored travel preferences. "
        "Preferences are stored in SQLite only when explicit passenger consent is granted."
    )

    store = _get_memory_store(str(get_db_path()))
    profiles = store.list_profiles()

    col_form, col_list = st.columns([1.2, 1])
    with col_form:
        st.subheader("Create or Update Preferences")
        selected_key = st.selectbox(
            "Load existing profile (optional)",
            [""] + [p["passenger_key"] for p in profiles],
            format_func=lambda k: "— New Profile —" if not k else k,
        )
        existing = store.get_preferences(selected_key) if selected_key else None

        with st.form("pref_memory_form"):
            email_val = st.text_input(
                "Passenger Email / Identifier *",
                value=(existing or {}).get("email") or (existing or {}).get("passenger_key", ""),
            )
            name_val = st.text_input(
                "Passenger Name",
                value=(existing or {}).get("passenger_name", ""),
            )
            airlines_val = st.text_input(
                "Preferred Airlines (comma-separated)",
                value=", ".join((existing or {}).get("preferred_airlines", [])),
            )
            windows = ["", "morning", "afternoon", "evening", "night"]
            curr_win = (existing or {}).get("preferred_departure_window", "")
            window_val = st.selectbox(
                "Preferred Departure Window",
                windows,
                index=windows.index(curr_win) if curr_win in windows else 0,
                format_func=lambda x: x.title() if x else "Any Time",
            )
            cabins = ["Economy", "Premium Economy", "Business", "First"]
            curr_cabin = (existing or {}).get("preferred_cabin", "Economy")
            cabin_val = st.selectbox(
                "Preferred Cabin",
                cabins,
                index=cabins.index(curr_cabin) if curr_cabin in cabins else 0,
            )
            c1, c2 = st.columns(2)
            with c1:
                budget_val = st.number_input(
                    "Max Budget (INR, 0 = none)",
                    min_value=0,
                    max_value=500000,
                    value=int((existing or {}).get("max_budget") or 0),
                    step=500,
                )
            with c2:
                lay_opts = ["No limit", "0", "1", "2"]
                curr_lay = (existing or {}).get("max_layovers")
                curr_lay_str = str(curr_lay) if curr_lay is not None and str(curr_lay) in lay_opts else "No limit"
                lay_val = st.selectbox(
                    "Maximum Layovers",
                    lay_opts,
                    index=lay_opts.index(curr_lay_str),
                )
            access_val = st.text_area(
                "Accessibility Requirements",
                value=(existing or {}).get("accessibility_requirements", ""),
            )
            consent_checked = st.checkbox(
                "I give explicit consent to store and use these preferences for recovery ranking.",
                value=bool(existing),
            )
            save_btn = st.form_submit_button("SAVE PREFERENCES", use_container_width=True)

        if save_btn:
            res = store.save_preferences(
                email_val,
                consent_granted=consent_checked,
                passenger_name=name_val,
                email=email_val,
                preferred_airlines=airlines_val,
                preferred_departure_window=window_val,
                max_budget=float(budget_val) if budget_val > 0 else None,
                max_layovers=int(lay_val) if lay_val != "No limit" else None,
                preferred_cabin=cabin_val,
                accessibility_requirements=access_val,
            )
            if res.get("saved"):
                st.success(f"Preferences saved for {email_val.strip().lower()}.")
                st.rerun()
            else:
                st.error(res.get("error", "Preferences were not saved."))

    with col_list:
        st.subheader(f"Stored Profiles ({len(profiles)})")
        if not profiles:
            st.info("No consented passenger preference profiles are stored yet.")
        else:
            for prof in profiles:
                with st.expander(f"{prof.get('passenger_name') or prof['passenger_key']} ({prof['passenger_key']})"):
                    st.write(f"**Preferred Airlines:** {', '.join(prof['preferred_airlines']) or 'None'}")
                    st.write(f"**Departure Window:** {prof['preferred_departure_window'] or 'Any'}")
                    budget_str = (
                        f"₹{prof['max_budget']:,.0f}" if prof.get("max_budget") else "None"
                    )
                    st.write(f"**Max Budget:** {budget_str}")
                    st.write(f"**Max Layovers:** {prof['max_layovers'] if prof.get('max_layovers') is not None else 'No limit'}")
                    st.write(f"**Preferred Cabin:** {prof['preferred_cabin']}")
                    st.write(f"**Accessibility:** {prof['accessibility_requirements'] or 'None'}")
                    st.caption(f"Consented at: {prof['consent_timestamp']} · Updated: {prof['updated_at']}")
                    if st.button("Delete Stored Preferences", key=f"del_pref_{prof['passenger_key']}"):
                        store.delete_preferences(prof["passenger_key"])
                        st.success("Stored preferences deleted.")
                        st.rerun()


# ==========================================
# RECOVERY HISTORY
# ==========================================


def history() -> None:
    st.title("Recovery History & Case Inspector")

    cases = st.session_state.cases
    if not cases:
        st.info("No recovery cases have been submitted yet. Create one or run a sample scenario on the Dashboard.")
        return

    f1, f2, f3 = st.columns([2, 1, 1])
    with f1:
        query = st.text_input("Search by Passenger, Flight, Airport, or Case ID", "")
    with f2:
        status_filter = st.selectbox("Filter Status", ["All", "Analyzed · Awaiting Approval", "Recovered"])
    with f3:
        st.download_button(
            "EXPORT CSV",
            data=generate_cases_csv(cases),
            file_name="aeroguard_recovery_cases.csv",
            mime="text/csv",
            use_container_width=True,
        )

    filtered = []
    q = query.strip().lower()
    for c in reversed(cases):
        if status_filter != "All" and c["Status"] != status_filter:
            continue
        if q:
            hay = f"{c['Case ID']} {c['Passenger']} {c['Flight']} {c['Departure']} {c['Destination']}".lower()
            if q not in hay:
                continue
        filtered.append(c)

    if not filtered:
        st.warning("No matching recovery cases found.")
        return

    for c in filtered:
        rec = c["Recommended"]
        header = (
            f"{c['Case ID']} · {c['Passenger']} · {c['Flight']} "
            f"({c['Departure']} → {c['Destination']}) · [{c['Status']}] · Best: {rec['flight_code']}"
        )
        with st.expander(header, expanded=(len(filtered) == 1)):
            _render_case_details(c, key_prefix="hist")


# ==========================================
# AI AGENTS & GUARDRAIL CONSOLE
# ==========================================


def agents() -> None:
    st.title("AI Agent Operations & Policy Controls")

    agent_list = [
        (
            "01",
            "Flight Search Agent",
            "Computes great-circle corridors, evaluates nonstop and hub-connecting itineraries, and pulls carrier availability.",
            "ONLINE · ACTIVE",
        ),
        (
            "02",
            "Airline Policy Agent",
            "Evaluates EU261/UK261, US DOT, and Montreal Convention entitlements, claim notices, and gate scripts.",
            "ONLINE · ACTIVE",
        ),
        (
            "03",
            "Decision Agent",
            "Ranks recovery options via weighted multi-criteria utility scoring (Price, Speed, Layovers, Reliability).",
            "ONLINE · TUNABLE",
        ),
        (
            "04",
            "Validation Agent",
            "Enforces Minimum Connection Time (MCT), hub weather risk thresholds, seat buffers, and interline eligibility.",
            "ONLINE · GUARDING",
        ),
    ]

    col_a, col_b = st.columns(2)
    for idx, (number, name, description, status_text) in enumerate(agent_list):
        target_col = col_a if idx % 2 == 0 else col_b
        with target_col:
            st.markdown(
                f"""
                <div class="panel">
                    <h3 style="color:#43d4c3;">{number} | {name}</h3>
                    <p>{description}</p>
                    <span style="color:#43d4c3;font-size:12px;font-weight:700;">● {status_text}</span>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.divider()
    st.subheader("Decision & Validation Controls")
    st.success("MCT guardrail and custom decision weights below are passed directly into the LangGraph Decision and Validation Agents.")

    g1, g2 = st.columns(2)
    with g1:
        mct = st.slider(
            "Minimum Connection Time (MCT) Guardrail (minutes)",
            min_value=45,
            max_value=150,
            value=int(st.session_state.mct_minutes),
            step=15,
        )
        st.session_state.mct_minutes = mct

    with g2:
        use_custom = st.checkbox(
            "Override Priority Presets with Custom Decision Weights",
            value=st.session_state.custom_weights is not None,
        )
        if use_custom:
            cw = st.session_state.custom_weights or {"price": 0.35, "duration": 0.30, "stops": 0.15, "arrival": 0.20}
            w_price = st.slider("Price Weight", 0.0, 1.0, float(cw.get("price", 0.35)), 0.05)
            w_duration = st.slider("Journey Duration Weight", 0.0, 1.0, float(cw.get("duration", cw.get("speed", 0.30))), 0.05)
            w_stops = st.slider("Fewest Layovers Weight", 0.0, 1.0, float(cw.get("stops", cw.get("layovers", 0.15))), 0.05)
            w_arrival = st.slider("Arrival Time Weight", 0.0, 1.0, float(cw.get("arrival", cw.get("reliability", 0.20))), 0.05)
            st.session_state.custom_weights = {
                "price": w_price,
                "duration": w_duration,
                "stops": w_stops,
                "arrival": w_arrival,
            }
        else:
            st.session_state.custom_weights = None
            st.info("Using dynamic passenger priority presets (Lowest Ticket Price / Earliest Arrival / Fewest Layovers / Balanced Option).")


# ==========================================
# UNIFIED RBAC APPLICATION ROUTER
# ==========================================

auth_mgr = _get_auth_manager(str(get_db_path()))
provider_registry = _get_provider_registry()
auth_user = st.session_state.get("auth_user")

if not st.session_state.authenticated or not isinstance(auth_user, dict):
    st.session_state.authenticated = False
    render_login_and_cinematic_experience(auth_mgr)
    st.stop()

ui_prefs = st.session_state.get("ui_prefs") or auth_mgr.get_ui_preferences(auth_user["username"])
st.session_state.ui_prefs = ui_prefs

if st.session_state.get("post_login_cinematic"):
    render_post_login_transition(auth_mgr, auth_user, ui_prefs)
    st.stop()

allowed_pages = auth_mgr.allowed_pages_for_role(auth_user["role"])
health_label, health_ok = provider_registry.overall_health_summary()
pending_count = sum(1 for c in st.session_state.cases if c.get("Status") != "Recovered")

top_actions = render_top_operational_bar(
    user=auth_user,
    selected_airport=ui_prefs.get("last_airport") or ui_prefs.get("preferred_airport") or "DEL",
    local_time_str=datetime.now().strftime("%d %b %H:%M"),
    provider_health_summary=health_label,
    provider_ok=health_ok,
    alerts_count=pending_count,
    current_theme=ui_prefs.get("theme", "light"),
    reduced_motion=bool(ui_prefs.get("reduced_motion", False)),
)

if top_actions["toggle_theme"]:
    next_theme = "dark" if ui_prefs.get("theme", "light") == "light" else "light"
    st.session_state.ui_prefs = auth_mgr.save_ui_preferences(auth_user["username"], {"theme": next_theme})
    st.rerun()

if top_actions["replay_cinematic"]:
    st.session_state.post_login_cinematic = True
    st.session_state.post_login_short = False
    st.rerun()

if top_actions["logout"]:
    st.session_state.authenticated = False
    st.session_state.auth_user = None
    st.session_state.post_login_cinematic = False
    st.rerun()

chosen_page = render_top_navigation(allowed_pages, st.session_state.get("page", "Dashboard"))
if chosen_page != st.session_state.get("page"):
    st.session_state.page = chosen_page
    st.rerun()

page = st.session_state.get("page", "Dashboard")
if not auth_mgr.can_access_page(auth_user, page):
    st.error(f"Access denied: role '{auth_user['role']}' cannot access '{page}'. Redirected to Dashboard.")
    page = "Dashboard"
    st.session_state.page = "Dashboard"

if page == "Dashboard":
    render_first_login_airport_selector(auth_mgr, auth_user, ui_prefs)
    if auth_user["role"] in ("operator", "admin"):
        render_operations_command_center(
            auth=auth_mgr,
            user=auth_user,
            prefs=ui_prefs,
            registry=provider_registry,
            cases=st.session_state.cases,
            mct_minutes=int(st.session_state.mct_minutes),
        )
    else:
        passenger_portal_dashboard(auth_mgr, auth_user, ui_prefs, provider_registry)
elif page == "Global Flights":
    render_global_flights_page(auth_mgr, auth_user, ui_prefs, provider_registry, st.session_state.cases)
elif page == "Airports":
    render_airports_page(auth_mgr, auth_user, ui_prefs, provider_registry)
elif page == "Flight Monitoring":
    try:
        render_flight_monitoring_page(auth_mgr, auth_user, provider_registry)
    except PermissionErrorRBAC as perm_err:
        st.error(str(perm_err))
elif page == "AI Recovery":
    render_ai_recovery_workspace()
elif page == "AI Agents":
    try:
        auth_mgr.require_role(auth_user, ("operator", "admin"))
        agents()
    except PermissionErrorRBAC as perm_err:
        st.error(str(perm_err))
elif page == "Reports":
    history()
elif page == "Admin":
    try:
        render_admin_portal_page(auth_mgr, auth_user, provider_registry)
    except PermissionErrorRBAC as perm_err:
        st.error(str(perm_err))
elif page == "Settings":
    render_settings_page(auth_mgr, auth_user, ui_prefs)

st.markdown(
    '<div class="ag-footer">AEROGUARD AI · AIRPORT OPERATIONS &amp; INTELLIGENT FLIGHT RECOVERY PLATFORM</div>',
    unsafe_allow_html=True,
)
