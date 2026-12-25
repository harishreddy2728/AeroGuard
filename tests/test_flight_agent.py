
from agents.flight_agent import search_flights

print("\n===== AEROGUARD AI FLIGHT SEARCH TEST =====\n")

origin = input("Enter departure airport code (e.g. DEL): ")
destination = input("Enter destination airport code (e.g. BOM): ")
departure_date = input("Enter departure date (YYYY-MM-DD): ")

print("\nSearching for flights...\n")

result = search_flights(origin, destination, departure_date)

if result["success"]:
    flights = result["flights"]

    if not flights:
        print("No flight results were returned.")
    else:
        for index, flight in enumerate(flights, start=1):
            print(f"\nFlight {index}")
            print("Airline:", flight["airline"])
            print("Flight Number:", flight["flight_number"])
            print("Departure:", flight["departure"])
            print("Arrival:", flight["arrival"])
            print("Duration (minutes):", flight["duration"])
            print("Stops:", flight["stops"])
            print("Price:", flight["price"])

else:
    print("Search failed:", result["error"])
