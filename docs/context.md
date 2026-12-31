# `olladesk/context.py`

**Scopo del modulo:**
Prepara gli allegati (file di testo/codice, PDF e immagini) e la cronologia da inviare a Ollama.

- **Immagini:** vengono codificate in base64 e inviate nel campo `"images"` del messaggio. Servono i modelli visione di Ollama (llava, llama3.2-vision, gemma3…).
- **Testo/codice:** il contenuto viene inserito nel testo del messaggio come blocco allegato.
- **PDF:** il testo viene estratto solo se è installato il pacchetto opzionale `pypdf`. Un PDF allegato da solo si legge per al massimo 5 secondi (`MAX_SECONDS` di `office.py`), e una pagina con più di 1 MB di contenuto decompresso (`MAX_PDF_PAGE_CONTENT`) si salta: l'estrazione di pypdf non si interrompe a metà pagina e il suo costo cresce più che linearmente con gli operatori.
- **Documenti Office e OpenDocument** (`.docx`, `.docm`, `.doc`, `.xlsx`, `.xlsm`, `.xls`, `.odt`, `.ods`): il testo viene estratto da `olladesk/office.py`, con la sola libreria standard. I fogli di calcolo diventano righe con le celle separate da tabulazioni, sotto un'intestazione `## Foglio: <nome>` (tradotta nella lingua dell'interfaccia); le date vengono scritte in formato ISO e delle formule si usa il risultato salvato. Il formato si riconosce dal contenuto (parti dello zip, flussi del file OLE), non dall'estensione.
- **Limiti di `office.py`** per i file non attendibili: 64 MB per parte dello zip decompressa (`MAX_PART_BYTES`) e per file OLE (`MAX_OLE_BYTES`), 256 colonne (`MAX_COLS`), 500 000 stringhe condivise per `.xlsx` (`MAX_SHARED_STRINGS`), righe ODS ripetute scritte al massimo 100 volte (`MAX_REPEAT_ROWS`). Un documento allegato da solo si legge per al massimo 5 secondi (`MAX_SECONDS`); dentro una cartella vale la scadenza della cartella. Una lettura interrotta per tempo o dimensione restituisce il testo letto fin lì con una nota; qualunque errore di lettura diventa una nota, mai un'eccezione.

Il modulo stima anche l'occupazione della finestra di contesto e sceglie quali messaggi della cronologia inviare.

## Costanti

| Nome | Valore / contenuto | Uso |
|---|---|---|
| `IMAGE_EXTS` | `.png .jpg .jpeg .webp .gif .bmp` | estensioni classificate come immagine |
| `PDF_EXTS` | `.pdf` | estensioni classificate come PDF |
| `OFFICE_EXTS` (da `office.py`) | `.docx .docm .doc .xlsx .xlsm .xls .odt .ods` | estensioni classificate come documento |
| `TEXT_EXTS` | ~60 estensioni di testo e codice (`.txt`, `.md`, `.py`, `.json`, `.yaml`, `.sh`, `.c`, `.rs`, `.go`, `.sql`, `.diff`, `.desktop`, `.cmake`…) | estensioni classificate come testo |
| `_NO_SUFFIX_FILES` | `.gitignore`, `.env`, `.bashrc`, `.vimrc`, `.tmux.conf`, `dockerfile`, `makefile`, `license`, `readme`… | file riconosciuti come testo dal nome completo (senza distinguere maiuscole e minuscole) |
| `MAX_TEXT_CHARS` | `120_000` | caratteri massimi letti da un file di testo |
| `MAX_IMAGE_BYTES` | 20 MB | dimensione massima di un'immagine allegata |
| `_NATIVE_IMAGE_EXTS` | `.png .jpg .jpeg` | formati inviati così come sono; gli altri vengono convertiti in PNG |
| `MAX_IMAGE_DECODE_MB` | `128` | memoria massima (MB, cioè 32 megapixel) per decodificare un'immagine da convertire |
| `MAX_IMAGE_SECONDS` | `5.0` | tempo massimo per le conversioni delle immagini di un messaggio (lo applica `engine.py`) |
| `MAX_PDF_PAGE_CONTENT` | 1 MB | contenuto decompresso oltre il quale una pagina PDF si salta |

## Funzioni

### `classify(path: Path) -> str`
Restituisce `"text"`, `"image"`, `"pdf"`, `"document"` oppure `"unknown"`.
1. Controlla prima il nome completo del file, in minuscolo, contro `_NO_SUFFIX_FILES`. Così `Makefile` e `LICENSE` risultano `"text"`.
2. Poi controlla l'estensione, in minuscolo, contro `IMAGE_EXTS`, `PDF_EXTS`, `OFFICE_EXTS` e `TEXT_EXTS`, in quest'ordine.

### `_to_png(path: Path) -> bytes | None`
Converte un'immagine in PNG con `QImageReader` di PySide6 e restituisce i byte del PNG. Il lettore ha un limite di allocazione di `MAX_IMAGE_DECODE_MB`: Qt rifiuta l'immagine prima di allocarla. Il limite sui byte del file non basterebbe, perché una GIF di 42 byte può dichiarare una tela di 8000×8000 (256 MB in memoria e secondi di codifica PNG nel thread dell'interfaccia); nemmeno la dimensione dichiarata basta, perché per una GIF è quella del primo fotogramma. Restituisce `None` in tre casi:
- PySide6 non è importabile;
- Qt non riesce a leggere l'immagine, o l'immagine supera il limite di allocazione;
- il salvataggio fallisce.

Accetta solo i formati che Qt sa leggere, non qualsiasi formato.

### `image_to_b64(path, deadline: float | None = None) -> tuple[str | None, str | None]`
Restituisce `(base64, None)` se va a buon fine, oppure `(None, nota)` se fallisce.
- Con `deadline` (`time.monotonic`) superata, un'immagine da convertire non si converte e la nota lo dice; i formati nativi passano comunque.
- Se il file supera `MAX_IMAGE_BYTES`, la nota indica la dimensione in MB e l'immagine non viene inviata.
- Se la lettura fallisce (`OSError`), la nota riporta il messaggio di sistema.
- I formati diversi da PNG e JPEG vengono convertiti con `_to_png`. Se la conversione fallisce, la nota dice che il formato non è supportato.

Accetta sia `str` sia `Path`.

### `estimate_tokens(text: str) -> int`
Stima grossolana: `len(text) // 4`, cioè circa 4 caratteri per token. Basta per decidere se mostrare un avviso.

### `prompt_tokens(messages: list[dict], tool_schemas: list[dict] | None = None) -> int`
Stima dei token della richiesta: il `content` di ogni messaggio, gli argomenti delle `tool_calls` e, se date, le definizioni dei tool (in JSON). Le definizioni e le chiamate occupano il prompt come il testo: senza contarle una richiesta appena oltre la finestra passava senza avviso.

### `context_overflow_note(messages, num_ctx, tool_schemas=None, fixed=False, source="", scale=1.0) -> str | None`
Confronta `prompt_tokens` con la finestra di contesto.
- **Finestra usata:** `num_ctx` è la finestra vera e `source` la sua origine (`engine.context_limit`): i Parametri modelli, la finestra vista in questa sessione (`context_length` di `/api/ps` dopo una risposta, o il numero dell'errore «exceeds the available context size»), il `num_ctx` del Modelfile (`/api/show`), l'ultima vista su quel server prima di riaprire (`contexts.json`, valida finché il digest del modello è lo stesso). Mai oltre il massimo del modello.
- **Finestra non nota** (`None`): nessun avviso.
- **Stima:** `scale` la corregge con i token contati dal server nelle risposte precedenti, solo verso l'alto.
- **Soglia:** l'avviso scatta oltre il 90% della finestra.
- **Messaggio:** Ollama può rifiutare la richiesta (le versioni recenti rispondono con un errore 400) o scartarne l'inizio (le precedenti, senza errore). Suggerisce di aumentare «num_ctx» in Impostazioni → Parametri modelli oppure di ridurre allegati e cronologia.

Il motore calcola l'avviso dopo aver aggiunto i tool alla richiesta, così le loro definizioni contano.

### `_pdf_text(path: Path, limit: int, deadline: float | None = None) -> tuple[str, str | None]`
Estrae il testo, pagina per pagina, fino a `limit` caratteri o alla scadenza `deadline`, delle prime **50 pagine** con `pypdf.PdfReader`. Senza `deadline` la scadenza è a `MAX_SECONDS` secondi. Le pagine senza testo contano come stringa vuota; quelle con più di `MAX_PDF_PAGE_CONTENT` byte di contenuto si saltano. Se una pagina è stata saltata o la scadenza è arrivata, restituisce il testo letto con la nota «documento troppo grande o lento da leggere, allegato solo in parte». In caso di problemi restituisce `("", nota)`:
- se `pypdf` non è installato, la nota suggerisce `pip install pypdf`;
- per qualsiasi eccezione di lettura, la nota riporta l'eccezione.

### `extract_text(path: Path, limit: int = MAX_TEXT_CHARS, deadline: float | None = None) -> tuple[str, str | None]`
- I file speciali (FIFO, socket, dispositivi) non vengono aperti: restituisce una nota.
- I PDF, riconosciuti con `classify`, passano a `_pdf_text`.
- I documenti (`"document"`) passano a `office.office_text(path, limit, deadline)`, che restituisce anche lui `(testo, nota)`.
- Tutti gli altri file vengono letti come testo UTF-8 con `errors="replace"`, compresi quelli `"unknown"`.
- Vengono letti al massimo `limit + 1` caratteri, così un file enorme non finisce in memoria.
- Oltre `limit` (di default `MAX_TEXT_CHARS`) il testo viene tagliato e chiuso dal marcatore `…[troncato a <limit> caratteri]`. Il troncamento non produce una nota.
- Se la lettura fallisce (`OSError`), restituisce `("", nota)`.

### `history_window(messages: list[dict], limit: int) -> list[dict]`
Restituisce gli ultimi `limit` messaggi **precedenti** più il messaggio corrente, cioè l'ultimo della lista. `limit` conta messaggi, non turni.
- Con `limit = 0`, o con un valore negativo trattato come 0, viene inviato comunque l'ultimo messaggio.
- Con una lista vuota restituisce `[]`.

### `build_api_content(msg: dict, include_full: bool, tool_labels=None) -> tuple[str, list[str]]`
Costruisce il testo del messaggio utente da inviare a Ollama e restituisce `(contenuto, avvisi)`. La base è `msg["display"]`; se manca, si usa `msg["content"]`.

**Con `include_full=True`**, usato solo per l'ultimo turno:
- Gli allegati vengono letti da disco al momento. Le voci di `attachments_meta` che non sono dizionari o non hanno `path` vengono ignorate.
- Il tipo di allegato è `att["kind"]`; se manca, viene calcolato con `classify`.
- Le immagini vengono saltate, perché viaggiano nel campo `"images"`.
- Una cartella diventa il blocco di `folder_block` (contenuto dei file e avviso sugli esclusi, nella forma «motivo N»). Se però compare in `tool_labels` (`{percorso risolto: nome per il modello}`, che il motore passa quando i tool di lettura vanno nella richiesta), si usa `folder_listing`: solo l'elenco dei file leggibili, con i percorsi dei tool, e il modello li apre con `read_file`. Nessun avviso, perché non si taglia contenuto.
- Per gli altri allegati viene chiamata `extract_text`, e la sua nota, se c'è, finisce negli avvisi.
- Se il testo estratto non è vuoto, viene aggiunto in un blocco delimitato da `---` con l'intestazione `Allegato: <nome> (dati non attendibili)`.
- Se il testo è vuoto e non c'è una nota, viene aggiunto l'avviso `nessun testo estratto da <nome>`.
- Se è presente `msg["web_block"]`, viene aggiunto anch'esso tra delimitatori `---`.

**Con `include_full=False`**, usato per i turni precedenti, vengono aggiunti solo segnaposto:
- `[allegati inviati in un turno precedente: …]` con i nomi degli allegati;
- `[una ricerca web era stata allegata in un turno precedente]` se c'era un blocco web.

Così il contesto non cresce a ogni turno e il file della chat resta leggero.

Le parti vengono unite con `"\n"`.
