"""
Script di seeding: carica data/dictionary.json (prodotto da
data/scripts/parse_dictionary.py) nel database dell'applicazione.

Uso (dalla cartella backend, con virtualenv attivo):

    python -m app.seed_data
"""

import json
from pathlib import Path

from .database import Base, SessionLocal, engine
from .models import DictionaryEntry

DICTIONARY_JSON = Path(__file__).resolve().parent.parent.parent / "data" / "dictionary.json"


def seed():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        existing = db.query(DictionaryEntry).count()
        if existing > 0:
            print(f"Il database contiene già {existing} voci. Seeding saltato.")
            print("Per forzare un nuovo seeding, elimina il file bresciano.db e riesegui.")
            return

        if not DICTIONARY_JSON.exists():
            raise FileNotFoundError(
                f"File {DICTIONARY_JSON} non trovato. Esegui prima "
                "data/scripts/parse_dictionary.py per generarlo."
            )

        with open(DICTIONARY_JSON, encoding="utf-8") as f:
            entries = json.load(f)

        objs = []
        for e in entries:
            objs.append(
                DictionaryEntry(
                    bs=e["bs"],
                    it=e["it"],
                    pos=e.get("pos"),
                    variants="|".join(e.get("variants", [])) or None,
                    notes=e.get("notes") or None,
                    source=e.get("source", "dialetdebresa.sites.google.com"),
                    is_community=0,
                )
            )
        db.bulk_save_objects(objs)
        db.commit()
        print(f"Caricate {len(objs)} voci nel dizionario.")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
