# AeroGuard AI — Architecture, Workflow & API Documentation

## 1. System Architecture Diagram

```mermaid
flowchart TB
    UI["Unified RBAC Router (app.py)"] --> Auth["Auth & RBAC Manager (auth/auth_manager.py)"]
    UI --> Cin["Smart Cinematic Login (ui/cinematic_login.py)"]
    UI --> Ops["Command Center & Portals (ui/command_center.py, ui/portals.py)"]
    UI --> Maps["Geo & 3D Globe Maps (ui/maps.py)"]
    UI --> Prov["Multi-Provider Registry (providers/registry.py)"]
    UI --> Bridge["Dashboard Integration (dashboard_integration.py)"]
    UI --> Chat["Recovery Chat Assistant (agents/chat_agent.py)"]
    UI --> Prefs["Passenger Memory Store (database/passenger_memory.py)"]
    UI --> Approval["Approval Safeguard Manager (database/approval_manager.py)"]
    UI --> Mail["Email Notification Service (tools/email_tool.py)"]
    UI --> Reports["Report & Analytics Utils (utils/report_generator.py)"]

    Prov --> OpenSky["OpenSky Network (providers/opensky_provider.py)"]
    Prov --> Weather["NOAA AWC METAR (providers/weather_provider.py)"]
    Prov --> SerpProv["SerpApi Wrapper (providers/serpapi_provider.py)"]

    Bridge --> Graph["LangGraph StateGraph (graph/workflow.py)"]
    Graph --> N1["Airport Node (agents/airport_agent.py)"]
    Graph --> N2["Flight Search Node (agents/flight_agent.py)"]
    Graph --> N3["Policy Retrieval Node (agents/policy_agent.py)"]
    Graph --> N4["Decision Node (agents/decision_agent.py)"]
    Graph --> N5["Validation Node (agents/validation_agent.py)"]
    Graph --> N6["Recovery Report Node"]

    N2 --> SerpApi["SerpApi Google Flights (tools/flight_api.py)"]
    N3 --> RAG["RAG Pipeline: Loader + Section Splitter + TF-IDF Embeddings + Retriever (rag/)"]
    RAG --> Docs["Policy Corpus (data/policies/*.txt)"]
    Chat --> N3
    Auth --> SQLite["SQLite Database (database/db.py -> data/aeroguard.db)"]
    Prefs --> SQLite
    Approval --> SQLite
```

---

## 2. LangGraph Multi-Agent Workflow Diagram

```mermaid
flowchart LR
    START((START)) --> Airport["01 | airport_node"]
    Airport -->|success=True| FlightSearch["02 | flight_search_node (bounded transient retries)"]
    Airport -->|success=False| END_FAIL((END: Airport Failure))

    FlightSearch -->|success=True| Policy["03 | policy_retrieval_node"]
    FlightSearch -->|success=False| END_SEARCH((END: Search Failure))

    Policy --> Decision["04 | decision_node"]
    Decision -->|success=True| Validation["05 | validation_node"]
    Decision -->|success=False| END_DEC((END: Ranking Failure))

    Validation -->|valid=True| Report["06 | report_node (approval_status=pending, booking_authorized=False)"]
    Validation -->|valid=False / FAIL| END_VAL((END: Validation Failure))

    Report --> END_OK((END: Human Approval Checkpoint))
```

---

## 3. SQLite Database Schema (`database/db.py`)

### Table: `passenger_preferences`
Stores passenger travel preferences only when `consent_granted = 1`.

| Column | Type | Notes |
| --- | --- | --- |
| `passenger_key` | `TEXT PRIMARY KEY` | Normalized email or identifier (lowercase) |
| `passenger_name` | `TEXT NOT NULL` | Display name |
| `email` | `TEXT NOT NULL` | Contact email |
| `consent_granted` | `INTEGER NOT NULL` | `1` when consent granted; writes without consent are rejected |
| `consent_timestamp` | `TEXT NOT NULL` | UTC ISO-8601 consent timestamp |
| `preferred_airlines` | `TEXT NOT NULL` | JSON array of carrier names |
| `preferred_departure_window` | `TEXT NOT NULL` | `""`, `"morning"`, `"afternoon"`, `"evening"`, or `"night"` |
| `max_budget` | `REAL` | Optional max fare cap in INR |
| `max_layovers` | `INTEGER` | Optional max stop limit |
| `preferred_cabin` | `TEXT NOT NULL` | `"Economy"`, `"Premium Economy"`, `"Business"`, or `"First"` |
| `accessibility_requirements` | `TEXT NOT NULL` | Free-text assistance notes |
| `updated_at` | `TEXT NOT NULL` | UTC ISO-8601 timestamp |

### Table: `recovery_approvals`
Persists explicit human approval decisions and enforces duplicate-approval blocking.

| Column | Type | Notes |
| --- | --- | --- |
| `case_id` | `TEXT PRIMARY KEY` | Unique recovery case ID (blocks duplicate approval) |
| `passenger_key` | `TEXT NOT NULL` | Normalized passenger key/email |
| `selected_flight_number` | `TEXT NOT NULL` | Approved flight code |
| `selected_airline` | `TEXT NOT NULL` | Carrier name |
| `search_fare` | `REAL` | Search fare shown at time of approval |
| `approval_status` | `TEXT NOT NULL` | `"approved"` |
| `booking_authorized` | `INTEGER NOT NULL` | `0` (`False` — no live airline booking API connected) |
| `approved_at` | `TEXT NOT NULL` | UTC ISO-8601 timestamp |
| `notes` | `TEXT NOT NULL` | Optional approval notes |

### Table: `users`
Stores unified RBAC accounts (`passenger`, `operator`, `admin`) with salted `bcrypt` password hashes and first-login flags.

| Column | Type | Notes |
| --- | --- | --- |
| `user_id` | `TEXT PRIMARY KEY` | Unique account identifier |
| `username` | `TEXT UNIQUE NOT NULL` | Case-insensitive login username |
| `email` | `TEXT UNIQUE NOT NULL` | Account email address |
| `full_name` | `TEXT NOT NULL` | Display name |
| `role` | `TEXT NOT NULL` | Backend-enforced role (`passenger`, `operator`, `admin`) |
| `password_hash` | `TEXT NOT NULL` | `bcrypt` salted hash |
| `is_active` | `INTEGER NOT NULL` | `1` when active |
| `has_completed_first_login` | `INTEGER NOT NULL` | Controls full vs. shortened Smart Cinematic Login |
| `preferred_airport` | `TEXT NOT NULL` | Persisted 3-letter IATA hub (e.g., `DEL`) |
| `created_at` | `TEXT NOT NULL` | UTC ISO-8601 timestamp |
| `last_login_at` | `TEXT NOT NULL` | UTC ISO-8601 timestamp |

### Table: `user_ui_preferences`
Stores per-user visual and Command Center layout preferences (`theme` defaults to `"light"`, `reduced_motion`, `cinematic_enabled`, and JSON `dashboard_layout`).

### Table: `audit_events`
Records authentication, RBAC role updates, provider/layout actions, and recovery events with `event_id`, `actor_user_id`, `actor_role`, `event_type`, `target`, `details_json`, and `created_at`.

---

## 4. Core Module & Internal API Reference

### `agents/airport_agent.py`
- `find_airport(location: str) -> dict` — Resolves 3-letter IATA codes, city overrides, exact/partial airport names, and returns structured `suggestions` on ambiguous matches.

### `tools/flight_api.py` & `agents/flight_agent.py`
- `fetch_google_flights(origin, destination, departure_date, currency="INR", timeout=30) -> dict` — Validated SerpApi Google Flights client.
- `search_flights(origin, destination, departure_date, max_stops=None, max_price=None, preferred_airlines=None) -> dict` — Extracts segments, layovers, `waiting_time`, `hub_code`, filters invalid entries, and marks every itinerary `is_bookable_confirmed: False`.

### `rag/` & `agents/policy_agent.py`
- `load_policy_documents(policy_dir=None)` — Loads `.txt`/`.md` policy files with `official_urls` metadata.
- `split_documents(documents, chunk_size=160, overlap=30)` — Section-aware chunking preserving headings and URLs.
- `TfidfEmbeddings` & `PolicyRetriever` — Lightweight TF-IDF `(1, 2)`-gram cosine similarity search with minimum relevance cutoff.
- `PolicyAgent.investigate_policy(question, airline=None, disruption_type=None)` / `investigate_multiple_policies(questions, ...)` — Strict airline filtering, verbatim `retrieved_evidence`, `citations`, `missing_information`, and separated `generated_explanation`.

### `agents/decision_agent.py`
- `DecisionAgent.rank_flights(flights, priority="Balanced Option", selected_priorities=None, preferences=None, policy_result=None, custom_weights=None)` — Min-max normalized higher-is-better scoring (`0–100`) supporting all four presets individually or combined, `waiting_time`, passenger preferences, and verified policy eligibility.

### `agents/validation_agent.py`
- `ValidationAgent.validate_recommendation(flights, policy_result=None, mct_minutes=None, airport_mct=None)` — Returns overall and per-flight statuses (`PASS`, `WARNING`, `FAIL`, `REVIEW REQUIRED`), checking completeness, numeric bounds, airport-specific MCT/connections, policy citations, ranking consistency, and `bookable_confirmed: False`.

### `agents/chat_agent.py`
- `RecoveryChatAgent.respond(user_message, case=None)` — Grounded assistant handling disruption intake, alternatives, ranking breakdown, RAG-cited policy Q&A, validation explanation, approval guidance, and strict anti-booking-fabrication checks.

### `database/passenger_memory.py` & `database/approval_manager.py`
- `PassengerMemoryStore`: `save_preferences(..., consent_granted=...)`, `get_preferences`, `list_profiles`, `update_preferences`, `delete_preferences`, `to_decision_preferences`.
- `ApprovalManager`: `recheck_before_approval`, `record_approval` (enforces explicit confirmation, blocks `FAIL` flights and duplicate `case_id` approvals), `get_approval`, `list_approvals`.

### `tools/email_tool.py` & `utils/report_generator.py`
- `EmailNotificationService`: `send_recovery_recommendation`, `send_approval_status`, `send_recovery_update`, `send_booking_status` (refuses unless genuinely confirmed).
- `utils/report_generator.py`: `generate_case_markdown`, `generate_case_json`, `generate_cases_csv`, `compute_recovery_analytics`.

### `auth/auth_manager.py`, `providers/` & `ui/`
- `AuthManager`: `authenticate`, `register_passenger` (strictly `passenger`), `create_user_by_admin`, `update_user_role` (enforces `PermissionErrorRBAC`), `get_ui_preferences`, `save_ui_preferences`, and `audit_events` recording.
- `ProviderRegistry` (`providers/registry.py`): Coordinates `OpenSkyProvider` (`/states/all` OAuth2 or anonymous fallback), `SerpApiFlightProvider`, and `AviationWeatherProvider` (NOAA AWC METAR) with TTL caching, retries, `429` handling, and health tracking.
- `ui/` & `assets/cinematic/manifest.json`: `inject_design_system`, `render_top_navigation`, `render_top_operational_bar` (`ui/theme.py`), 16-stage `render_login_and_cinematic_experience` (`ui/cinematic_login.py`), `render_operations_command_center` (`ui/command_center.py`), and `render_geographic_map` / `search_airports_catalog` (`ui/maps.py`).
