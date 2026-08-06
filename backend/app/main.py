"""
API RESTful per l'app di traduzione Bresciano <-> Italiano.

Avvio (sviluppo locale):
    uvicorn app.main:app --reload --port 8000
"""

import os
from typing import List, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import or_
from sqlalchemy.orm import Session

from . import schemas
from .database import Base, SessionLocal, engine, get_db
from .models import (
    Contribution,
    ContributionStatus,
    ContributionType,
    DictionaryEntry,
)
from .translator import Translator

# Crea le tabelle se non esistono già (in produzione si preferirebbe Alembic)
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Dialèt de Brèsa - API di Traduzione",
    description="API per la traduzione Bresciano <-> Italiano con dizionario collaborativo.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # per lo sviluppo locale; restringere in produzione
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Cache del motore di traduzione condivisa tra le richieste, invalidata quando
# un contributo viene approvato (vedi endpoint review_contribution).
_translator_singleton: Optional[Translator] = None


def get_translator(db: Session = Depends(get_db)) -> Translator:
    global _translator_singleton
    if _translator_singleton is None:
        _translator_singleton = Translator(db)
    return _translator_singleton


# ----------------------------------------------------------------------
# AUTENTICAZIONE MODERATORE
# ----------------------------------------------------------------------
# Protezione minima per gli endpoint di moderazione: chi vuole approvare/
# rifiutare un contributo deve inviare l'header "X-Moderator-Key" con il
# valore corretto. In produzione andrebbe sostituita con un vero sistema
# di autenticazione (utenti, ruoli, JWT, ecc.).
MODERATOR_KEY = os.getenv("MODERATOR_KEY", "brescia-mod-2026")


def require_moderator(x_moderator_key: Optional[str] = Header(None)):
    if not x_moderator_key or x_moderator_key != MODERATOR_KEY:
        raise HTTPException(status_code=401, detail="Chiave moderatore mancante o non valida")
    return True


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/moderator/login")
def moderator_login(x_moderator_key: Optional[str] = Header(None)):
    """Verifica se la chiave inviata è valida, senza eseguire nessuna azione.
    Usato dal frontend per validare l'accesso alla modalità moderatore."""
    if not x_moderator_key or x_moderator_key != MODERATOR_KEY:
        raise HTTPException(status_code=401, detail="Chiave non valida")
    return {"status": "ok"}


# ----------------------------------------------------------------------
# TRADUZIONE
# ----------------------------------------------------------------------
@app.post("/api/translate", response_model=schemas.TranslateResponse)
def translate(payload: schemas.TranslateRequest, translator: Translator = Depends(get_translator)):
    translated_text, tokens, untranslated, total_words = translator.translate_text(
        payload.text, payload.direction
    )
    return schemas.TranslateResponse(
        source_text=payload.text,
        translated_text=translated_text,
        direction=payload.direction,
        tokens=[schemas.TranslatedToken(**t) for t in tokens],
        untranslated_count=untranslated,
        total_words=total_words,
    )


# ----------------------------------------------------------------------
# DIZIONARIO
# ----------------------------------------------------------------------
@app.get("/api/dictionary/search", response_model=schemas.DictionarySearchResponse)
def search_dictionary(
    q: str = Query(..., min_length=1, description="Termine da cercare (bresciano o italiano)"),
    db: Session = Depends(get_db),
):
    like = f"%{q.lower()}%"
    results = (
        db.query(DictionaryEntry)
        .filter(or_(DictionaryEntry.bs.ilike(like), DictionaryEntry.it.ilike(like)))
        .limit(30)
        .all()
    )
    out = []
    for r in results:
        out.append(
            schemas.DictionaryEntryOut(
                id=r.id,
                bs=r.bs,
                it=r.it,
                pos=r.pos,
                variants=r.variants.split("|") if r.variants else [],
                notes=r.notes,
                source=r.source,
            )
        )
    return schemas.DictionarySearchResponse(query=q, results=out)


@app.get("/api/dictionary/stats")
def dictionary_stats(db: Session = Depends(get_db)):
    total = db.query(DictionaryEntry).count()
    community = db.query(DictionaryEntry).filter(DictionaryEntry.is_community == 1).count()
    pending = db.query(Contribution).filter(Contribution.status == ContributionStatus.pending).count()
    return {"total_entries": total, "community_entries": community, "pending_contributions": pending}


# ----------------------------------------------------------------------
# CONTRIBUTI COMMUNITY
# ----------------------------------------------------------------------
@app.post("/api/contributions/word", response_model=schemas.ContributionOut, status_code=201)
def contribute_new_word(payload: schemas.NewWordContribution, db: Session = Depends(get_db)):
    """Un utente propone la traduzione bresciana/italiana di una parola mancante.
    Il contributo viene salvato con stato 'pending' in attesa di revisione."""
    contribution = Contribution(
        type=ContributionType.new_word,
        bs=payload.bs.strip(),
        it=payload.it.strip(),
        notes=payload.notes,
        author=payload.author or "anonimo",
        status=ContributionStatus.pending,
    )
    db.add(contribution)
    db.commit()
    db.refresh(contribution)
    return contribution


@app.post("/api/contributions/correction", response_model=schemas.ContributionOut, status_code=201)
def contribute_sentence_correction(payload: schemas.SentenceCorrection, db: Session = Depends(get_db)):
    """Un utente propone una versione più naturale/corretta di una frase tradotta."""
    contribution = Contribution(
        type=ContributionType.sentence_correction,
        original_text=payload.original_text,
        machine_translation=payload.machine_translation,
        proposed_translation=payload.proposed_translation,
        direction=payload.direction,
        author=payload.author or "anonimo",
        status=ContributionStatus.pending,
    )
    db.add(contribution)
    db.commit()
    db.refresh(contribution)
    return contribution


@app.get("/api/contributions", response_model=List[schemas.ContributionOut])
def list_contributions(
    status: Optional[str] = Query(None, description="Filtra per stato: pending, approved, rejected"),
    db: Session = Depends(get_db),
):
    query = db.query(Contribution)
    if status:
        query = query.filter(Contribution.status == status)
    return query.order_by(Contribution.created_at.desc()).all()


@app.post("/api/contributions/{contribution_id}/review", response_model=schemas.ContributionOut)
def review_contribution(
    contribution_id: int,
    payload: schemas.ReviewRequest,
    db: Session = Depends(get_db),
    translator: Translator = Depends(get_translator),
    _moderator: bool = Depends(require_moderator),
):
    """Approva o rifiuta un contributo. Se approvato e di tipo 'new_word',
    la voce viene aggiunta al dizionario ufficiale e la cache del traduttore
    viene aggiornata immediatamente."""
    contribution = db.query(Contribution).filter(Contribution.id == contribution_id).first()
    if not contribution:
        raise HTTPException(status_code=404, detail="Contributo non trovato")

    if payload.approve:
        contribution.status = ContributionStatus.approved
        if contribution.type == ContributionType.new_word:
            new_entry = DictionaryEntry(
                bs=contribution.bs,
                it=contribution.it,
                notes=contribution.notes,
                source=f"community:{contribution.author}",
                is_community=1,
            )
            db.add(new_entry)
    else:
        contribution.status = ContributionStatus.rejected

    db.commit()
    db.refresh(contribution)
    translator.refresh()  # aggiorna la cache in memoria con la nuova voce
    return contribution
