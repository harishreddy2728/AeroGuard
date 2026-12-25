
from agents.policy_agent import PolicyAgent


def display_result(title, result):

    print("\n" + "=" * 65)
    print(title)
    print("=" * 65)

    print("Success:", result.get("success"))
    print("Airline:", result.get("airline"))
    print("Disruption:", result.get("disruption_type"))
    print("Category:", result.get("policy_category"))

    policies = result.get("retrieved_policies", [])

    print("\nRetrieved policy documents:", len(policies))

    for index, policy in enumerate(policies, start=1):

        print(f"\nPolicy {index}")
        print("Source:", policy.get("source"))
        print("Chunk:", policy.get("chunk_id"))
        print("Similarity:", policy.get("similarity"))
        print("Content:", policy.get("content", "")[:300])

    print("\nVerification required:",
          result.get("policy_verification", {}).get(
              "verification_required", True
          ))


def main():

    print("\nAEROGUARD AI - AIRLINE POLICY TESTING")

    agent = PolicyAgent()

    # TEST 1: Akasa Air
    akasa_result = agent.investigate_policy(
        "Am I eligible for a refund after my flight was cancelled?",
        airline="Akasa Air",
        disruption_type="airline_cancellation"
    )

    display_result("TEST 1 - AKASA AIR", akasa_result)

    # TEST 2: IndiGo
    indigo_result = agent.investigate_policy(
        "Am I eligible for a refund after my flight was cancelled?",
        airline="IndiGo",
        disruption_type="airline_cancellation"
    )

    display_result("TEST 2 - INDIGO", indigo_result)

    # TEST 3: No airline specified
    general_result = agent.investigate_policy(
        "What are my rights if I miss a connecting flight?"
    )

    display_result("TEST 3 - GENERAL PASSENGER RIGHTS", general_result)

    # TEST 4: Airline document filtering
    print("\n" + "=" * 65)
    print("AIRLINE FILTERING CHECK")
    print("=" * 65)

    indigo_sources = [
        policy.get("source", "").lower()
        for policy in indigo_result.get("retrieved_policies", [])
    ]

    akasa_sources = [
        policy.get("source", "").lower()
        for policy in akasa_result.get("retrieved_policies", [])
    ]

    wrong_airline_documents = [
        source for source in indigo_sources
        if "akasa" in source
    ]

    if wrong_airline_documents:
        print("FAILED: Akasa documents appeared in IndiGo results.")
        print(wrong_airline_documents)
    else:
        print("PASSED: No Akasa-specific documents in IndiGo results.")

    print("\nAkasa documents retrieved:", akasa_sources)
    print("IndiGo documents retrieved:", indigo_sources)

    print("\nPolicy testing completed.")


if __name__ == "__main__":
    main()
