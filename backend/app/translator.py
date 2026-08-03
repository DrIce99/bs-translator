"""
Motore di traduzione Bresciano <-> Italiano.

Approccio "ibrido" leggero:
1. LOOKUP su dizionario (incluse espressioni idiomatiche multi-parola, tramite
   ricerca del match più lungo possibile, tipo "longest n-gram match").
2. Regole morfologiche semplici (RULE-BASED) per varianti comuni (es. plurali,
   apostrofi, maiuscole/minuscole) quando il lemma esatto non è trovato.
3. FALLBACK: se nessuna delle due strategie precedenti produce un risultato,
   la parola/espressione viene mantenuta così com'è (si assume la lingua di
   backup, l'Italiano, dato che buona parte del lessico bresciano e italiano
   coincide) e viene segnalata come "non tradotta" per l'evidenziazione in UI.

Il modulo espone `Translator`, che viene istanziato con una sessione DB e
mantiene una cache in memoria del dizionario per evitare di interrogare il
database per ogni singola parola di ogni richiesta. La cache va invalidata
(`refresh()`) quando nuovi contributi vengono approvati.

NOTA SULL'ARCHITETTURA NMT:
Questo modulo è progettato per essere sostituito o affiancato in futuro da un
vero modello Neural Machine Translation (es. un modello seq2seq/transformer
fine-tuned su un corpus parallelo bresciano-italiano, quando disponibile in
quantità sufficiente). L'interfaccia `translate_text()` è pensata per restare
identica: si potrebbe iniettare una chiamata a un modello HuggingFace/altro
al posto (o in aggiunta) del lookup, mantenendo lo stesso meccanismo di
fallback e tracciamento delle parole non tradotte.
"""

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from .models import DictionaryEntry

# Token: parole (unicode, con apostrofi e accenti) OPPURE spazi/punteggiatura
TOKEN_RE = re.compile(r"[^\W\d_]+(?:['\u2019][^\W\d_]+)*|[\d]+|\s+|[^\w\s]", re.UNICODE)

MAX_NGRAM = 4  # lunghezza massima (in parole) delle espressioni idiomatiche cercate


@dataclass
class LookupEntry:
    it_to_bs: Dict[str, List[str]] = field(default_factory=dict)
    bs_to_it: Dict[str, List[str]] = field(default_factory=dict)


def _norm(s: str) -> str:
    return s.strip().lower()


class Translator:
    def __init__(self, db: Session):
        self.db = db
        self._bs_to_it: Dict[str, List[str]] = {}
        self._it_to_bs: Dict[str, List[str]] = {}
        self.refresh()

    def refresh(self):
        """Ricarica il dizionario in memoria dal database."""
        self._bs_to_it.clear()
        self._it_to_bs.clear()
        entries = self.db.query(DictionaryEntry).all()
        for e in entries:
            bs_key = _norm(e.bs)
            it_key = _norm(e.it)
            self._bs_to_it.setdefault(bs_key, [])
            if e.it not in self._bs_to_it[bs_key]:
                self._bs_to_it[bs_key].append(e.it)

            self._it_to_bs.setdefault(it_key, [])
            if e.bs not in self._it_to_bs[it_key]:
                self._it_to_bs[it_key].append(e.bs)

            # Le varianti ortografiche puntano alla stessa traduzione
            if e.variants:
                for variant in e.variants.split("|"):
                    v = _norm(variant)
                    if not v:
                        continue
                    self._bs_to_it.setdefault(v, [])
                    if e.it not in self._bs_to_it[v]:
                        self._bs_to_it[v].append(e.it)

    # ------------------------------------------------------------------
    # Regole morfologiche semplici (fallback prima del fallback totale)
    # ------------------------------------------------------------------
    @staticmethod
    def _morphological_variants(word: str) -> List[str]:
        """Genera alcune varianti plausibili di una parola per tentare un
        secondo lookup (es. rimozione di apostrofo finale, plurali semplici)."""
        variants = set()
        w = word.lower()
        variants.add(w)
        if w.endswith("'"):
            variants.add(w[:-1])
        if w.endswith("i") and len(w) > 3:
            variants.add(w[:-1] + "o")
            variants.add(w[:-1] + "a")
        if w.endswith("e") and len(w) > 3:
            variants.add(w[:-1] + "a")
        return list(variants)

    def _lookup_word(self, word: str, table: Dict[str, List[str]]) -> Optional[List[str]]:
        key = _norm(word)
        if key in table:
            return table[key]
        for variant in self._morphological_variants(word):
            if variant in table:
                return table[variant]
        return None

    @staticmethod
    def _match_case(source: str, translated: str) -> str:
        """Applica al risultato lo stesso 'stile' di maiuscole della parola originale."""
        if source.isupper() and len(source) > 1:
            return translated.upper()
        if source[:1].isupper():
            return translated[:1].upper() + translated[1:]
        return translated

    def tokenize(self, text: str) -> List[str]:
        return TOKEN_RE.findall(text)

    @staticmethod
    def _is_word(tok: str) -> bool:
        return bool(re.match(r"^[^\W\d_]+(?:['\u2019][^\W\d_]+)*$", tok, re.UNICODE))

    def translate_text(self, text: str, direction: str) -> Tuple[str, List[dict], int, int]:
        table = self._bs_to_it if direction == "bs_to_it" else self._it_to_bs

        raw_tokens = self.tokenize(text)
        word_positions = [i for i, t in enumerate(raw_tokens) if self._is_word(t)]

        # ---- 1. Tentativo di match di espressioni idiomatiche (n-gram) ----
        consumed = [False] * len(raw_tokens)
        result_tokens: List[dict] = []
        i = 0
        total_words = 0
        untranslated = 0

        while i < len(raw_tokens):
            tok = raw_tokens[i]
            if not self._is_word(tok):
                result_tokens.append(
                    {
                        "original": tok,
                        "translated": tok,
                        "matched": True,
                        "fallback": False,
                        "candidates": [],
                        "is_space": True,
                    }
                )
                i += 1
                continue

            total_words += 1
            matched_span = None
            matched_translation = None

            # Prova a fare match della sequenza più lunga possibile (parole successive)
            for span_len in range(MAX_NGRAM, 0, -1):
                span_word_tokens = []
                j = i
                collected = 0
                span_tokens_idx = []
                while j < len(raw_tokens) and collected < span_len:
                    if self._is_word(raw_tokens[j]):
                        span_word_tokens.append(raw_tokens[j])
                        span_tokens_idx.append(j)
                        collected += 1
                        j += 1
                    elif raw_tokens[j].strip() == "" and collected > 0:
                        # consenti spazi singoli dentro l'espressione
                        j += 1
                    else:
                        break
                if collected < span_len:
                    continue
                phrase = " ".join(span_word_tokens)
                candidates = self._lookup_word(phrase, table) if span_len > 1 else None
                if candidates:
                    matched_span = (i, j)
                    matched_translation = candidates
                    break

            if matched_span:
                start, end = matched_span
                original_phrase = "".join(raw_tokens[start:end])
                translated = self._match_case(raw_tokens[start], matched_translation[0])
                result_tokens.append(
                    {
                        "original": original_phrase,
                        "translated": translated,
                        "matched": True,
                        "fallback": False,
                        "candidates": matched_translation,
                        "is_space": False,
                    }
                )
                i = end
                continue

            # ---- 2. Match singola parola ----
            candidates = self._lookup_word(tok, table)
            if candidates:
                translated = self._match_case(tok, candidates[0])
                result_tokens.append(
                    {
                        "original": tok,
                        "translated": translated,
                        "matched": True,
                        "fallback": False,
                        "candidates": candidates,
                        "is_space": False,
                    }
                )
            else:
                # ---- 3. FALLBACK: mantieni la parola originale (lingua di backup) ----
                untranslated += 1
                result_tokens.append(
                    {
                        "original": tok,
                        "translated": tok,
                        "matched": False,
                        "fallback": True,
                        "candidates": [],
                        "is_space": False,
                    }
                )
            i += 1

        translated_text = "".join(t["translated"] for t in result_tokens)
        return translated_text, result_tokens, untranslated, total_words
