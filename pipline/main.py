import tempfile
import git
from pipline.src.repoAbstraction import cloning_repo
from pipline.src.repoAbstraction import chunking
from pipline.src.RAG.embedding import chunk_embedding

def processing_repo(repoLink: str, collection_slug: str) -> bool:
    if not repoLink or not repoLink.strip():
        print("[RAG Pipeline] Aborted: Received empty repository string.")
        return False

    with tempfile.TemporaryDirectory() as tmp:   # unique per call, deleted automatically
        # Step 1: Cloning
        try:
            cloning_repo(repoLink, tmp)
        except Exception as e:
            print(f"[RAG Pipeline] Step 1 Failed: Error during cloning execution -> {e}")
            return False

        # Step 2: Chunking
        try:
            chunks = chunking(tmp)
        except Exception as e:
            print(f"[RAG Pipeline] Step 2 Failed: Error during chunking execution -> {e}")
            return False

    # The clone is already deleted here; embedding only needs `chunks`.

    # Step 3: Embedding
    try:
        chunk_embedding(collection_slug, chunks)
    except Exception as e:
        print(f"[RAG Pipeline] Step 3 Failed: Error during embedding generation -> {e}")
        return False

    print("[RAG Pipeline] Success: End-to-end repository ingestion complete.")
    return True