# Dialèt de Brèsa — Traduttore Bresciano ⇄ Italiano

Web app per la traduzione dal dialetto **bresciano** all'**italiano** (e viceversa), con un motore ibrido dizionario/regole, evidenziazione delle parole non tradotte e funzionalità collaborative per arricchire il dizionario nel tempo.

Dizionario di base estratto da: https://sites.google.com/site/dialetdebresa/dizionario-bresciano-italiano

---

## 1. Struttura del progetto

```
bresciano-translator/
├── backend/                  # API Python (FastAPI)
│   ├── app/
│   │   ├── main.py           # endpoint REST
│   │   ├── database.py       # config SQLAlchemy (SQLite di default)
│   │   ├── models.py         # modelli ORM (dizionario, contributi)
│   │   ├── schemas.py        # schemi Pydantic (request/response)
│   │   ├── translator.py     # motore NLP: tokenizzazione + lookup + fallback
│   │   └── seed_data.py      # carica data/dictionary.json nel DB
│   ├── requirements.txt
│   └── bresciano.db          # creato automaticamente al primo avvio/seeding
│
├── frontend/                 # interfaccia utente (Vanilla JS ES6 + Tailwind CDN)
│   ├── index.html
│   └── app.js
│
├── data/
│   ├── raw_dictionary.txt        # testo grezzo estratto dal sito sorgente
│   ├── dictionary.json           # dataset strutturato (generato dallo script)
│   └── scripts/
│       └── parse_dictionary.py   # script di pre-processing/parsing
│
└── README.md
```

## 2. Architettura & come funziona la traduzione

Il "motore di traduzione" è un sistema **ibrido**:

1. **Lookup su dizionario** (incluse piccole espressioni idiomatiche multi-parola, con ricerca del match più lungo possibile).
2. **Regole morfologiche leggere** (rule-based) per tentare varianti quando il lemma esatto non è presente (es. desinenze plurali/femminili comuni).
3. **Fallback in lingua italiana**: se nessuna delle strategie precedenti trova una corrispondenza, la parola/espressione viene **mantenuta così com'è** nel testo tradotto (poiché gran parte del lessico bresciano condivide radici con l'italiano) e viene **segnalata come non tradotta**, così l'utente può contribuire.

L'interfaccia di `Translator.translate_text()` nel backend è pensata per essere estesa in futuro con un vero modello NMT (es. un modello seq2seq fine-tuned su un corpus parallelo), mantenendo lo stesso meccanismo di tracciamento e fallback.

Il frontend mostra le parole non tradotte **sottolineate** (stile "wavy underline"): cliccandoci sopra compare un tooltip con il pulsante **"+ Aggiungi traduzione"**, che apre il pannello laterale con il form pre-compilato.

**Traduzione live:** la traduzione parte automaticamente ~500ms dopo che si smette di digitare (debounce), senza bisogno di premere "Traduci" — il pulsante resta comunque disponibile per un avvio immediato o per rilanciare la traduzione manualmente.

**Interfaccia di moderazione:** nel pannello laterale, la tab **"🛡️ Moderazione"** permette di rivedere i contributi in attesa (nuove parole e correzioni di frase) e approvarli o rifiutarli con un click. L'accesso richiede una chiave moderatore (vedi sotto), salvata nel browser (`localStorage`) dopo il primo accesso. All'approvazione di una nuova parola, questa entra subito nel dizionario ufficiale e nel motore di traduzione, senza riavviare il backend.

## 3. Requisiti

- Python 3.10+
- Un browser moderno (Chrome, Firefox, Edge, Safari)
- Nessuna build tool necessaria per il frontend (HTML + JS puro, Tailwind via CDN)

## 4. Avvio in locale

### 4.1 Pre-processing dei dati (già eseguito, dataset incluso)

Il repository include già `data/dictionary.json` pronto all'uso. Se vuoi rigenerarlo dal testo grezzo:

```bash
cd data
python3 scripts/parse_dictionary.py raw_dictionary.txt dictionary.json
```

### 4.2 Backend (FastAPI)

```bash
cd backend
python3 -m venv venv
source venv/bin/activate          # su Windows: venv\Scripts\activate

pip install -r requirements.txt

# Popola il database SQLite con il dizionario di base (solo la prima volta)
python -m app.seed_data

# Avvia il server API (con auto-reload per lo sviluppo)
uvicorn app.main:app --reload --port 8000
```

L'API sarà disponibile su **http://127.0.0.1:8000**.
Documentazione interattiva (Swagger UI) generata automaticamente da FastAPI: **http://127.0.0.1:8000/docs**

#### Chiave moderatore

Gli endpoint di approvazione/rifiuto contributi (`/api/moderator/login` e `/api/contributions/{id}/review`) richiedono l'header `X-Moderator-Key`. Il valore di default è:

```
brescia-mod-2026
```

Per usarne uno personalizzato, imposta la variabile d'ambiente **prima di avviare** il server:

```bash
export MODERATOR_KEY="la-tua-chiave-segreta"
uvicorn app.main:app --reload --port 8000
```

Questa è una chiave condivisa pensata per lo sviluppo/demo: in produzione andrebbe sostituita con un vero sistema di autenticazione (utenti nominali, ruoli, JWT, ecc.).

### 4.3 Frontend

Il frontend è statico (HTML/JS), basta servirlo con un semplice web server locale:

```bash
cd frontend
python3 -m http.server 5500
```

Apri il browser su **http://127.0.0.1:5500**.

> Se il backend gira su un host/porta diversi dal default (`http://127.0.0.1:8000`), imposta la variabile globale prima di caricare `app.js`, aggiungendo in `index.html`:
> ```html
> <script>window.API_BASE_URL = "http://tuo-host:tua-porta";</script>
> ```

### 4.4 Passaggio a PostgreSQL (opzionale, produzione)

Il backend usa SQLAlchemy, quindi basta impostare la variabile d'ambiente `DATABASE_URL`:

```bash
export DATABASE_URL="postgresql+psycopg2://user:password@localhost/bresciano"
pip install psycopg2-binary
python -m app.seed_data
uvicorn app.main:app --port 8000
```

## 5. Endpoint API principali

| Metodo | Path | Descrizione |
|---|---|---|
| `POST` | `/api/translate` | Traduce un testo (`{ "text": "...", "direction": "bs_to_it" \| "it_to_bs" }`) |
| `GET` | `/api/dictionary/search?q=...` | Cerca una parola nel dizionario (bresciano o italiano) |
| `GET` | `/api/dictionary/stats` | Statistiche (voci totali, contributi community, in revisione) |
| `POST` | `/api/contributions/word` | Propone una nuova parola/traduzione (stato `pending`) |
| `POST` | `/api/contributions/correction` | Propone una correzione di una frase tradotta (stato `pending`) |
| `GET` | `/api/contributions?status=pending` | Elenca i contributi (filtrabili per stato) |
| `POST` | `/api/moderator/login` | 🔒 Verifica una chiave moderatore (header `X-Moderator-Key`) |
| `POST` | `/api/contributions/{id}/review` | 🔒 Approva (`{"approve": true}`) o rifiuta un contributo. Richiede header `X-Moderator-Key`. Se approvato e di tipo "nuova parola", la voce entra subito nel dizionario ufficiale. |

🔒 = richiede l'header `X-Moderator-Key` con la chiave moderatore corretta (401 altrimenti).

## 6. Flusso di moderazione dei contributi

1. Un utente propone una parola mancante o una correzione tramite l'interfaccia → salvata con stato `pending`.
2. Un moderatore apre il pannello laterale (📖 Dizionario & contributi) → tab **"🛡️ Moderazione"**, inserisce la chiave moderatore (default `brescia-mod-2026`, vedi sezione 4.2) e vede l'elenco dei contributi in attesa.
3. Con un click su **"✓ Approva"** o **"✕ Rifiuta"** il contributo viene revisionato. Se accettata ed è una nuova parola, viene aggiunta automaticamente al dizionario e il motore di traduzione aggiorna la sua cache in memoria, rendendola disponibile immediatamente nelle traduzioni successive — senza riavviare il server.
4. La chiave inserita viene salvata nel browser (`localStorage`) per non doverla reinserire ad ogni visita; il pulsante "Esci" nella tab di moderazione la rimuove.

Lo stesso flusso è disponibile anche via API pura (utile per script/automazioni), vedi tabella degli endpoint sopra.

## 7. Possibili estensioni future

- Sostituire/affiancare il motore lookup con un vero modello NMT (seq2seq/transformer) allenato su un corpus parallelo bresciano-italiano, quando disponibile in quantità sufficiente.
- Autenticazione per i moderatori del dizionario.
- Esportazione periodica del dizionario aggiornato in formato JSON/CSV.
- Supporto ad altre varianti dialettali della provincia (Val Trompia, Val Camonica, Bassa Bresciana...), già parzialmente annotate nel dizionario sorgente.
