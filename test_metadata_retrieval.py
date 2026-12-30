from pathlib import Path
from tempfile import TemporaryDirectory

from pipline.src.chuking import process_repo

from pipline.src.RAG.embedding import chunk_embedding

from pipline.src.RAG.retrival import (
    getting_raw_search_results,
    build_metadata_filter,
)


SAMPLES = {
    "auth.py": """
class AuthService:
    def authenticate_user(self, token):
        return validate_token(token)

def validate_token(token):
    return token is not None
""",

    "auth.js": """
class AuthService {
    authenticateUser(token) {
        return validateToken(token);
    }
}

function validateToken(token) {
    return token !== null;
}
""",

    "Auth.java": """
class AuthService {
    void authenticateUser(String token) {
        validateToken(token);
    }

    boolean validateToken(String token) {
        return token != null;
    }
}
"""
}


with TemporaryDirectory() as temp:

    root = Path(temp)

    repo_path = root / "repository"
    vector_path = root / "vectors"

    repo_path.mkdir()

    for filename, source in SAMPLES.items():
        (repo_path / filename).write_text(source)

    # Step 1: Extract chunks.
    chunks = process_repo(str(repo_path))

    print("\nExtracted chunks:", len(chunks))

    # Step 2: Embed into a temporary collection.
    collection_name = "metadata_filter_test"

    chunk_embedding(
        collection_slug=collection_name,
        chunks=chunks,
        vector_path=str(vector_path),
    )

    # Step 3: Retrieve JavaScript methods.
    print("\n========== JAVASCRIPT METHOD TEST ==========")

    js_filter = build_metadata_filter(
        language="javascript",
        symbol_type="method",
    )

    js_results = getting_raw_search_results(
        query="authentication token validation",
        collection_name=collection_name,
        n_results=10,
        where=js_filter,
        vector_path=str(vector_path),
    )

    assert js_results is not None

    js_metadata = js_results["metadatas"][0]

    assert js_metadata, "No JavaScript results returned."

    for metadata in js_metadata:
        assert metadata["language"] == "javascript"
        assert metadata["type"] == "method"

        print(
            metadata["name"],
            metadata["language"],
            metadata["type"],
            metadata["filepath"],
        )

    # Step 4: Retrieve methods in AuthService.
    print("\n========== CLASS FILTER TEST ==========")

    class_filter = build_metadata_filter(
        language="java",
        parent_class="AuthService",
        symbol_type="method",
    )

    class_results = getting_raw_search_results(
        query="token authentication",
        collection_name=collection_name,
        n_results=10,
        where=class_filter,
        vector_path=str(vector_path),
    )

    assert class_results is not None

    for metadata in class_results["metadatas"][0]:
        assert metadata["language"] == "java"
        assert metadata["parent_class"] == "AuthService"

        print(
            metadata["name"],
            metadata["parent_class"],
            metadata["filepath"],
        )

    print("\n========== ALL RETRIEVAL TESTS PASSED ==========")
