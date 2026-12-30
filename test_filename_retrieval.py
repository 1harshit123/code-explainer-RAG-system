from pathlib import Path
from tempfile import TemporaryDirectory

from pipline.src.chuking import process_repo
from pipline.src.RAG.embedding import chunk_embedding
from pipline.src.RAG.retrival import (
    getting_raw_search_results,
    build_metadata_filter,
)


with TemporaryDirectory() as temp:

    root = Path(temp)
    repo_path = root / "repository"
    vector_path = root / "vectors"

    (repo_path / "backend" / "releases").mkdir(parents=True)
    (repo_path / "frontend").mkdir(parents=True)

    # Two files with identical names but different paths.
    (repo_path / "backend" / "releases" / "release.py").write_text("""
def publish_release(version):
    return f"Publishing backend release {version}"
""")

    (repo_path / "frontend" / "release.py").write_text("""
def create_release_page(version):
    return f"Creating frontend release page {version}"
""")

    # Parse repository.
    chunks = process_repo(str(repo_path))

    # Embed into a temporary ChromaDB collection.
    collection_name = "filename_test"

    collection = chunk_embedding(
        collection_slug=collection_name,
        chunks=chunks,
        vector_path=str(vector_path),
    )

    # Test 1: Search using filename only.
    print("\n========== FILENAME SEARCH ==========")

    filename_filter = build_metadata_filter(
        filepath="release.py"
    )

    filename_results = getting_raw_search_results(
        query="release functionality",
        collection_name=collection_name,
        n_results=10,
        where=filename_filter,
        vector_path=str(vector_path),
    )

    filename_paths = {
        metadata["filepath"]
        for metadata in filename_results["metadatas"][0]
    }

    print("Matching paths:", filename_paths)

    assert len(filename_paths) == 2
    assert "backend/releases/release.py" in filename_paths
    assert "frontend/release.py" in filename_paths

    print("PASS: Filename search finds both files.")

    # Test 2: Search using the complete path.
    print("\n========== EXACT PATH SEARCH ==========")

    path_filter = build_metadata_filter(
        filepath="backend/releases/release.py"
    )

    path_results = getting_raw_search_results(
        query="publish backend release",
        collection_name=collection_name,
        n_results=10,
        where=path_filter,
        vector_path=str(vector_path),
    )

    exact_paths = {
        metadata["filepath"]
        for metadata in path_results["metadatas"][0]
    }

    print("Matching paths:", exact_paths)

    assert exact_paths == {"backend/releases/release.py"}

    print("PASS: Exact path search finds only the requested file.")

    print("\n========== ALL FILENAME TESTS PASSED ==========")
