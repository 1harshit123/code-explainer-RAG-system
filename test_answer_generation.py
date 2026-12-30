
import tempfile
from pathlib import Path

from pipline.src.chuking import process_repo
from pipline.src.RAG.embedding import chunk_embedding
from pipline.src.RAG.retrival import stream_query_pipeline


def main():
    # Create a temporary repository for testing
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)

        repo_path = temp_path / "sample_repo"
        repo_path.mkdir()

        vector_path = temp_path / "chroma_db"

        # -------------------------------------------------
        # 1. Create Python authentication file
        # -------------------------------------------------

        auth_file = repo_path / "auth.py"

        auth_file.write_text(
            '''
class AuthService:
    """Handles user authentication."""

    def authenticate_user(self, token):
        """Authenticate a user using their token."""

        if not token:
            return False

        return self.validate_token(token)

    def validate_token(self, token):
        """Validate the authentication token."""

        return token.startswith("valid_")
'''
        )

        # -------------------------------------------------
        # 2. Create JavaScript authentication file
        # -------------------------------------------------

        js_file = repo_path / "auth.js"

        js_file.write_text(
            """
class AuthService {
    authenticateUser(token) {
        if (!token) {
            return false;
        }

        return this.validateToken(token);
    }

    validateToken(token) {
        return token.startsWith("valid_");
    }
}
"""
        )

        # -------------------------------------------------
        # 3. Parse repository and extract code chunks
        # -------------------------------------------------

        print("\n[1] Processing repository...")

        chunks = process_repo(repo_path)

        print(f"Extracted {len(chunks)} chunks")

        if not chunks:
            raise RuntimeError("No code chunks were extracted.")

        # Show language distribution
        for chunk in chunks:
            print(
                f"  {chunk.get('language')} | "
                f"{chunk.get('type')} | "
                f"{chunk.get('name')} | "
                f"{chunk.get('filepath')}"
            )

        # -------------------------------------------------
        # 4. Store chunks in temporary ChromaDB
        # -------------------------------------------------

        print("\n[2] Creating vector embeddings...")

        collection_name = "test_answer_generation"

        chunk_embedding(
            collection_name,
            chunks,
            vector_path=str(vector_path)
        )

        print("Embedding completed.")

        # -------------------------------------------------
        # 5. Test cross-language retrieval and answer
        # -------------------------------------------------

        print("\n[3] Testing cross-language query pipeline...")

        query = "What is the difference between authentication and authorization?"

        print(f"Question: {query}\n")
        print("Answer:")
        print("-" * 60)

        for token in stream_query_pipeline(
            user_query=query,
            collection_name=collection_name,
            vector_path=str(vector_path)
        ):
            print(token, end="", flush=True)

        print("\n" + "-" * 60)
        print("\nTest completed.")


if __name__ == "__main__":
    main()
