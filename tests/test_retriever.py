
from rag.document_loader import load_policy_documents
from rag.text_splitter import split_documents
from rag.retriever import PolicyRetriever

# Load documents
documents = load_policy_documents()

# Split documents
chunks = split_documents(documents)

# Create retriever
retriever = PolicyRetriever(chunks)

print("\n===== AEROGUARD AI POLICY RETRIEVER =====")

question = input("\nAsk a passenger policy question: ")

results = retriever.search(question, top_k=3)

print("\n===== RETRIEVED POLICY INFORMATION =====")

for result in results:

    print("\nSource:", result["source"])
    print("Chunk ID:", result["chunk_id"])
    print("Similarity:", round(result["score"], 3))
    print("Content:")
    print(result["content"])
    print("-" * 60)
