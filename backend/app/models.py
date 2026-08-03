"""Modelli ORM (SQLAlchemy) dell'applicazione."""

import datetime
import enum

from sqlalchemy import Column, DateTime, Enum, Integer, String, Text

from .database import Base


class ContributionStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


class ContributionType(str, enum.Enum):
    new_word = "new_word"          # nuova parola/traduzione mancante
    sentence_correction = "sentence_correction"  # correzione di una frase tradotta


class DictionaryEntry(Base):
    """Voce del dizionario Bresciano <-> Italiano."""

    __tablename__ = "dictionary_entries"

    id = Column(Integer, primary_key=True, index=True)
    bs = Column(String(255), index=True, nullable=False)       # lemma bresciano (lowercase per il match)
    it = Column(String(255), index=True, nullable=False)       # traduzione italiana principale
    pos = Column(String(50), nullable=True)                    # categoria grammaticale (n.m., v.tr., ...)
    variants = Column(Text, nullable=True)                     # varianti separate da "|"
    notes = Column(Text, nullable=True)                        # significati/annotazioni aggiuntive
    source = Column(String(255), nullable=True, default="community")
    is_community = Column(Integer, default=0)                  # 1 se aggiunta dalla community (già approvata)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)


class Contribution(Base):
    """Contributo proposto da un utente: nuova parola o correzione di frase.

    Tutti i contributi nascono con stato 'pending' e restano tali finché un
    moderatore non li approva o rifiuta (vedi endpoint /api/contributions/{id}/review).
    """

    __tablename__ = "contributions"

    id = Column(Integer, primary_key=True, index=True)
    type = Column(Enum(ContributionType), nullable=False)

    # Campi usati per il tipo "new_word"
    bs = Column(String(255), nullable=True)
    it = Column(String(255), nullable=True)
    notes = Column(Text, nullable=True)

    # Campi usati per il tipo "sentence_correction"
    original_text = Column(Text, nullable=True)          # testo sorgente originale
    machine_translation = Column(Text, nullable=True)     # traduzione prodotta dal sistema
    proposed_translation = Column(Text, nullable=True)     # traduzione proposta dall'utente
    direction = Column(String(20), nullable=True)          # "bs_to_it" oppure "it_to_bs"

    status = Column(Enum(ContributionStatus), default=ContributionStatus.pending, nullable=False)
    author = Column(String(120), nullable=True, default="anonimo")
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
