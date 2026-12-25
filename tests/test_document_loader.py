
from rag.document_loader import load_policy_documents

documents = load_policy_documents()

print("\n===== AEROGUARD AI DOCUMENT LOADER =====")

print("Total documents loaded:", len(documents))

for document in documents:
    print("\nDocument:", document["source"])
    print("Content length:", len(document["content"]), "characters")
    print("Preview:")
    print(document["content"][:200])
    print("-" * 50)
