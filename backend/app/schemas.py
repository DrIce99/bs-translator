"""Schemi Pydantic per la validazione delle richieste/risposte API."""

import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field


# ---------- Traduzione ----------

class TranslateRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=5000, description="Testo da tradurre")
    direction: Literal["bs_to_it", "it_to_bs"] = Field(
        "bs_to_it", description="Direzione della traduzione"
    )


class TranslatedToken(BaseModel):
    original: str            # token originale (con punteggiatura/spazio a parte)
    translated: str          # token tradotto (o l'originale, se fallback)
    matched: bool             # True se trovato nel dizionario/modello
    fallback: bool            # True se rimasto in lingua di fallback (non tradotto)
    candidates: List[str] = []  # eventuali traduzioni alternative trovate
    is_space: bool = False      # True se il token è solo spazio/punteggiatura (per il rendering)


class TranslateResponse(BaseModel):
    source_text: str
    translated_text: str
    direction: str
    tokens: List[TranslatedToken]
    untranslated_count: int
    total_words: int


# ---------- Dizionario ----------

class DictionaryEntryOut(BaseModel):
    id: int
    bs: str
    it: str
    pos: Optional[str] = None
    variants: Optional[List[str]] = []
    notes: Optional[str] = None
    source: Optional[str] = None

    class Config:
        from_attributes = True


class DictionarySearchResponse(BaseModel):
    query: str
    results: List[DictionaryEntryOut]


# ---------- Contributi community ----------

class NewWordContribution(BaseModel):
    bs: str = Field(..., min_length=1, max_length=255, description="Parola/espressione in bresciano")
    it: str = Field(..., min_length=1, max_length=255, description="Traduzione in italiano")
    notes: Optional[str] = Field(None, max_length=1000)
    author: Optional[str] = Field("anonimo", max_length=120)


class SentenceCorrection(BaseModel):
    original_text: str = Field(..., min_length=1, max_length=5000)
    machine_translation: str = Field(..., min_length=1, max_length=5000)
    proposed_translation: str = Field(..., min_length=1, max_length=5000)
    direction: Literal["bs_to_it", "it_to_bs"] = "bs_to_it"
    author: Optional[str] = Field("anonimo", max_length=120)


class ContributionOut(BaseModel):
    id: int
    type: str
    bs: Optional[str] = None
    it: Optional[str] = None
    notes: Optional[str] = None
    original_text: Optional[str] = None
    machine_translation: Optional[str] = None
    proposed_translation: Optional[str] = None
    direction: Optional[str] = None
    status: str
    author: Optional[str] = None
    created_at: datetime.datetime

    class Config:
        from_attributes = True


class ReviewRequest(BaseModel):
    approve: bool
