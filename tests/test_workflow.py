
import sys
from pathlib import Path

# Add the main project directory to Python's import path.
sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1])
)

from graph.workflow import build_workflow


# =====================================================
# AEROGUARD AI - WORKFLOW TEST
# =====================================================

print("\n" + "=" * 60)
print("             AEROGUARD AI - WORKFLOW TEST")
print("=" * 60)


# =====================================================
# 1. BUILD WORKFLOW
# =====================================================

app = build_workflow()

print("\nLangGraph workflow created successfully!")


# =====================================================
# 2. PASSENGER INPUTS
# =====================================================

origin = input("\nEnter departure city: ").strip()

destination = input("Enter destination city: ").strip()

departure_date = input(
    "Enter departure date (YYYY-MM-DD): "
).strip()


# =====================================================
# 3. MULTIPLE FLIGHT PRIORITIES
# =====================================================

print("\n===== SELECT FLIGHT PRIORITIES =====")

print("You can select multiple priorities.")
print("Example: 1,2,3")

priority_options = {
    "1": "Lowest Ticket Price",
    "2": "Earliest Arrival",
    "3": "Fewest Layovers",
    "4": "Balanced Option"
}

for number, option in priority_options.items():
    print(f"{number}. {option}")

choices = input(
    "\nEnter priorities separated by commas: "
).strip()

selected_priorities = list(dict.fromkeys(
    priority_options[item.strip()]
    for item in choices.split(",")
    if item.strip() in priority_options
))

if not selected_priorities:
    selected_priorities = ["Balanced Option"]

print("\nSelected priorities:")

for item in selected_priorities:
    print("-", item)


# =====================================================
# 4. MULTIPLE POLICY QUESTIONS
# =====================================================

print("\n===== SELECT POLICY QUESTIONS =====")

print("You can select multiple questions.")
print("Example: 1,2,4")

policy_questions = {

    "1": "What happens if an airline cancels my flight?",

    "2": "Am I eligible for a refund?",

    "3": "Can I get an alternative flight?",

    "4": "What compensation can I receive for a cancelled flight?",

    "5": "What happens if my flight is delayed?",

    "6": "What are my rights if I miss a connecting flight?",

    "7": "What assistance should the airline provide?"
}

for number, question in policy_questions.items():
    print(f"{number}. {question}")

print("8. Enter my own question")

question_choices = input(
    "\nEnter question numbers separated by commas: "
).strip()

selected_questions = []

for item in question_choices.split(","):

    item = item.strip()

    if item in policy_questions:

        question = policy_questions[item]

        if question not in selected_questions:
            selected_questions.append(question)

    elif item == "8":

        custom_question = input(
            "\nEnter your custom policy question: "
        ).strip()

        if (
            custom_question
            and custom_question not in selected_questions
        ):
            selected_questions.append(custom_question)


if not selected_questions:
    selected_questions = [policy_questions["1"]]


print("\nSelected policy questions:")

for question in selected_questions:
    print("-", question)


# =====================================================
# 5. INITIAL WORKFLOW STATE
# =====================================================

# DecisionAgent combines all selected priorities.
# policy_retrieval_node processes each question separately.

priority = selected_priorities[0]

policy_question = "\n".join(selected_questions)

initial_state = {

    "origin": origin,

    "destination": destination,

    "departure_date": departure_date,

    "priority": priority,

    "selected_priorities": selected_priorities,

    "policy_question": policy_question,

    "selected_policy_questions": selected_questions,

    "success": True,

    "human_approval_required": True,

    "booking_authorized": False
}


# =====================================================
# 6. EXECUTE LANGGRAPH WORKFLOW
# =====================================================

print("\n===== EXECUTING LANGGRAPH WORKFLOW =====")

try:

    result = app.invoke(initial_state)

    if not result.get("success"):

        print("\n===== WORKFLOW FAILED =====")

        print("Stage:", result.get("failed_stage"))

        print("Error:", result.get("error"))

    else:

        report = result.get("recovery_report", {})

        if not report:

            print("\nRecovery report was not generated.")

            raise RuntimeError(
                "Workflow completed without a recovery report."
            )


        # =================================================
        # 7. RECOVERY REPORT HEADER
        # =================================================

        print("\n" + "=" * 60)

        print("             AEROGUARD AI RECOVERY REPORT")

        print("=" * 60)


        # =================================================
        # 8. ROUTE INFORMATION
        # =================================================

        route = report.get("route", {})

        print("\n===== ROUTE INFORMATION =====")

        print(
            "Origin:",
            route.get("origin", result.get("origin_name"))
        )

        print(
            "Destination:",
            route.get("destination", result.get("destination_name"))
        )

        print(
            "Departure Date:",
            route.get("departure_date", departure_date)
        )


        # =================================================
        # 9. SELECTED FLIGHT PRIORITIES
        # =================================================

        print("\n===== SELECTED FLIGHT PRIORITIES =====")

        for item in selected_priorities:
            print("-", item)

        print(
            "Active ranking priority:",
            priority
        )


        # =================================================
        # 10. FLIGHT SUMMARY
        # =================================================

        summary = report.get("flight_summary", {})

        print("\n===== FLIGHT SUMMARY =====")

        print(
            "Total Flights Found:",
            summary.get("total_flights_found", 0)
        )

        print(
            "Valid Flights:",
            summary.get("valid_flights", 0)
        )

        print(
            "Rejected Flights:",
            summary.get("rejected_flights", 0)
        )

        print(
            "Ranked Flights:",
            summary.get("ranked_flights", 0)
        )


        # =================================================
        # 11. BEST FLIGHT RECOMMENDATION
        # =================================================

        recommended = report.get("recommended_flight")

        print("\n===== BEST FLIGHT RECOMMENDATION =====")

        if recommended:

            print(
                "Rank:",
                recommended.get("rank", 1)
            )

            print(
                "Airline:",
                recommended.get("airline")
            )

            print(
                "Flight:",
                recommended.get("flight_number")
            )

            print(
                "Departure:",
                recommended.get("departure")
            )

            print(
                "Arrival:",
                recommended.get("arrival")
            )

            print(
                "Price: ₹",
                recommended.get("price")
            )

            print(
                "Duration:",
                recommended.get("duration"),
                "minutes"
            )

            print(
                "Stops:",
                recommended.get("stops")
            )

            print(
                "Score:",
                recommended.get("score")
            )

            print(
                "Recommendation Reason:",
                recommended.get(
                    "recommendation_reason",
                    "Not available"
                )
            )

            if recommended.get("score_breakdown") is not None:

                print(
                    "Score Breakdown:",
                    recommended.get("score_breakdown")
                )

            if recommended.get("suitability_warnings"):

                print(
                    "Warnings:",
                    recommended.get("suitability_warnings")
                )

        else:

            print("No recommended flight available.")


        # =================================================
        # 12. ALTERNATIVE FLIGHTS
        # =================================================

        print("\n===== ALTERNATIVE FLIGHTS =====")

        alternatives = report.get("alternative_flights", [])

        if alternatives:

            for index, flight in enumerate(alternatives, start=2):

                print(
                    f"\nRank: {flight.get('rank', index)}"
                )

                print(
                    "Airline:",
                    flight.get("airline")
                )

                print(
                    "Flight:",
                    flight.get("flight_number")
                )

                print(
                    "Departure:",
                    flight.get("departure")
                )

                print(
                    "Arrival:",
                    flight.get("arrival")
                )

                print(
                    "Price: ₹",
                    flight.get("price")
                )

                print(
                    "Duration:",
                    flight.get("duration"),
                    "minutes"
                )

                print(
                    "Stops:",
                    flight.get("stops")
                )

                print(
                    "Score:",
                    flight.get("score")
                )

        else:

            print("No alternative flights available.")


        # =================================================
        # 13. POLICY QUESTIONS
        # =================================================

        print("\n===== SELECTED POLICY QUESTIONS =====")

        for question in selected_questions:
            print("-", question)


        # =================================================
        # 14. INDIVIDUAL POLICY QUESTION RESULTS
        # =================================================

        print("\n===== INDIVIDUAL POLICY RESULTS =====")

        question_results = report.get(
            "policy_question_results", []
        )

        if question_results:

            for item in question_results:

                print("\nQuestion:", item.get("question"))

                print(
                    "Retrieval Successful:",
                    item.get("success")
                )

                print(
                    "Message:",
                    item.get("message", "")
                )

                if item.get("error"):
                    print("Error:", item.get("error"))

                print(
                    "Retrieved Chunks:",
                    len(item.get("retrieved_policies", []))
                )

        else:

            print("No individual policy results available.")


        # =================================================
        # 15. POLICY REFERENCES
        # =================================================

        print("\n===== POLICY REFERENCES =====")

        policy_references = report.get(
            "policy_references", []
        )

        if policy_references:

            for item in policy_references:

                print("\nSource:", item.get("source"))

                print(
                    "Chunk ID:",
                    item.get("chunk_id")
                )

                print(
                    "Similarity:",
                    item.get("similarity")
                )

                print(
                    "Related Question:",
                    item.get("question")
                )

                print(
                    "Matched Questions:",
                    item.get("matched_questions", [])
                )

                print(
                    "Information:",
                    item.get("content")
                )

                print("-" * 50)

        else:

            print("No policy references retrieved.")


        print(
            "\nPolicy Retrieval Successful:",
            report.get("policy_status", False)
        )

        print(
            "Policy Verification Required:",
            report.get("policy_verification_required", True)
        )


        # =================================================
        # 16. VALIDATION RESULTS
        # =================================================

        print("\n===== VALIDATION RESULTS =====")

        validation = report.get("validation", {})

        print(
            "Valid:",
            validation.get("valid")
        )

        print(
            "Errors:",
            validation.get("errors")
        )

        print(
            "Warnings:",
            validation.get("warnings")
        )


        # =================================================
        # 17. HUMAN APPROVAL
        # =================================================

        print("\n===== HUMAN APPROVAL =====")

        print(
            "Human Approval Required:",
            report.get("human_approval_required", True)
        )

        print(
            "Booking Authorized:",
            report.get("booking_authorized", False)
        )

        print(
            "Booking Status:",
            report.get(
                "booking_status",
                "Not booked - awaiting human approval"
            )
        )


        # =================================================
        # 18. REPORT COMPLETION
        # =================================================

        print("\n" + "=" * 60)

        print("          RECOVERY REPORT GENERATION COMPLETE")

        print("=" * 60)


except Exception as error:

    print("\n===== WORKFLOW ERROR =====")

    print(type(error).__name__, ":", error)
