import os

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker


# Database URL - default to SQLite in the backend directory so the same DB is used
# regardless of which folder you start the server from (avoids "saved data not loading" after restart)
_default_db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "db.sqlite3")
_default_db_path = os.path.normpath(_default_db_path).replace("\\", "/")
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{_default_db_path}")


# SQLite needs a special connect_args flag; for other DBs we skip it
if DATABASE_URL.startswith("sqlite"):
    engine = create_engine(
        DATABASE_URL, connect_args={"check_same_thread": False}
    )
else:
    engine = create_engine(DATABASE_URL)


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


# Get db.
def get_db():
    """
    FastAPI dependency that provides a database session and ensures
    it is closed after the request is handled.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Init db.
def init_db() -> None:
    """
    Initialize database tables.

    For now we use SQLAlchemy's metadata.create_all which is fine for
    SQLite and simple setups. In a more advanced setup you would use
    Alembic migrations instead.
    """
    # Import models inside the function to avoid circular imports
    import models  # noqa: F401

    Base.metadata.create_all(bind=engine)

    # Add content_text / kind to analyzed_policy_documents if missing (existing DBs)
    if DATABASE_URL.startswith("sqlite"):
        try:
            from sqlalchemy import text
            with engine.connect() as conn:
                tables = [r[0] for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))]
                if "analyzed_policy_documents" not in tables:
                    pass
                else:
                    r = conn.execute(text("PRAGMA table_info(analyzed_policy_documents)"))
                    columns = [row[1] for row in r]
                    alters: list[str] = []
                    if "content_text" not in columns:
                        alters.append(
                            "ALTER TABLE analyzed_policy_documents ADD COLUMN content_text TEXT"
                        )
                    if "kind" not in columns:
                        alters.append(
                            "ALTER TABLE analyzed_policy_documents "
                            "ADD COLUMN kind TEXT NOT NULL DEFAULT 'frameworks'"
                        )
                    for stmt in alters:
                        conn.execute(text(stmt))
                    if alters:
                        conn.commit()
        except Exception:
            pass

        # policy_rag_chunks: new columns for embed model, filename, page (existing SQLite DBs)
        try:
            from sqlalchemy import text
            with engine.connect() as conn:
                tables = [r[0] for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))]
                if "policy_rag_chunks" not in tables:
                    pass
                else:
                    r = conn.execute(text("PRAGMA table_info(policy_rag_chunks)"))
                    columns = [row[1] for row in r]
                    alters = []
                    if "embed_model" not in columns:
                        alters.append("ALTER TABLE policy_rag_chunks ADD COLUMN embed_model TEXT NOT NULL DEFAULT ''")
                    if "policy_filename" not in columns:
                        alters.append(
                            "ALTER TABLE policy_rag_chunks ADD COLUMN policy_filename TEXT NOT NULL DEFAULT ''"
                        )
                    if "page_number" not in columns:
                        alters.append("ALTER TABLE policy_rag_chunks ADD COLUMN page_number INTEGER")
                    for stmt in alters:
                        conn.execute(text(stmt))
                    if alters:
                        conn.commit()
        except Exception:
            pass

        # policies: RAG index persistence
        try:
            from sqlalchemy import text
            with engine.connect() as conn:
                tables = [r[0] for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))]
                if "policies" not in tables:
                    pass
                else:
                    r = conn.execute(text("PRAGMA table_info(policies)"))
                    columns = [row[1] for row in r]
                    alters = []
                    if "rag_index_status" not in columns:
                        alters.append("ALTER TABLE policies ADD COLUMN rag_index_status TEXT")
                    if "rag_index_error" not in columns:
                        alters.append("ALTER TABLE policies ADD COLUMN rag_index_error TEXT")
                    if "rag_chunk_count" not in columns:
                        alters.append("ALTER TABLE policies ADD COLUMN rag_chunk_count INTEGER")
                    for stmt in alters:
                        conn.execute(text(stmt))
                    if alters:
                        conn.commit()
        except Exception:
            pass

        try:
            from sqlalchemy import text
            with engine.connect() as conn:
                tables = [r[0] for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))]
                if "policy_rag_chunks" not in tables:
                    pass
                else:
                    r = conn.execute(text("PRAGMA table_info(policy_rag_chunks)"))
                    columns = [row[1] for row in r]
                    if "section_hint" not in columns:
                        conn.execute(
                            text("ALTER TABLE policy_rag_chunks ADD COLUMN section_hint TEXT")
                        )
                        conn.commit()
        except Exception:
            pass


