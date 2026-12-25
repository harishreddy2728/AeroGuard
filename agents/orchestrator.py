
from agents.flight_agent import search_flights
from agents.airport_agent import find_airport
from agents.policy_agent import PolicyAgent
from agents.decision_agent import DecisionAgent
from agents.validation_agent import ValidationAgent


class AeroGuardOrchestrator:

    def __init__(self):
        print("Initializing AeroGuard AI System...")

        self.policy_agent = PolicyAgent()
        self.decision_agent = DecisionAgent()
        self.validation_agent = ValidationAgent()

        print("AeroGuard AI System initialized successfully!")

    def process_recovery_case(
        self,
        origin,
        destination,
        departure_date,
        policy_question,
        priority="Balanced Option"
    ):

        # STEP 1: Identify origin airport
        origin_result = find_airport(origin)

        if not origin_result["success"]:
            return {
                "success": False,
                "stage": "Airport Identification",
                "error": origin_result["error"]
            }

        # STEP 2: Identify destination airport
        destination_result = find_airport(destination)

        if not destination_result["success"]:
            return {
                "success": False,
                "stage": "Airport Identification",
                "error": destination_result["error"]
            }

        origin_code = origin_result["code"]
        destination_code = destination_result["code"]

        if origin_code == destination_code:
            return {
                "success": False,
                "stage": "Airport Identification",
                "error": "Origin and destination airports must be different."
            }

        print(
            f"\nAirport identified: {origin_code} to {destination_code}"
        )

        # STEP 3: Search alternative flights
        flight_result = search_flights(
            origin_code,
            destination_code,
            departure_date
        )

        if not flight_result.get("success"):
            return {
                "success": False,
                "stage": "Flight Search",
                "error": flight_result.get("error")
            }

        all_flights = flight_result.get("flights", [])

        if not all_flights:
            return {
                "success": False,
                "stage": "Flight Search",
                "error": "No alternative flights were found."
            }

        # STEP 4: Retrieve passenger policies
        policy_result = self.policy_agent.investigate_policy(
            policy_question
        )

        # STEP 5: Validate individual flight information
        valid_flights = []
        rejected_flights = []

        for flight in all_flights:

            try:
                required_fields = [
                    flight.get("airline"),
                    flight.get("price"),
                    flight.get("duration"),
                    flight.get("stops")
                ]

                if any(value is None for value in required_fields):
                    raise ValueError("Missing flight information")

                price = float(flight["price"])
                duration = float(flight["duration"])
                stops = int(flight["stops"])

                if price <= 0 or duration <= 0 or stops < 0:
                    raise ValueError("Invalid flight values")

                valid_flights.append(flight)

            except (ValueError, TypeError):
                rejected_flights.append({
                    "flight": flight,
                    "reason": "Missing or invalid flight information"
                })

        if not valid_flights:
            return {
                "success": False,
                "stage": "Flight Validation",
                "error": "No flights with valid information are available.",
                "rejected_flights": rejected_flights,
                "policy_result": policy_result
            }

        # STEP 6: Rank alternative flights
        ranked_flights = self.decision_agent.rank_flights(
            valid_flights,
            priority
        )

        # STEP 7: Validate final recommendations
        validation_result = self.validation_agent.validate_recommendation(
            ranked_flights,
            policy_result
        )

        # STEP 8: Generate final recovery report
        return {
            "success": True,

            "origin": origin_code,
            "origin_name": origin_result.get("name", origin_code),

            "destination": destination_code,
            "destination_name": destination_result.get(
                "name", destination_code
            ),

            "departure_date": departure_date,
            "priority": priority,

            "total_flights_found": len(all_flights),
            "total_valid_flights": len(valid_flights),

            "rejected_flights": rejected_flights,
            "ranked_flights": ranked_flights,

            "policy_result": policy_result,
            "validation_result": validation_result,

            "human_approval_required": True,
            "booking_authorized": False
        }
