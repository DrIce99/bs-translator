"""
parse_dictionary.py
--------------------
Script di pre-processing che legge il dizionario grezzo Bresciano-Italiano
(estratto da https://sites.google.com/site/dialetdebresa/dizionario-bresciano-italiano)
e lo trasforma in un dataset strutturato JSON pronto per essere caricato nel
database dell'applicazione (vedi backend/app/seed_data.py).

Ogni voce del dizionario grezzo ha il formato:

    **parola_bresciana** (varianti opzionali) = (categoria grammaticale) traduzione italiana; altri significati

Uso:
    python parse_dictionary.py raw_dictionary.txt dictionary.json

Il file di output è una lista di oggetti:
    {
        "bs": "amùr",              # parola in dialetto bresciano (lemma principale)
        "it": "amore",             # traduzione italiana principale
        "pos": "n.m.",             # categoria grammaticale (se disponibile)
        "variants": ["amur"],      # eventuali varianti ortografiche/dialettali
        "notes": "..."             # eventuali annotazioni aggiuntive (significati secondari, uso, ecc.)
    }
"""

import json
import re
import sys
from pathlib import Path

ENTRY_RE = re.compile(
    r"^\*\*(?P<lemma>[^*]+)\*\*"       # **parola_bresciana**
    r"(?P<variants>\s*\([^)]*\))?"     # (varianti opzionali)
    r"\s*=\s*"
    r"(?:\((?P<pos>[^)]*)\)\s*)?"      # (categoria grammaticale) opzionale
    r"(?P<meaning>.+)$"                # resto: traduzione + eventuali note
)

POS_MAP = {
    "n.m.": "sostantivo maschile",
    "n.f.": "sostantivo femminile",
    "n.m.pl.": "sostantivo maschile plurale",
    "n.f.pl.": "sostantivo femminile plurale",
    "n.f.sing.": "sostantivo femminile singolare",
    "agg.": "aggettivo",
    "avv.": "avverbio",
    "v.tr.": "verbo transitivo",
    "v.in.": "verbo intransitivo",
    "v.i.": "verbo intransitivo",
    "v.t.": "verbo transitivo",
    "cong.": "congiunzione",
    "prep.": "preposizione",
    "pr.": "pronome",
    "art.": "articolo",
    "num.": "numerale",
    "det.": "determinativo",
    "inter.": "interiezione",
}


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip(" ;,.")


def split_variants(raw_variants: str | None):
    if not raw_variants:
        return []
    inner = raw_variants.strip()[1:-1]  # remove parentheses
    inner = inner.replace("anche", "").replace("sopr.", "")
    inner = inner.replace("**", "")
    parts = re.split(r"[,;]", inner)
    return [clean(p) for p in parts if clean(p)]


def split_meanings(raw_meaning: str):
    """La stringa del significato può contenere piu' traduzioni separate da ';'.
    La prima e' usata come traduzione principale, le altre diventano note."""
    parts = [clean(p) for p in raw_meaning.split(";") if clean(p)]
    if not parts:
        return "", ""
    primary = parts[0]
    # Rimuovi eventuali riferimenti tipo "(cfr. na)" dalla traduzione principale
    primary_clean = re.sub(r"\(cfr\.[^)]*\)", "", primary).strip()
    notes = "; ".join(parts[1:]) if len(parts) > 1 else ""
    return primary_clean, notes


def parse_file(path: Path):
    entries = []
    current_letter = None
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line.strip():
                continue
            if line.startswith("## "):
                current_letter = line.replace("##", "").strip()
                continue
            m = ENTRY_RE.match(line.strip())
            if not m:
                continue
            lemma = clean(m.group("lemma"))
            variants = split_variants(m.group("variants"))
            pos_raw = clean(m.group("pos")) if m.group("pos") else ""
            pos = POS_MAP.get(pos_raw, pos_raw)
            primary, notes = split_meanings(m.group("meaning"))
            if not lemma or not primary:
                continue
            entries.append(
                {
                    "bs": lemma,
                    "it": primary,
                    "pos": pos,
                    "variants": variants,
                    "notes": notes,
                    "letter": current_letter,
                    "source": "dialetdebresa.sites.google.com",
                }
            )
    return entries


def main():
    if len(sys.argv) != 3:
        print("Uso: python parse_dictionary.py <input.txt> <output.json>")
        sys.exit(1)

    input_path = Path(sys.argv[1])
    output_path = Path(sys.argv[2])

    entries = parse_file(input_path)

    # Deduplica per coppia (bs, it) mantenendo la prima occorrenza
    seen = set()
    unique_entries = []
    for e in entries:
        key = (e["bs"].lower(), e["it"].lower())
        if key in seen:
            continue
        seen.add(key)
        unique_entries.append(e)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(unique_entries, f, ensure_ascii=False, indent=2)

    print(f"Estratte {len(unique_entries)} voci uniche -> {output_path}")


if __name__ == "__main__":
    main()
