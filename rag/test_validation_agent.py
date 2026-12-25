
from agents.validation_agent import ValidationAgent

agent = ValidationAgent()

flights = [
    {
        "airline": "IndiGo",
        "price": 8000,
        "duration": 180,
        "stops": 0
    },
    {
        "airline": "Air India",
        "price": 6500,
        "duration": 300,
        "stops": 1
    }
]

policy_result = {
    "success": True,
    "retrieved_policies": [
        {
            "source": "india_passenger_rights.txt",
            "content": "Passenger cancellation rights."
        }
    ]
}

result = agent.validate_recommendation(
    flights,
    policy_result
)

print("\n===== AEROGUARD VALIDATION REPORT =====")

print("Valid:", result["valid"])
print("Errors:", result["errors"])
print("Warnings:", result["warnings"])

print(
    "Human Approval Required:",
    result["human_approval_required"]
)

print(
    "Booking Authorized:",
    result["booking_authorized"]
)
