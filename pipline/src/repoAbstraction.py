import shutil
import tempfile
from pathlib import Path

import git

from pipline.src.chuking import process_repo


def cloning_repo(repo_url: str, local_path: str) -> git.Repo:
    print(f"Cloning {repo_url} ...")
    return git.Repo.clone_from(repo_url, local_path, depth=1)  # default branch, shallow


def chunking(repo_path: str):
    print(f"Processing repo: {repo_path}")
    chunks = process_repo(repo_path)
    print(f"Extracted {len(chunks)} chunks")

    if not chunks:
        raise ValueError("No chunks extracted from repository")

    print("\n── Sample chunk (embed_text field) ──")
    print(chunks[0]["embed_text"][:600])
    return chunks