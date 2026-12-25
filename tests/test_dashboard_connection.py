import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dashboard_integration import execute_recovery

print("\n===== TESTING DASHBOARD CONNECTION =====")

result = execute_recovery(
    origin="Mumbai",
    destination="Hyderabad",
    departure_date="2026-12-20",
    priority="Lowest Ticket Price",
    policy_question="What happens if an airline cancels a flight?"
)

print("\n===== WORKFLOW RESULT =====")
print("Success:", result.get("success"))
print("Available result fields:", list(result.keys()))

print("\n===== RANKED FLIGHTS =====")
flights = result.get("ranked_flights", [])
print("Number of ranked flights:", len(flights))

if flights:
    print("\nFirst flight data:")
    print(flights[0])
    print("\nFirst flight field names:")
    print(list(flights[0].keys()))

print("\n===== POLICY RESULT =====")
policy = result.get("policy_result", {})
print("Policy fields:", list(policy.keys()))

print("\n===== VALIDATION RESULT =====")
print(result.get("validation_result", {}))
