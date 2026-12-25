
from agents.orchestrator import AeroGuardOrchestrator

print("\n===== AEROGUARD AI - COMPLETE SYSTEM TEST =====")

# Initialize the complete system
system = AeroGuardOrchestrator()

# Get passenger details
print("\n===== PASSENGER FLIGHT DETAILS =====")

origin = input("Enter origin airport code (e.g. COK): ").strip().upper()
destination = input("Enter destination airport code (e.g. DEL): ").strip().upper()
departure_date = input("Enter departure date (YYYY-MM-DD): ").strip()

print("\nSelect passenger priority:")
print("1. Lowest Ticket Price")
print("2. Earliest Arrival")
print("3. Fewest Layovers")
print("4. Balanced Option")

choice = input("Enter your choice (1-4): ").strip()

priorities = {
    "1": "Lowest Ticket Price",
    "2": "Earliest Arrival",
    "3": "Fewest Layovers",
    "4": "Balanced Option"
}

priority = priorities.get(choice, "Balanced Option")

policy_question = input(
    "\nAsk a passenger policy question: "
).strip()

# Run all agents
print("\n===== RUNNING AEROGUARD AI AGENTS =====")

result = system.process_recovery_case(
    origin=origin,
    destination=destination,
    departure_date=departure_date,
    policy_question=policy_question,
    priority=priority
)

# Display results
if result["success"]:

    print("\n===== FLIGHT RECOVERY REPORT =====")

    print("Route:", result["origin"], "to", result["destination"])
    print("Departure Date:", result["departure_date"])
    print("Passenger Priority:", result["priority"])

    print("\nFlights Found:", result["total_flights_found"])
    print("Valid Flights:", result["total_valid_flights"])

    print("\n===== RANKED ALTERNATIVE FLIGHTS =====")

    for rank, flight in enumerate(
        result["ranked_flights"], start=1
    ):
        print(f"\nRank: {rank}")
        print("Airline:", flight["airline"])
        print("Flight:", flight["flight_number"])
        print("Departure:", flight["departure"])
        print("Arrival:", flight["arrival"])
        print("Price: ₹", flight["price"])
        print("Duration:", flight["duration"], "minutes")
        print("Stops:", flight["stops"])
        print("Decision Score:", flight["score"])

    print("\n===== POLICY INFORMATION =====")

    policy_result = result["policy_result"]

    if policy_result["success"]:
        for policy in policy_result["retrieved_policies"]:
            print("\nSource:", policy["source"])
            print("Similarity:", policy["similarity"])
            print("Information:", policy["content"])
    else:
        print("Policy retrieval:", policy_result["error"])

    print("\n===== VALIDATION REPORT =====")

    validation = result["validation_result"]

    print("Valid:", validation["valid"])

    for error in validation["errors"]:
        print("ERROR:", error)

    for warning in validation["warnings"]:
        print("WARNING:", warning)

    print("\nHuman Approval Required:",
          result["human_approval_required"])

    print("Booking Authorized:",
          result["booking_authorized"])

else:
    print("\n===== RECOVERY PROCESS FAILED =====")
    print("Stage:", result.get("stage"))
    print("Error:", result.get("error"))
