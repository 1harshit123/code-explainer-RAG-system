
import asyncio
import hashlib
import json
import os
import re
import shutil
import sys

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

# Configure project root before importing local pipeline modules
BASE_DIR = Path(__file__).resolve().parent.parent

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

# Local imports
from model import ChatMessage, ChatSession, User, RepositoryCache
from database import init_db, engine
from auth import router as auth_router, get_current_user
from pipline.src.RAG.retrival import (
    stream_query_pipeline,
    ChromaService,
)
from pipline.main import processing_repo


GITHUB_RE = re.compile(
    r"^https://github\.com/[\w.-]+/[\w.-]+$"
)


# --------------------------------------------------
# Application startup and vector seeding
# --------------------------------------------------

def seed_vectors_if_needed():
    dest = os.getenv("CHROMA_PATH")
    seed = os.getenv("SEED_VECTORS", "/app/seed_vectors")

    if (
        dest
        and os.path.isdir(seed)
        and not os.path.exists(os.path.join(dest, "chroma.sqlite3"))
    ):
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copytree(seed, dest, dirs_exist_ok=True)
        print("Seed vectors copied.")


@asynccontextmanager
async def lifespan(app: FastAPI):
    seed_vectors_if_needed()
    init_db()
    yield


app = FastAPI(lifespan=lifespan)

app.include_router(auth_router)


# --------------------------------------------------
# CORS configuration
# --------------------------------------------------

origins = [
    origin.strip()
    for origin in os.getenv(
        "ALLOWED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --------------------------------------------------
# Request models
# --------------------------------------------------

class ChatPayload(BaseModel):
    repoLink: str


class QueryPayload(BaseModel):
    session_id: int
    message: str


# --------------------------------------------------
# Repository helpers
# --------------------------------------------------

def normalize_repo_url(url: str) -> str:
    """
    Create one canonical URL for every GitHub repository.
    Removes trailing slash and .git suffix.
    """

    url = url.strip().rstrip("/")

    if url.endswith(".git"):
        url = url[:-4]

    if not GITHUB_RE.match(url):
        raise ValueError(
            "Only https://github.com/<owner>/<repo> URLs are supported."
        )

    return url.lower()


def collection_has_data(name: str) -> bool:
    try:
        return ChromaService().get_collection(name).count() > 0

    except Exception as e:
        print(f"[Chroma collection check]: {e}")
        return False


def extract_text_chunks(item):
    """
    Extract text from supported pipeline output formats:
    string, dictionary, list, or nested list.
    """

    if isinstance(item, str):
        if item:
            yield item

    elif isinstance(item, dict):
        if (
            item.get("type") == "text"
            and isinstance(item.get("text"), str)
            and item["text"]
        ):
            yield item["text"]

    elif isinstance(item, (list, tuple)):
        for sub_item in item:
            yield from extract_text_chunks(sub_item)


# --------------------------------------------------
# Repository indexing
# --------------------------------------------------

@app.post("/api/repo")
async def repo_vectorization(
    payload: ChatPayload,
    current_user: User = Depends(get_current_user)
):
    try:
        repo_link = normalize_repo_url(payload.repoLink)

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    print(
        f"User {current_user.username} is requesting: {repo_link}"
    )

    collection_slug = (
        f"repo_{hashlib.md5(repo_link.encode()).hexdigest()}"
    )

    with Session(engine) as session:

        cache_record = session.exec(
            select(RepositoryCache).where(
                RepositoryCache.repo_link == repo_link
            )
        ).first()

        # 1. Database cache exists and vectors are available
        if cache_record:

            collection_name = cache_record.vector_collection_name

            if await asyncio.to_thread(
                collection_has_data, collection_name
            ):
                print("Cache hit. Skipping ingestion.")

                return {
                    "Status": "Success",
                    "repo": repo_link,
                    "cached": True
                }

            # 2. Database record exists, but vectors are missing.
            # Preserve the record because chat sessions may reference it.
            print("Stale vector cache detected. Re-indexing.")

            try:
                ok = await asyncio.to_thread(
                    processing_repo,
                    repo_link,
                    collection_name
                )

            except Exception as e:
                print(f"[Re-indexing error]: {e}")

                raise HTTPException(
                    status_code=500,
                    detail="Repository re-indexing failed."
                )

            if not ok or not await asyncio.to_thread(
                collection_has_data, collection_name
            ):
                raise HTTPException(
                    status_code=500,
                    detail="Repository re-indexing was unsuccessful."
                )

            return {
                "Status": "Success",
                "repo": repo_link,
                "cached": False,
                "reindexed": True
            }

        # 3. Seeded vectors exist but the database record is missing
        if await asyncio.to_thread(
            collection_has_data, collection_slug
        ):
            print("Seeded vectors found. Creating database cache record.")

            session.add(
                RepositoryCache(
                    repo_link=repo_link,
                    vector_collection_name=collection_slug
                )
            )

            try:
                session.commit()

            except IntegrityError:
                session.rollback()

                # Another concurrent request may have inserted it.
                existing_record = session.exec(
                    select(RepositoryCache).where(
                        RepositoryCache.repo_link == repo_link
                    )
                ).first()

                if not existing_record:
                    raise HTTPException(
                        status_code=500,
                        detail="Could not save repository cache."
                    )

            return {
                "Status": "Success",
                "repo": repo_link,
                "cached": True
            }

        # 4. New repository: clone and index
        try:
            ok = await asyncio.to_thread(
                processing_repo,
                repo_link,
                collection_slug
            )

        except Exception as e:
            print(f"[Backend indexing error]: {e}")

            raise HTTPException(
                status_code=500,
                detail="Indexing failed. Check backend logs."
            )

        if not ok or not await asyncio.to_thread(
            collection_has_data, collection_slug
        ):
            raise HTTPException(
                status_code=500,
                detail=(
                    "Indexing failed. The repository may contain "
                    "no supported Python files or could not be cloned."
                )
            )

        session.add(
            RepositoryCache(
                repo_link=repo_link,
                vector_collection_name=collection_slug
            )
        )

        try:
            session.commit()

        except IntegrityError:
            session.rollback()

            existing_record = session.exec(
                select(RepositoryCache).where(
                    RepositoryCache.repo_link == repo_link
                )
            ).first()

            if not existing_record:
                raise HTTPException(
                    status_code=500,
                    detail="Could not save repository cache."
                )

        return {
            "Status": "Success",
            "repo": repo_link,
            "cached": False
        }


# --------------------------------------------------
# Chat session creation
# --------------------------------------------------

@app.post("/api/chat/session")
async def storing_chat_session(
    payload: ChatPayload,
    current_user: User = Depends(get_current_user)
):
    try:
        repo_link = normalize_repo_url(payload.repoLink)

    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    with Session(engine) as session:

        cache_record = session.exec(
            select(RepositoryCache).where(
                RepositoryCache.repo_link == repo_link
            )
        ).first()

        if not cache_record:
            raise HTTPException(
                status_code=404,
                detail="Repo not indexed yet."
            )

        chat_session = ChatSession(
            user_id=current_user.id,
            repo_cache_id=cache_record.id
        )

        session.add(chat_session)

        try:
            session.commit()
            session.refresh(chat_session)

        except Exception as e:
            session.rollback()

            print(f"[Chat session creation error]: {e}")

            raise HTTPException(
                status_code=500,
                detail="Could not create chat session."
            )

        return {
            "session_id": chat_session.id
        }


# --------------------------------------------------
# Chat history
# --------------------------------------------------

@app.get("/api/chat/history/{session_id}")
async def get_history(
    session_id: int,
    current_user: User = Depends(get_current_user)
):
    with Session(engine) as session:

        chat_session = session.get(
            ChatSession,
            session_id
        )

        if not chat_session:
            raise HTTPException(
                status_code=404,
                detail="Chat session not found."
            )

        if chat_session.user_id != current_user.id:
            raise HTTPException(
                status_code=403,
                detail="Unauthorized access to this session."
            )

        statement = (
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.timestamp)
        )

        records = session.exec(statement).all()

        return {
            "session_id": session_id,
            "raw_records": [record.id for record in records],
            "all_messages": [
                {
                    "sender": record.sender,
                    "content": record.content
                }
                for record in records
            ]
        }


# --------------------------------------------------
# Chat streaming
# --------------------------------------------------

@app.post("/api/chat/stream")
async def stream_from_chatbox(
    payload: QueryPayload,
    current_user: User = Depends(get_current_user)
):

    with Session(engine) as session:

        chat_session = session.get(
            ChatSession,
            payload.session_id
        )

        if not chat_session:
            raise HTTPException(
                status_code=404,
                detail="Session not found."
            )

        if chat_session.user_id != current_user.id:
            raise HTTPException(
                status_code=403,
                detail="Unauthorized."
            )

        cache_record = session.get(
            RepositoryCache,
            chat_session.repo_cache_id
        )

        if not cache_record:
            raise HTTPException(
                status_code=404,
                detail="Repository cache not found."
            )

        collection_name = cache_record.vector_collection_name

        user_entry = ChatMessage(
            session_id=payload.session_id,
            sender="user",
            content=payload.message
        )

        session.add(user_entry)
        session.commit()

    async def streaming_from_pipeline():

        full_response_text = ""

        try:
            for pipeline_output in stream_query_pipeline(
                payload.message,
                collection_name
            ):

                for token_text in extract_text_chunks(
                    pipeline_output
                ):
                    full_response_text += token_text

                    yield (
                        f"data: {json.dumps({'token': token_text})}\n\n"
                    )

                await asyncio.sleep(0.01)

            # Save completed assistant response
            if full_response_text:

                with Session(engine) as session:

                    bot_entry = ChatMessage(
                        session_id=payload.session_id,
                        sender="bot",
                        content=full_response_text
                    )

                    session.add(bot_entry)
                    session.commit()

        except Exception as e:
            print(f"[Streaming error]: {e}")

            yield (
                f"data: {json.dumps({'error': 'An error occurred while generating the response.'})}\n\n"
            )

    return StreamingResponse(
        streaming_from_pipeline(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )



@app.delete("/api/chat/session/{session_id}/cache")
async def repository_cache_cleaning(
    session_id: int,
    current_user: User = Depends(get_current_user)
):
    with Session(engine) as session:

        chat_session = session.get(ChatSession, session_id)

        if not chat_session:
            raise HTTPException(
                status_code=404,
                detail="Chat Session not found"
            )

        if chat_session.user_id != current_user.id:
            raise HTTPException(
                status_code=403,
                detail="Forbidden"
            )

        cache = session.get(
            RepositoryCache,
            chat_session.repo_cache_id
        )

        if not cache:
            raise HTTPException(
                status_code=404,
                detail="Cache not found in the database"
            )

        chroma_instance = ChromaService()

        try:
            chroma_instance.delete_collection(
                cache.vector_collection_name
            )

        except Exception as e:
            msg = str(e).lower()

            if "does not exist" not in msg and "not found" not in msg:
                print(f"[Chroma delete error]: {e}")

                raise HTTPException(
                    status_code=500,
                    detail="Failed to delete vector data"
                )

        # Remove the database cache record after vector deletion
        try:
            session.delete(cache)
            session.commit()

        except Exception as e:
            session.rollback()
            print(f"[Database cache deletion error]: {e}")

            raise HTTPException(
                status_code=500,
                detail="Vector data was deleted, but database cleanup failed."
            )

        return {
            "status": "success",
            "message": "Repository cache deleted successfully."
        }

# --------------------------------------------------
# Health check
# --------------------------------------------------

@app.get("/health")
def health():
    return {"ok": True}
