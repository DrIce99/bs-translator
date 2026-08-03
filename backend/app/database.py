"""
Configurazione del database.

Di default usa SQLite (file bresciano.db nella cartella backend), zero
configurazione necessaria per lo sviluppo locale. Per passare a PostgreSQL
in produzione basta impostare la variabile d'ambiente DATABASE_URL, es:

    export DATABASE_URL="postgresql+psycopg2://user:password@localhost/bresciano"
"""

import os

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./bresciano.db")

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    """Dependency FastAPI: fornisce una sessione DB per richiesta e la chiude al termine."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
