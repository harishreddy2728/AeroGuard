
from rag.document_loader import load_policy_documents
from rag.text_splitter import split_documents

documents = load_policy_documents()

chunks = split_documents(documents)

print("\n===== AEROGUARD AI TEXT SPLITTER =====")

print("Total documents:", len(documents))
print("Total chunks:", len(chunks))

for chunk in chunks:

    print("\nSource:", chunk["source"])
    print("Chunk ID:", chunk["chunk_id"])
    print("Content preview:")
    print(chunk["content"][:200])
    print("-" * 50)
