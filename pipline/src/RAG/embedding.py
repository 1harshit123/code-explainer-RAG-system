import os
from collections import Counter
from typing import Any

import chromadb
from chromadb.utils import embedding_functions


# ---------------------------------------------------------
# 1. Embedding configuration
# ---------------------------------------------------------

GLOBAL_EMBEDDING_ENGINE = embedding_functions.DefaultEmbeddingFunction()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

VECTOR_PATH = os.getenv("CHROMA_PATH") or os.path.abspath(
    os.path.join(BASE_DIR, "../../vector_store")
)

UPSERT_BATCH_SIZE = 256


# ---------------------------------------------------------
# 2. Metadata helpers
# ---------------------------------------------------------

def _to_string(value: Any, default: str = "") -> str:
    """Convert a value into a Chroma-compatible string."""

    if value is None:
        return default

    return str(value)


def _to_string_list(value: Any) -> str:
    """Convert lists such as decorators and calls into strings."""

    if value is None:
        return ""

    if isinstance(value, (list, tuple, set)):
        return ", ".join(str(item) for item in value)

    return str(value)


def _build_metadata(chunk: dict) -> dict:
    """
    Build searchable metadata for a code chunk.
    """

    filepath = _to_string(
        chunk.get("filepath"),
        "unknown"
    )

    return {
        "doc_type": "code_symbol",
        "language": _to_string(chunk.get("language"), "python"),
        "name": _to_string(chunk.get("name"), "unknown"),
        "type": _to_string(chunk.get("type"), "unknown"),
        "parent_class": _to_string(chunk.get("parent_class"), "None"),
        "parent_scope": _to_string(chunk.get("parent_scope"), "None"),

        # Store both complete path and filename.
        "filepath": filepath,
        "filename": os.path.basename(filepath),

        "start_line": int(chunk.get("start_line", 0)),
        "end_line": int(chunk.get("end_line", 0)),
        "signature": _to_string(chunk.get("signature")),
        "docstring": _to_string(chunk.get("docstring")),
        "decorators": _to_string_list(chunk.get("decorators")),
        "calls": _to_string_list(chunk.get("calls")),
    }


# ---------------------------------------------------------
# 3. Main embedding function
# ---------------------------------------------------------

def chunk_embedding(
    collection_slug: str,
    chunks: list[dict],
    vector_path: str = VECTOR_PATH,
):
    """
    Embed and store repository code chunks in ChromaDB.

    - Supports all languages through a common chunk schema.
    - Preserves useful metadata.
    - Inserts new records and updates existing records.
    - Processes records in batches.
    """

    print("\n========== CHUNK EMBEDDING ==========")
    print(f"Collection: {collection_slug}")
    print(f"Received chunks: {len(chunks)}")

    if not chunks:
        print("[Embedding] No chunks received.")
        return None

    if not collection_slug or not collection_slug.strip():
        raise ValueError("Collection name cannot be empty.")

    os.makedirs(vector_path, exist_ok=True)

    client = chromadb.PersistentClient(path=vector_path)

    collection = client.get_or_create_collection(
        name=collection_slug,
        embedding_function=GLOBAL_EMBEDDING_ENGINE,
        metadata={"hnsw:space": "cosine"},
    )

    # -----------------------------------------------------
    # Prepare and validate records
    # -----------------------------------------------------

    ids = []
    documents = []
    metadatas = []

    for index, chunk in enumerate(chunks):

        document_id = chunk.get("id")
        document_text = chunk.get("embed_text")

        if not document_id:
            raise ValueError(
                f"Chunk at index {index} has no ID."
            )

        if not isinstance(document_text, str) or not document_text.strip():
            raise ValueError(
                f"Chunk {document_id} has empty or invalid embed_text."
            )

        ids.append(str(document_id))
        documents.append(document_text)
        metadatas.append(_build_metadata(chunk))

    # Avoid duplicate IDs in a single upsert operation.
    id_counts = Counter(ids)

    duplicates = [
        document_id
        for document_id, count in id_counts.items()
        if count > 1
    ]

    if duplicates:
        raise ValueError(
            f"Duplicate chunk IDs received: {duplicates[:20]}"
        )

    # -----------------------------------------------------
    # Upsert in batches
    # -----------------------------------------------------

    previous_count = collection.count()

    print(f"Existing collection records: {previous_count}")
    print(f"Records to upsert: {len(ids)}")
    print(f"Vector store: {vector_path}")

    for start in range(0, len(ids), UPSERT_BATCH_SIZE):

        end = min(start + UPSERT_BATCH_SIZE, len(ids))

        collection.upsert(
            ids=ids[start:end],
            documents=documents[start:end],
            metadatas=metadatas[start:end],
        )

        print(
            f"[Embedding] Processed records {start + 1}-{end}"
        )

    # -----------------------------------------------------
    # Final summary
    # -----------------------------------------------------

    final_count = collection.count()

    print("\n========== EMBEDDING SUMMARY ==========")
    print(f"Records received: {len(ids)}")
    print(f"Previous records: {previous_count}")
    print(f"Final collection count: {final_count}")
    print("[Embedding] Completed successfully.")

    return collection


# ---------------------------------------------------------
# 4. Standalone vector search
# ---------------------------------------------------------

def search_query(
    collection_slug: str,
    query_text: str,
    vector_path: str = VECTOR_PATH,
    top_k: int = 5,
):
    """
    Search an existing persistent ChromaDB collection.
    """

    if not os.path.exists(vector_path):
        print(
            f"[Search] Vector store does not exist: {vector_path}"
        )
        return None

    if top_k <= 0:
        raise ValueError("top_k must be greater than zero.")

    client = chromadb.PersistentClient(path=vector_path)

    try:
        collection = client.get_collection(
            name=collection_slug,
            embedding_function=GLOBAL_EMBEDDING_ENGINE,
        )

    except Exception as error:
        print(f"[Search] Collection not found: {error}")
        return None

    collection_count = collection.count()

    if collection_count == 0:
        print("[Search] Collection is empty.")
        return None

    results = collection.query(
        query_texts=[query_text],
        n_results=min(top_k, collection_count),
    )

    return results


# ---------------------------------------------------------
# 5. Collection inspection
# ---------------------------------------------------------

if __name__ == "__main__":

    client = chromadb.PersistentClient(path=VECTOR_PATH)

    print(f"Vector store: {VECTOR_PATH}")
    print(f"Collections: {client.list_collections()}")