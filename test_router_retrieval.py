from pathlib import Path
from tempfile import TemporaryDirectory

from pipline.src.chuking import process_repo
from pipline.src.RAG.embedding import chunk_embedding

from pipline.src.RAG.retrival import (
    router_chain,
    build_metadata_filter,
    getting_raw_search_results,
)


SAMPLES = {
    "frontend/auth.js": """
class AuthService {
    authenticateUser(token) {
        return token !== null;
    }

    validateSession(token) {
        return Boolean(token);
    }
}

class BillingService {
    chargeCustomer(customer) {
        return customer;
    }
}
""",

    "backend/auth.py": """
def authenticateUser(token):
    return bool(token)

def validate_token(token):
    return token is not None
""",

    "backend/releases/release.py": """
def publish_backend_release(version):
    return f"Backend release {version}"
""",

    "frontend/releases/release.py": """
def publish_frontend_release(version):
    return f"Frontend release {version}"
""",
}


def execute_test(query, collection_name, vector_path):

    print("\n" + "=" * 65)
    print("USER QUERY:", query)

    # 1. Ask Gemini to classify the query.
    route = router_chain.invoke({
        "query": query
    })

    print("\nROUTER OUTPUT:")
    print("Category:", route.query_type)
    print("Language:", route.language)
    print("Symbol type:", route.symbol_type)
    print("Symbol name:", route.symbol_name)
    print("Filepath:", route.filepath)
    print("Parent class:", route.parent_class)

    # 2. Build metadata filters.
    metadata_filter = build_metadata_filter(
        language=route.language,
        symbol_type=route.symbol_type,
        filepath=route.filepath,
        parent_class=route.parent_class,
        name=route.symbol_name,
    )

    print("\nGENERATED FILTER:")
    print(metadata_filter)

    # 3. Retrieve from ChromaDB.
    results = getting_raw_search_results(
        query=query,
        collection_name=collection_name,
        n_results=20,
        where=metadata_filter,
        vector_path=vector_path,
    )

    if not results or not results["ids"][0]:
        print("\nNo matching records found.")
        return []

    print("\nRETRIEVED RECORDS:")

    for metadata in results["metadatas"][0]:
        print({
            "name": metadata["name"],
            "type": metadata["type"],
            "language": metadata["language"],
            "filepath": metadata["filepath"],
            "parent_class": metadata["parent_class"],
        })

    return results["metadatas"][0]


with TemporaryDirectory() as temp:

    root = Path(temp)

    repo_path = root / "repository"
    vector_path = root / "vectors"

    repo_path.mkdir()

    # Create temporary repository files.
    for filepath, source in SAMPLES.items():

        target = repo_path / filepath
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(source)

    # 4. Parse the repository.
    print("\n========== REPOSITORY INGESTION ==========")

    chunks = process_repo(str(repo_path))

    print("Extracted chunks:", len(chunks))

    # 5. Insert into temporary ChromaDB.
    collection_name = "router_retrieval_test"

    chunk_embedding(
        collection_slug=collection_name,
        chunks=chunks,
        vector_path=str(vector_path),
    )

    # 6. Test router + retrieval together.

    # Test A: Language + symbol type + parent class.
    results_a = execute_test(
        "Find all JavaScript methods inside the AuthService class.",
        collection_name,
        str(vector_path),
    )

    assert results_a, "Test A returned no records."

    for record in results_a:
        assert record["language"] == "javascript"
        assert record["type"] == "method"
        assert record["parent_class"] == "AuthService"

    print("\nPASS: JavaScript AuthService retrieval")

    # Test B: Exact symbol name + function/method matching.
    results_b = execute_test(
        "Explain the authenticateUser function.",
        collection_name,
        str(vector_path),
    )

    assert results_b, "Test B returned no records."

    for record in results_b:
        assert record["name"] == "authenticateUser"

    print("\nPASS: Exact symbol retrieval")

    # Test C: Filename-based module retrieval.
    results_c = execute_test(
        "Explain release.py.",
        collection_name,
        str(vector_path),
    )

    assert results_c, "Test C returned no records."

    for record in results_c:
        assert record["filename"] == "release.py"

    print("\nPASS: Filename-based module retrieval")

    print("\n========== ALL INTEGRATED TESTS PASSED ==========")
