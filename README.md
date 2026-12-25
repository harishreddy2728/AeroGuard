# AeroGuard AI â€” Intelligent Flight Cancellation Recovery Agent

AeroGuard AI is a production-oriented, multi-agent flight disruption recovery system built with **Python**, **LangGraph**, **TF-IDF RAG**, **SQLite**, and **Streamlit**. It helps passengers recover from airline cancellations, missed connections, and severe delays by finding alternative itineraries, retrieving cited airline and statutory passenger-rights policies, ranking options across passenger priorities, validating connection feasibility, and requiring explicit human approval before any booking action.

> **Important Scope & Safeguard Notice:**
> Flight options are retrieved from Google Flights search results via SerpApi and **do not confirm live seat inventory or bookable airline fares**. Policy explanations are grounded in local reference documents (`data/policies/`) and require verification against official carrier terms. Because no live airline ticketing/GDS booking API is connected, human approval records the passenger's selection locally and **never issues an automated ticket or confirmed PNR**.

---

## Key Capabilities

- **Airport Resolution (`agents/airport_agent.py`)**: Resolves IATA codes, city names, overrides, and ambiguous airport queries with structured suggestions via `airportsdata`.
- **Flight Search & Connection Analysis (`tools/flight_api.py`, `agents/flight_agent.py`)**: Searches alternative flights via SerpApi Google Flights, extracts multi-segment layovers and total waiting time, filters invalid entries, and labels all results as unconfirmed search results.
- **Policy RAG & Research (`rag/`, `agents/policy_agent.py`)**: Section-aware chunking and TF-IDF + cosine similarity retrieval over policy documents, isolating carrier-specific files, citing official URLs, flagging missing airline coverage, and separating verbatim excerpts from generated summaries.
- **Multi-Criteria Decision Agent (`agents/decision_agent.py`)**: Evaluates price, duration, stops, arrival time, layover waiting time, consented passenger preferences, and verified policy eligibility across `Lowest Ticket Price`, `Earliest Arrival`, `Fewest Layovers`, `Balanced Option`, combined priorities, or custom weightsâ€”with monotonic `0â€“100` higher-is-better scoring.
- **Validation Agent (`agents/validation_agent.py`)**: Audits completeness, price/duration/stop bounds, airport-specific Minimum Connection Time (MCT), policy evidence, and ranking consistency, outputting clear `PASS`, `WARNING`, `FAIL`, and `REVIEW REQUIRED` statuses.
- **LangGraph Orchestration (`graph/`)**: Coordinates the 6-node recovery pipeline (`airport â†’ flight_search â†’ policy â†’ decision â†’ validation â†’ report`) with conditional routing, bounded transient search retries, per-node execution telemetry, and approval checkpoints.
- **Consent-Gated Preference Memory (`database/passenger_memory.py`)**: Stores, views, updates, and deletes passenger preferences in SQLite only after explicit consent.
- **Interactive Recovery Assistant (`agents/chat_agent.py`)**: Explains rankings, alternatives, validation warnings, policy citations, and approval steps while strictly refusing to fabricate booking confirmations.
- **Approval Safeguards & Notifications (`database/approval_manager.py`, `tools/email_tool.py`)**: Performs pre-approval rechecks, prevents accidental duplicate approvals in SQLite, and sends configurable SMTP email notifications (or safe local previews when SMTP is unconfigured).
- **Unified Authentication & Role-Based Portals (`auth/auth_manager.py`, `app.py`, `ui/portals.py`)**: Backend-enforced RBAC routing users across **Passenger Portal**, **Airport Operations Command Center**, and **Administrator Portal** using `bcrypt` password hashing and SQLite `audit_events` logging.
- **Smart Cinematic Airport Login (`ui/cinematic_login.py`, `assets/cinematic/manifest.json`)**: 16-stage international passenger departure-to-landing experience supporting lazy-loaded local video/poster assets, sound toggle, `Skip` / `Replay Cinematic`, concurrent sign-in, shortened repeat-login welcome, and an honest motion-graphics fallback.
- **Light Airport Glass Theme & Command Center (`ui/theme.py`, `ui/command_center.py`)**: Light Airport Glass default theme (with Dark Avionics toggle), reduced-motion setting, top horizontal navigation bar, live operational metrics, customizable panel layout (`move` / `resize` / `hide` / `save` / `restore`), and audit timeline.
- **Global Flight Tracking & Live Multi-Provider Feeds (`ui/maps.py`, `providers/`)**: `Light Geographical Map` (Carto), `Satellite Map` (Esri World Imagery), and interactive Three.js `Interactive 3D Globe` across `Global Map`, `India Map` (`DEL`, `BOM`, `BLR`, `HYD`, `COK`), and searchable `Individual Airport` views powered by `OpenSkyProvider`, `SerpApiFlightProvider`, `AviationWeatherProvider` (NOAA AWC METAR), and `ProviderRegistry` with TTL caching, retries, `429` handling, and health monitoring.

For full diagrams, SQLite schema, and internal API docs, see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Project Structure

```text
Flight_Cancellation_Recovery_AI/
â”œâ”€â”€ app.py                        # Unified RBAC router, Passenger Portal & AI Recovery workspace
â”œâ”€â”€ dashboard_integration.py      # Bridge from UI to LangGraph workflow
â”œâ”€â”€ auth/
â”‚   â””â”€â”€ auth_manager.py           # bcrypt RBAC auth, UI preferences & audit_events
â”œâ”€â”€ providers/
â”‚   â”œâ”€â”€ base.py                   # FlightDataProvider TTL cache, retries & health monitor
â”‚   â”œâ”€â”€ opensky_provider.py       # OpenSky Network /states/all OAuth2 & anonymous client
â”‚   â”œâ”€â”€ serpapi_provider.py       # SerpApi Google Flights provider wrapper
â”‚   â”œâ”€â”€ weather_provider.py       # NOAA AWC keyless METAR weather provider
â”‚   â””â”€â”€ registry.py               # Multi-provider orchestration, fallback & freshness tracking
â”œâ”€â”€ ui/
â”‚   â”œâ”€â”€ theme.py                  # Light Airport Glass / Dark themes, top nav & top operational bar
â”‚   â”œâ”€â”€ cinematic_login.py        # 16-stage Smart Cinematic Airport Login & fallback renderer
â”‚   â”œâ”€â”€ command_center.py         # Customizable Airport Operations Command Center
â”‚   â”œâ”€â”€ maps.py                   # Light Map, Satellite Map, 3D Globe & airport search catalog
â”‚   â””â”€â”€ portals.py                # Global Flights, Airports, Flight Monitoring, Admin & Settings views
â”œâ”€â”€ assets/cinematic/
â”‚   â””â”€â”€ manifest.json             # 16-stage cinematic media & fallback manifest
â”œâ”€â”€ agents/
â”‚   â”œâ”€â”€ airport_agent.py          # Airport & IATA resolution + disambiguation
â”‚   â”œâ”€â”€ flight_agent.py           # Flight parsing, filtering & connection analysis
â”‚   â”œâ”€â”€ policy_agent.py           # Evidence-grounded airline & statutory policy agent
â”‚   â”œâ”€â”€ decision_agent.py         # Multi-criteria flight scoring & ranking
â”‚   â”œâ”€â”€ validation_agent.py       # Flight, MCT, policy & consistency validation
â”‚   â”œâ”€â”€ chat_agent.py             # Grounded recovery chat assistant
â”‚   â””â”€â”€ orchestrator.py           # Standalone sequential orchestrator
â”œâ”€â”€ graph/
â”‚   â”œâ”€â”€ state.py                  # AeroGuardState TypedDict & execution_trace reducer
â”‚   â”œâ”€â”€ nodes.py                  # 6 LangGraph nodes with retries & telemetry
â”‚   â”œâ”€â”€ edges.py                  # Conditional failure routing
â”‚   â””â”€â”€ workflow.py               # StateGraph compilation & checkpointer support
â”œâ”€â”€ rag/
â”‚   â”œâ”€â”€ document_loader.py        # Policy loader + official URL/metadata extraction
â”‚   â”œâ”€â”€ text_splitter.py          # Section-aware policy chunker
â”‚   â”œâ”€â”€ embeddings.py             # Lightweight TF-IDF n-gram embeddings
â”‚   â””â”€â”€ retriever.py              # Cosine similarity retriever with min_score cutoff
â”œâ”€â”€ database/
â”‚   â”œâ”€â”€ db.py                     # SQLite init (users, user_ui_preferences, audit_events, memory, approvals)
â”‚   â”œâ”€â”€ passenger_memory.py       # Consent-gated preference CRUD
â”‚   â””â”€â”€ approval_manager.py       # Pre-approval recheck & duplicate-approval guard
â”œâ”€â”€ tools/
â”‚   â”œâ”€â”€ flight_api.py             # SerpApi Google Flights client
â”‚   â””â”€â”€ email_tool.py             # Configurable SMTP notification service
â”œâ”€â”€ utils/
â”‚   â”œâ”€â”€ ranking.py                # Shared duration/fare/breakdown formatters
â”‚   â””â”€â”€ report_generator.py       # Markdown, JSON, CSV exports & analytics
â”œâ”€â”€ data/policies/                # Airline & India DGCA/MoCA policy references
â”œâ”€â”€ tests/                        # Automated unit & E2E tests (*_unit.py)
â”œâ”€â”€ docs/ARCHITECTURE.md          # Mermaid diagrams, DB schema & API docs
â”œâ”€â”€ .streamlit/config.toml        # Streamlit dark theme & server security config
â”œâ”€â”€ .env.example                  # Environment variable template
â”œâ”€â”€ .gitignore
â”œâ”€â”€ Dockerfile
â”œâ”€â”€ pytest.ini
â””â”€â”€ requirements.txt
```

---

## Setup & Installation (Windows PowerShell)

1. **Create and activate the virtual environment:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
2. **Install dependencies:**
   ```powershell
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
3. **Configure environment variables:**
   Copy `.env.example` to `.env` and fill in your local values (never commit `.env`):
   ```powershell
   Copy-Item .env.example .env
   ```
   - `AEROGUARD_PASSENGER_PASSWORD`, `AEROGUARD_OPERATOR_PASSWORD`, `AEROGUARD_ADMIN_PASSWORD` *(optional bootstrap overrides)*: Local development passwords for role portals (`AEROGUARD_PASSWORD` also remains supported for compatibility).
   - `SERPAPI_API_KEY`: Free-tier key from [SerpApi](https://serpapi.com/) for Google Flights search.
   - `OPENSKY_CLIENT_ID`, `OPENSKY_CLIENT_SECRET` *(optional)*: OAuth2 client credentials for [OpenSky Network](https://opensky-network.org/) live aircraft state vectors (anonymous fallback has stricter limits).
   - `SMTP_*` *(optional)*: SMTP host/port/credentials if you want real email delivery instead of safe message previews.

---

## Running the Application & Tests

### Launch the Streamlit Dashboard
```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

### Run the Automated Test Suite
`pytest.ini` discovers all automated unit, integration, end-to-end, and Streamlit `AppTest` smoke tests (`tests/*_unit.py`):
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
Verified test suite status: **97 passed** across:
- `tests/test_decision_agent_unit.py` (18 tests)
- `tests/test_validation_agent_unit.py` (12 tests)
- `tests/test_workflow_unit.py` (9 tests)
- `tests/test_rag_policy_unit.py` (10 tests)
- `tests/test_airport_and_flight_unit.py` (9 tests)
- `tests/test_passenger_memory_unit.py` (5 tests)
- `tests/test_chat_agent_unit.py` (8 tests)
- `tests/test_approval_and_email_unit.py` (8 tests)
- `tests/test_reporting_and_utils_unit.py` (4 tests)
- `tests/test_auth_and_rbac_unit.py` (4 tests)
- `tests/test_providers_unit.py` (3 tests)
- `tests/test_platform_transformation_unit.py` (5 tests)
- `tests/test_end_to_end_unit.py` (2 tests: full E2E recovery journey + Streamlit smoke boot)

---

## Deployment

### Option 1: Streamlit Community Cloud (Free Tier)
1. Push the repository to GitHub (`.gitignore` excludes `.env`, `.venv/`, and `*.db`).
2. Create a new app on Streamlit Community Cloud pointing to `app.py`.
3. Add `AEROGUARD_PASSWORD`, `SERPAPI_API_KEY`, and optional `SMTP_*` variables under **Settings â†’ Secrets**.

### Option 2: Docker
```powershell
docker build -t aeroguard-ai .
docker run -p 8501:8501 --env-file .env aeroguard-ai
```

### Capturing Dashboard Screenshots for GitHub
Run `streamlit run app.py`, open `http://localhost:8501`, log in, and save screenshots of **Dashboard**, **New Recovery Case**, **Recovery Assistant**, and **Passenger Preferences** into `docs/screenshots/` before pushing to GitHub.

---

## Known Limitations
- **No Live Airline Ticketing / GDS API:** SerpApi returns public flight search results; seat inventory, real-time rebooking eligibility, and PNR issuance require an authorized airline/GDS partner API.
- **Policy Knowledge Scope:** Local policy files currently cover Akasa Air, IndiGo, and India MoCA/DGCA passenger rights; queries for other airlines transparently flag missing carrier-specific documentation.

---

## Resume Project Description

> **AeroGuard AI â€” Intelligent Multi-Agent Flight Cancellation RecoverySystem**
> Architected and built an end-to-end multi-agent disruption recovery platform using **Python, LangGraph, TF-IDF RAG, SQLite, and Streamlit**. Designed a 6-node stateful LangGraph workflow coordinating airport disambiguation, SerpApi Google Flights search with bounded transient retries and connection analysis, section-aware RAG policy retrieval with source citations, normalized multi-criteria ranking, and MCT/policy validation (`PASS`/`WARNING`/`FAIL`/`REVIEW REQUIRED`). Implemented consent-gated SQLite preference memory, persistent human-approval safeguards blocking duplicate approvals and unconfirmed booking claims, configurable SMTP notifications, Markdown/JSON/CSV report exports, and an 85-test automated `pytest` + Streamlit `AppTest` verification suite.
