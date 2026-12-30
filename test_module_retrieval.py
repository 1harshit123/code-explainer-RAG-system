from pathlib import Path
from tempfile import TemporaryDirectory

from pipline.src.chuking import process_repo
from pipline.src.RAG.embedding import chunk_embedding

from pipline.src.RAG.retrival import (
    build_metadata_filter,
    getting_matching_records,
)


with TemporaryDirectory() as temp:

    root = Path(temp)

    repo_path = root / "repository"
    vector_path = root / "vectors"

    target = repo_path / "backend" / "auth.py"
    target.parent.mkdir(parents=True)

    target.write_text("""
class AuthService:

    def authenticate(self, token):
        return self.validate(token)

    def validate(self, token):
        return token is not None

    def logout(self, user):
        return True


def create_token(user):
    return user
""")

    chunks = process_repo(str(repo_path))

    collection_name = "module_retrieval_test"

    chunk_embedding(
        collection_slug=collection_name,
        chunks=chunks,
        vector_path=str(vector_path),
    )

    metadata_filter = build_metadata_filter(
        filepath="auth.py"
    )

    results = getting_matching_records(
        collection_name=collection_name,
        where=metadata_filter,
        vector_path=str(vector_path),
    )

    records = results["metadatas"][0]

    print("\n========== MODULE RETRIEVAL ==========")

    for record in records:
        print(
            record["name"],
            record["type"],
            record["filepath"],
        )

    assert len(records) == 5, (
    f"Expected 5 records, received {len(records)}"
)
