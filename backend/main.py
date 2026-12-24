import asyncio
import shutil
import sys
import hashlib
import os
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from fastapi.sse import EventSourceResponse
import time, json
from pathlib import Path   
from model import ChatMessage, ChatSession, User, RepositoryCache
from database import init_db, engine
from contextlib import asynccontextmanager
from sqlmodel import Session, select
from datetime import datetime, timedelta, timezone
from typing import Annotated
from dotenv import load_dotenv
from auth import router as auth_router
from auth import get_current_user
import re
from sqlalchemy.exc import IntegrityError
from pipline.src.RAG.retrival import stream_query_pipeline, ChromaService
from pipline.main import processing_repo
from pipline.src.RAG.retrival import ChromaService


GITHUB_RE = re.compile(r"^https://github\.com/[\w.-]+/[\w.-]+$")

current_file = Path(__file__).resolve()

parent_dir = current_file.parent.parent

if str(parent_dir) not in sys.path:
    sys.path.insert(0, str(parent_dir))

# Have to stream line this flow of getting the directory

from pipline.src.RAG.retrival import stream_query_pipeline
from pipline.main import processing_repo

def seed_vectors_if_needed():
    dest = os.getenv("CHROMA_PATH")
    seed = os.getenv("SEED_VECTORS", "/app/seed_vectors")
    if dest and os.path.isdir(seed) and not os.path.exists(os.path.join(dest, "chroma.sqlite3")):
        shutil.copytree(seed, dest, dirs_exist_ok=True)
        print("Seed vectors copied.")

@asynccontextmanager
async def lifespan(app: FastAPI):
    seed_vectors_if_needed()
    init_db()
    yield


app = FastAPI(lifespan=lifespan)
app.include_router(auth_router)



origins = [
    o.strip()
    for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if o.strip()   # Loopback IP alternative for Vite
]


app.add_middleware(
    CORSMiddleware,
    allow_origins=origins, 
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ChatPayload(BaseModel):
    repoLink: str

class QueryPayload(BaseModel):
    session_id: int
    message: str






def normalize_repo_url(url: str) -> str:
    """One canonical form per repo: lowercase, no trailing slash, no .git"""
    url = url.strip().rstrip("/")
    if url.endswith(".git"):
        url = url[:-4]
    if not GITHUB_RE.match(url):
        raise ValueError("Only https://github.com/<owner>/<repo> URLs are supported.")
    return url.lower()


def collection_has_data(name: str) -> bool:
    try:
        return ChromaService().get_collection(name).count() > 0
    except Exception:
        return False


@app.post("/api/repo")
async def repo_vectorization(
    payload: ChatPayload, current_user: User = Depends(get_current_user)
):
    try:
        repoLink = normalize_repo_url(payload.repoLink)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    print(f"User {current_user.username} is requesting: {repoLink}")
    collection_slug = f"repo_{hashlib.md5(repoLink.encode()).hexdigest()}"

    with Session(engine) as session:
        cache_record = session.exec(
            select(RepositoryCache).where(RepositoryCache.repo_link == repoLink)
        ).first()

        # 1. Already cached AND the vectors really exist -> done
        if cache_record:
            if await asyncio.to_thread(collection_has_data, cache_record.vector_collection_name):
                print("Cache Hit! Skipping ingestion.")
                return {"Status": "Success", "repo": repoLink, "cached": True}

            # Postgres says "indexed" but the vectors are gone: repair it
            print("Stale cache row (no vectors found). Re-indexing.")
            session.delete(cache_record)
            session.commit()

        # 2. Vectors already exist (for example the seeded demo repo): just add the cache row
        if await asyncio.to_thread(collection_has_data, collection_slug):
            print("Vectors found on disk. Creating the cache row only.")
            session.add(RepositoryCache(repo_link=repoLink, vector_collection_name=collection_slug))
            try:
                session.commit()
            except IntegrityError:
                session.rollback()
            return {"Status": "Success", "repo": repoLink, "cached": True}

        # 3. Otherwise index it
        try:
            ok = await asyncio.to_thread(processing_repo, repoLink, collection_slug)
        except Exception as e:
            print(f"[Backend Error]: {e}")
            raise HTTPException(status_code=500, detail="Indexing failed. Check the backend logs.")

        if not ok or not await asyncio.to_thread(collection_has_data, collection_slug):
            raise HTTPException(
                status_code=500,
                detail="Indexing failed. The repo may have no Python files or could not be cloned.",
            )

        session.add(RepositoryCache(repo_link=repoLink, vector_collection_name=collection_slug))
        try:
            session.commit()
        except IntegrityError:
            session.rollback()  # another request cached the same repo first, which is fine

        return {"Status": "Success", "repo": repoLink, "cached": False}


@app.post("/api/chat/session") 
async def storing_chat_session(payload: ChatPayload, current_user: User = Depends(get_current_user)):
        with Session(engine) as session:
            cache_record = session.exec(select(RepositoryCache).where(RepositoryCache.repo_link == payload.repoLink)).first()
            if not cache_record:
                raise HTTPException(status_code=404, detail="Repo not indexed yet")
            
            try:
                chat_session = ChatSession(
                user_id=current_user.id, 
                repo_cache_id=cache_record.id
            )
            except Exception as e:
                print("exception in creating the chat_session from current_user", e)

            session.add(chat_session)
            session.commit()
            session.refresh(chat_session)

            if not chat_session.id:
                raise HTTPException(status_code=500, detail="Failed to create chat session")
            else:
                return {
                    "session_id": chat_session.id
                }
            

@app.get("/api/chat/history/{session_id}")
async def get_history(session_id: int,  current_user: User = Depends(get_current_user)):
   with Session(engine) as session:
        chat_session = session.get(ChatSession, session_id)
        if not chat_session or chat_session.user_id != current_user.id:
            return {"error": "Unauthorized access to this session"}
        
        statement = select(ChatMessage).where(ChatMessage.session_id == session_id).order_by(ChatMessage.timestamp)
        records = session.exec(statement).all()
        
        return {
            "session_id": session_id,
            "raw_records": [r.id for r in records],
            "all_messages": [{"sender": r.sender, "content": r.content} for r in records]
        }
 
    
@app.post("/api/chat/stream")
async def stream_from_chatbox(payload: QueryPayload, current_user: User = Depends(get_current_user)):
    with Session(engine) as session:
        chat_session = session.get(ChatSession, payload.session_id)
        if not chat_session:
            raise HTTPException(404, "Session not found")
        
        if chat_session.user_id != current_user.id:
            raise HTTPException(403, 'Unauthorized')
        cache = session.get(
            RepositoryCache,
            chat_session.repo_cache_id
        )
        collection_name = cache.vector_collection_name
        
        user_entry = ChatMessage(session_id = payload.session_id, sender = "user", content=payload.message)
        print(f"User entry from the streaming api{user_entry}\n\n")
        session.add(user_entry)
        session.commit()
        session.refresh(user_entry)

        async def steaming_from_pipeline():
            
            full_response_text = ""
            try:
                for token in stream_query_pipeline(payload.message, collection_name):
                    if isinstance(token, list):
                        for item in token:
                            if isinstance(item, dict) and item.get('type') == "text":
                                token_str = item.get('text')
                                full_response_text += token_str
                                yield f"data: {json.dumps({'token': token_str})}\n\n"
                        else:
                            if isinstance(token, str):
                                full_response_text+=token
                                yield f"data: {json.dumps({'token': token})}\n\n"   
                    
                        await asyncio.sleep(0.01)  # Important for the end of streaming event

                with Session(engine) as session:
                    bot_entry = ChatMessage(
                        session_id=payload.session_id, 
                        sender="bot", 
                        content=full_response_text
                    )
                    print(f"Bot entry vaiable from the inner loop of the streaming{bot_entry}\n\n")
                    session.add(bot_entry)
                    session.commit()
                
            except Exception as e:
                yield f"data: {json.dumps({'error': str(e)})}\n\n"

        return StreamingResponse(
            steaming_from_pipeline(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no" 
            }

        )


@app.delete("/api/chat/session/{session_id}/cache")
async def repository_cache_cleaning(session_id: int, current_user: User = Depends(get_current_user)):
    with Session(engine) as session:
        chat_session = session.get(ChatSession, session_id)

        if not chat_session:
            raise HTTPException(404, "Chat Session not found")
        if chat_session.user_id != current_user.id:
            raise HTTPException(403, "Forbidden")

        cache = session.get(RepositoryCache, chat_session.repo_cache_id)
        if not cache:
            raise HTTPException(404, "Cache not found in the memory")

        chromaInstance = ChromaService()
        
        try:
            chromaInstance.delete_collection(cache.vector_collection_name)
        except Exception as e:
            msg = str(e).lower()
            if "does not exist" not in msg and "not found" not in msg:
                print(f"[Chroma delete error]: {e}")
                raise HTTPException(status_code=500, detail="Failed to delete vector data")
        

        session.delete(cache)
        session.commit()

        return {"status":"success"}


@app.get("/health")
def health():
    return {"ok":True}


    



