import os
from dotenv import load_dotenv
from sqlmodel import SQLModel, create_engine
from sqlalchemy.engine import URL
from model import *  # noqa: F401,F403  (registers the tables)

# Load the root .env first, then read variables
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

ENV_FILE_PATH = os.path.abspath(
    os.path.join(BASE_DIR, "../pipline/.env")
)
load_dotenv(dotenv_path=ENV_FILE_PATH, override=True)

DATABASE_URL = os.getenv("DATABASE_URL")

if DATABASE_URL:
    # Some hosts give "postgres://", SQLAlchemy needs "postgresql://"
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)
else:
    DATABASE_URL = URL.create(
        "postgresql",
        username=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD"),
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "5432")),
        database=os.getenv("DB_NAME", "coderag"),
    )

engine = create_engine(DATABASE_URL, pool_pre_ping=True)


def init_db():
    """Create the tables if they don't exist yet."""
    try:
        SQLModel.metadata.create_all(engine)
        print("Database tables are ready.")
    except Exception as e:
        print("Error creating the database tables:", e)

if __name__ == "__main__":
    init_db()