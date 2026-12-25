
from agents.decision_agent import DecisionAgent

agent = DecisionAgent()

# Sample flight data for testing
flights = [
    {
        "airline": "IndiGo",
        "flight_number": "6E101",
        "price": 8000,
        "duration": 180,
        "stops": 0
    },
    {
        "airline": "Air India",
        "flight_number": "AI202",
        "price": 6500,
        "duration": 300,
        "stops": 1
    },
    {
        "airline": "Akasa Air",
        "flight_number": "QP303",
        "price": 9000,
        "duration": 120,
        "stops": 0
    }
]

print("\n===== AEROGUARD DECISION AGENT =====")

priority = input(
    "Enter passenger priority "
    "(Lowest Ticket Price / Earliest Arrival / "
    "Fewest Layovers / Balanced Option): "
)

results = agent.rank_flights(flights, priority)

print("\n===== RANKED FLIGHTS =====")

for rank, flight in enumerate(results, start=1):

    print(f"\nRank: {rank}")
    print("Airline:", flight["airline"])
    print("Flight:", flight["flight_number"])
    print("Price: ₹", flight["price"])
    print("Duration:", flight["duration"], "minutes")
    print("Stops:", flight["stops"])
    print("Decision Score:", round(flight["score"], 2))
