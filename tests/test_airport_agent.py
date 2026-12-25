
from agents.airport_agent import find_airport

print("===== AEROGUARD AIRPORT SEARCH =====")

while True:

    location = input(
        "\nEnter city, airport name or IATA code (exit to stop): "
    ).strip()

    if location.lower() == "exit":
        break

    result = find_airport(location)

    if result["success"]:

        print("\nAirport found!")
        print("Airport:", result["name"])
        print("City:", result["city"])
        print("Country:", result["country"])
        print("IATA Code:", result["code"])

    else:
        print("\n", result["error"])
