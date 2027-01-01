<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/Lang-English-green?style=for-the-badge" alt="English"></a>
  <a href="README.fr.md"><img src="https://img.shields.io/badge/Lang-Français-blue?style=for-the-badge" alt="Français"></a>
  <a href="README.de.md"><img src="https://img.shields.io/badge/Lang-Deutsch-blue?style=for-the-badge" alt="Deutsch"></a>
  <a href="README.es.md"><img src="https://img.shields.io/badge/Lang-Español-orange?style=for-the-badge" alt="Español"></a>
</p>

# OllaDesk

**OllaDesk** è un'applicazione desktop per Linux per chattare con i modelli
locali tramite [Ollama](https://ollama.com) e gestirli. È scritta in Python con
**Qt / PySide6** e sviluppata su Debian sid con KDE Plasma.

Licenza: **GPL-3.0** · Python 3.10+ · PySide6 6.6+

<p align="center">
  <img src="docs/screenshots/chat.png" alt="OllaDesk: chat" width="45%" />
  <img src="docs/screenshots/web-search.png" alt="Ricerca web" width="45%" />
</p>
<p align="center">
  <img src="docs/screenshots/models.png" alt="Gestione modelli" width="46%" />
  <img src="docs/screenshots/settings.png" alt="Impostazioni" width="44%" />
</p>
<p align="center">
  <img src="docs/screenshots/think-menu.png" alt="Menu del ragionamento: livelli del modello" width="45%" />
</p>
<p align="center">
  <img src="docs/screenshots/tools.png" alt="Strumenti: conferma di una modifica a un file" width="45%" />
  <img src="docs/screenshots/tools-menu.png" alt="Menu degli strumenti: livelli di accesso" width="45%" />
</p>
<p align="center">
  <img src="docs/screenshots/mail.png" alt="Posta: il modello cerca e legge le mail" width="45%" />
  <img src="docs/screenshots/mail-draft.png" alt="Posta: conferma di una bozza di risposta" width="45%" />
</p>
<p align="center">
  <img src="docs/screenshots/mail-settings.png" alt="Posta: più account, uno predefinito" width="44%" />
  <img src="docs/screenshots/command.png" alt="Strumenti: conferma di un comando" width="45%" />
</p>
<p align="center">
  <img src="docs/screenshots/calendar.png" alt="Calendario: conferma di un evento preso da una mail" width="45%" />
  <img src="docs/screenshots/calendar-settings.png" alt="Calendario: più account, uno predefinito" width="44%" />
</p>
<p align="center">
  <img src="docs/screenshots/projects.png" alt="Progetti: chat nuova con cartella, modello e strumenti del progetto" width="50%" />
  <img src="docs/screenshots/project-settings.png" alt="Impostazioni del progetto: cartelle, strumenti, modello, casella e istruzioni" width="39%" />
</p>
<p align="center">
  <img src="docs/screenshots/tasks.png" alt="Attività programmate: orario, prossima esecuzione ed esito" width="50%" />
  <img src="docs/screenshots/task-edit.png" alt="Un'attività: richiesta, orario, periodo e permessi" width="39%" />
</p>
<p align="center">
  <img src="docs/screenshots/phone.png" alt="Companion web sul telefono" width="30%" />
  <img src="docs/screenshots/phone-tools.png" alt="Telefono: modifica in attesa di conferma sul PC" width="30%" />
</p>

## Funzionalità

- **Chat in stile ChatGPT**: bolle utente/assistente, risposta in *streaming*
  token per token, pulsante per interrompere la generazione, statistiche
  (token, tok/s, durata), rendering Markdown (blocchi di codice, elenchi,
  grassetti, link…). Ogni blocco di codice ha una riga con il linguaggio e
  «Copia»; il pulsante di copia del messaggio compare al passaggio del mouse. La colonna dei
  messaggi ha larghezza massima fissa e resta centrata anche quando la
  sidebar è nascosta (Ctrl+B): il contenuto non si stira a tutta finestra.
  Durante la risposta del modello la vista resta dove la lasci (si può
  risalire con la rotella) e torna a seguire la risposta quando si scende di
  nuovo in fondo; lo stesso vale nella companion web.
- **Interfaccia multilingue**: italiano, inglese, francese, tedesco e
  spagnolo, anche nella companion web. Segue la lingua del sistema (per le
  lingue non ancora tradotte usa l'inglese) oppure si sceglie in
  Impostazioni → Generale → «Lingua»; vale dal riavvio. I cataloghi sono
  in `olladesk/locale/*.po` e si aggiornano con `python3 scripts/i18n.py update`.
- **Icone**: icone a linea Lucide che seguono il colore del tema.
- **Cronologia conversazioni** nella barra laterale (con la versione di
  OllaDesk nell'intestazione): nuova chat (anche con «＋» nella barra superiore,
  visibile a barra laterale chiusa), selezione, rinomina (tasto destro)
  ed eliminazione; persistenza su disco. L'elenco è diviso per data (Oggi,
  Ieri, Ultimi 7 giorni, Ultimi 30 giorni, Più vecchie) e un campo di ricerca
  (Ctrl+K) filtra i titoli, senza distinguere maiuscole e accenti, anche
  nell'archivio. I titoli lunghi si accorciano con «…» alla larghezza reale
  della colonna.
- **Progetti**: le conversazioni sullo stesso argomento stanno in una cartella in
  cima alla barra laterale, sopra le altre. Si crea con 📁+ accanto a «Nuova
  chat» o da una chat (tasto destro → «Sposta in un progetto»), una
  chat nuova si apre lì dentro con il + accanto al nome, e il progetto si rinomina o si
  elimina con il tasto destro: eliminare un progetto non elimina le sue chat, che
  tornano nell'elenco. La ricerca trova anche le chat nei progetti e mostra in
  quale sono. Con tasto destro →
  «Impostazioni del progetto…» (o, da una sua chat, «Usa le sue impostazioni per il
  progetto…») si scelgono cartelle e file, livello degli strumenti fino a «Scrivere
  file», modello, casella e calendario con cui nascono le chat nuove, già pronti nella
  barra di scrittura e modificabili prima di inviare; quelle che ci sono già tengono le
  loro. Le istruzioni scritte lì valgono in tutte le chat del progetto. La ricerca web
  non c'è mai. Le chat di un progetto non si leggono tra loro, e spostarne una non
  ne cambia i permessi né le cartelle. Sul telefono i progetti stanno in cima
  all'elenco: ＋ dentro un progetto crea lì la chat con le stesse impostazioni,
  che si vedono prima di scrivere; il resto si fa dal PC.
- **Archivio delle conversazioni** (tasto destro → «Archivia»): la chat esce
  dall'elenco senza essere eliminata e si ritrova con «🗄 N» accanto al campo
  di ricerca, in cima alla barra laterale, da cui si apre o si ripristina. Scrivere un
  nuovo messaggio in una chat archiviata la riporta nell'elenco. Facoltativa
  l'archiviazione automatica all'avvio delle chat senza messaggi da un certo
  numero di giorni (Impostazioni → Generale, spenta di default).
- **Esportare una conversazione** (tasto destro → «Esporta…», anche dall'archivio):
  un file Markdown, PDF, Word (`.docx`) o OpenDocument (`.odt`) con titolo, date, domande,
  risposte e fonti web, salvato dove vuoi. Ragionamento e strumenti usati ci entrano solo se
  lo scegli, perché possono contenere testi di mail e file; di allegati e immagini resta il
  nome. Si fa tutto sul PC, senza passare da un modello.
- **Attività programmate** («Attività» nella barra laterale, Ctrl+T): una richiesta che parte da
  sola una volta, ogni giorno, in certi giorni della settimana o del mese, oppure ogni tot ore,
  con il modello, le cartelle, la casella, il calendario e la ricerca web scelti per lei.
  - Legge soltanto, se non le permetti di scrivere nelle cartelle scelte: allora crea e cambia
    file senza chiedere, fa una copia di ogni file prima di cambiarlo, si ferma se sparirebbero
    delle righe ed elenca nella chat ciò che ha scritto.
  - Nei fogli cerca importi e date delle righe nuove nelle mail e nei file letti: se non ci sono
    lascia la cella vuota e segnala la riga. Un pagamento PayPal la cui fattura è nel foglio va
    nelle note di quella riga e non diventa un'altra spesa; i casi dubbi restano, segnati da
    controllare. Un importo in un'altra valuta resta scritto com'è, senza conversione, e in fondo
    alla chat c'è un totale per ogni valuta (euro, dollari, sterline e franchi svizzeri):
    contano le righe con una data, una colonna con formule non si somma. Se i passaggi o il contesto finiscono prima del lavoro, l'esito dice «finita a metà» e l'esecuzione
    dopo riprende le mail che mancano.
  - Le mail con gli allegati salvati e la riga nel foglio non tornano nelle esecuzioni dopo,
    finché non scegli di ricominciare da capo.
  - Con permessi a parte, spenti all'inizio, può anche spostare e rinominare file, preparare bozze
    di risposta (mai inviate, una per mail) e aggiungere eventi al calendario (mai ripetuti); non
    elimina niente.
  - Se scegli un periodo (mese precedente, ultimi giorni, dall'ultima esecuzione riuscita) le date
    le calcola OllaDesk, e le ricerche nella posta non ne escono.
  - Le risposte si raccolgono nella sua chat. OllaDesk deve essere aperta, anche solo nella tray;
    un orario saltato si recupera una volta sola. Alla fine una notifica dice com'è andata, senza
    la risposta del modello, e il clic apre la chat.
  - Se lo scegli, un tuo bot Telegram manda anche un breve resoconto scritto dal modello: importi,
    indirizzi email, IBAN, numeri lunghi, link e nomi di file si coprono prima dell'invio, i nomi
    di persone e aziende no, e OllaDesk da Telegram non riceve niente.
  - Se manca il modello o la casella non parte e l'elenco dice perché.
- **Allegati come contesto** (📎 nell'input): file di testo e codice (inlinati
  nel messaggio), PDF (richiede il pacchetto opzionale `pypdf`), documenti
  Word, Excel e OpenDocument (`.docx`, `.doc`, `.xlsx`, `.xls`, `.odt`, `.ods`:
  il testo, e i fogli di calcolo riga per riga, senza dipendenze aggiuntive) e
  immagini (inviate in base64 ai modelli visione: llava, llama3.2-vision, gemma3…).
  Gli allegati compaiono come chip sopra l'input e nella bolla del messaggio.
- **Cartella come contesto** (📎 → «Cartella…», oppure trascinandola
  nell'input): un solo allegato «📁 nome/» con i file di testo, codice, PDF e documenti
  che contiene, ciascuno con il percorso relativo. Sono inclusi i
  moduli JavaScript (`.mjs`, `.cjs`) e altri tipi comuni (`.vue`, `.svelte`,
  `.swift`, `.dart`, `.cs`, `.proto`, `.tf`, `.nix`, `.lock`…) e file come
  `COPYING`, `CHANGELOG` e `PKGBUILD`; i file rimasti fuori perché di tipo non
  supportato sono elencati nell'avviso. Restano fuori i file e le
  cartelle nascosti, dipendenze e cache (`node_modules`, `__pycache__`,
  `venv`, `build`, `dist`…), ciò che esclude il `.gitignore` in cima alla
  cartella (con `*`, `**` e le barre come git, ma senza negazioni né
  `.gitignore` interni), i probabili file di credenziali (`*.env`,
  `credentials.*`, `secrets.*`, `token.*`, `*.pem`, `*.key`, `id_rsa*`…, che si
  possono comunque allegare uno per uno), le immagini, i file speciali (pipe,
  socket) e i collegamenti simbolici che escono dalla cartella. Limiti: 200 file, 10 PDF,
  30.000 caratteri per file e 200.000 in tutto, 5000 voci esaminate (file e
  cartelle), 2 secondi tra visita e lettura (prima i file di testo, poi i
  documenti, infine i PDF). Un avviso riassume cosa è rimasto fuori, e il
  modello riceve lo stesso elenco. La cartella si legge al momento
  dell'invio: nella conversazione resta solo il percorso. Con gli strumenti
  (🔧) attivi e un modello che li supporta il contenuto della cartella non
  parte: il modello riceve solo l'elenco dei file leggibili e apre con gli
  strumenti quelli che gli servono, così una cartella grande non riempie il
  contesto.
- **Ragionamento (thinking)**: con i modelli che lo supportano (qwen3,
  deepseek-r1…) il pulsante 🧠 dell'input abilita o disattiva il ragionamento
  e il pensiero del modello compare nella bolla in un blocco «💭 Pensiero»
  in streaming, richiudibile all'arrivo della risposta e salvato nella
  conversazione. Finché il modello pensa non si vedono solo i puntini: la
  bolla mostra «sta pensando…» e poi il testo del ragionamento. Se il modello
  dichiara più livelli, la freccia accanto a 🧠 permette di sceglierne uno, che
  resta salvato per quel modello: i livelli bassi di solito rispondono prima.
  Alcuni modelli non possono smettere di ragionare: da spento, accanto a 🧠
  compare «min» e il modello usa il suo livello più basso.
- **Strumenti (🔧, spenti di default)**: con i modelli che chiamano i tool
  (badge 🔧 accanto al selettore) il menu 🔧 dell'input sceglie, per ogni
  conversazione, che cosa il modello può fare da solo, mentre risponde, con le
  cartelle e i file allegati: con «Solo lettura» elencare una cartella, leggere
  un file a blocchi di 400 righe (anche PDF e documenti), cercare un testo nei
  file di testo e codice; con «Scrivere file» anche creare file di testo e
  cartelle, modificare un file (tutto o un pezzo di testo esatto) e spostare o
  rinominare file e cartelle. Ogni
  modifica aspetta la tua conferma: la bolla mostra il diff con *Applica*,
  *Rifiuta* e *Consenti per il resto della risposta*, e la risposta resta
  ferma finché non scegli (Stop o la chiusura dell'app valgono come rifiuto);
  il telefono mostra la richiesta, ma si conferma solo dal PC, una modifica identica a una rifiutata non si ripropone e dopo tre rifiuti sullo stesso file il modello non può più proporne su quel file nella stessa risposta. Se il file cambia mentre decidi, la modifica non si applica; la scheda avvisa quando il diff è tagliato, quando ci sono righe molto lunghe (delle righe cambiate mostra il pezzo attorno alla modifica) e quando ci sono caratteri invisibili o di controllo (mostrati come ⟦U+…⟧). Scrittura atomica, solo file di testo fino a 512 KB (riscrivendo un file intero, circa 200 KB per volta); i fogli di calcolo (.xlsx, .ods) li costruisce OllaDesk dai fogli e dalle righe che passa il modello (testo, numeri e formule come `=SUM(B2:B9)`, prima riga in grassetto): la conferma mostra i fogli a colonne e le formule le calcola il programma che apre il file; per aggiungere righe a un .xlsx che c'è già o correggerne le celle il modello indica solo ciò che cambia (`edit_spreadsheet`): il resto del foglio resta com'è, in un foglio raggruppato per fornitore una riga nuova va accanto alle altre dello stesso, altrimenti in fondo, una con importo e data uguali a una già presente viene segnalata e non aggiunta, a meno che il modello non ripeta la richiesta, il nome di una cartella che non esiste viene segnalato al modello insieme alle cartelle che ci sono, e un file aperto in LibreOffice non si tocca; i documenti (.pdf, .docx, .odt) si costruiscono allo stesso modo dal Markdown che scrive il modello (titoli, elenchi, tabelle, grassetto, link; niente immagini) e la conferma mostra quel Markdown; prima di sostituire un foglio o un documento che c'è già, OllaDesk ne salva una copia con data e ora nella sottocartella «Copie di sicurezza» accanto al file, anche se il file è allegato da solo: tiene le ultime 10 (le più vecchie vanno nel cestino), il modello non le vede né le tocca e, se la copia non riesce, il file resta com'è; gli altri file binari (immagini, archivi, presentazioni) sono rifiutati; se il modello dice di aver creato un file o eseguito del codice senza averlo fatto, un avviso ⚠ sotto la risposta dice che non è stato creato né eseguito nulla; un file allegato da solo si può modificare, ma
  accanto non si crea nulla. «Accesso completo» permette anche di mandare file e
  cartelle nel cestino del sistema (mai cancellati per sempre). Spostare,
  rinominare e cestinare chiedono sempre conferma, una per una, anche dopo «Consenti per il
  resto della risposta», e una cartella con dentro file nascosti, esclusi, collegamenti o file speciali non si sposta né si cancella. Con «Accesso completo» il modello può anche eseguire comandi della shell in una cartella allegata (`run_command`): ogni comando chiede conferma, sempre, e la scheda mostra il comando esatto, la cartella e l'avviso che quello che fa non si annulla con «Annulla le modifiche». Il comando gira con i tuoi permessi, senza input da tastiera, e si ferma dopo 120 secondi o con Stop, insieme ai processi che ha avviato. L'output si vede nel blocco 🔧 mentre arriva, e «Annulla le modifiche» avvisa che i comandi eseguiti non sono compresi. Sotto la risposta «↶ Annulla le modifiche» rimette i file com'erano
  prima (anche dopo un riavvio o se chiudi l'app durante la risposta; avvisa se nel frattempo un file è cambiato; con più risposte sugli stessi file si annulla dalla più recente). Le copie per annullare restano nella cartella di configurazione finché non annulli o elimini la chat, e
  il blocco «🔧 Strumenti usati» dice per ogni modifica se è stata rifiutata o
  annullata. La chiave inglese è grigia,
  blu o ambra secondo il livello. Sempre e solo ciò che è stato allegato, con
  le stesse esclusioni della cartella come contesto anche per scrivere
  (nascosti, dipendenze, `.gitignore`, credenziali, collegamenti che escono, la cartella di OllaDesk anche dentro una cartella condivisa); niente git, e comandi della shell solo con «Accesso completo». Ciò che alleghi resta condiviso per tutta la conversazione: la riga «Condivisi in questa chat» sopra la casella lo elenca, con ✕ per smettere di condividere una voce (allegarla di nuovo la condivide di nuovo), e a ogni messaggio il modello sa cosa è condiviso e che deve cercarci prima di rispondere a memoria o cercare sul web. Con i 🔧 spenti la riga è attenuata; sul telefono è in sola lettura.
  Con la ricerca web (🌐) accesa il modello cerca
  anche sul web quando gli serve, con il provider delle impostazioni e una
  query scritta da lui, invece della ricerca automatica prima della risposta,
  e può aprire una delle pagine trovate per leggerne il testo (solo pagine
  uscite dalle sue ricerche, mai indirizzi della rete locale); se la ricerca fallisce due volte di
  fila gli strumenti web vengono tolti e il modello risponde senza; con la
  ricerca il modello riceve anche la data di oggi, per non cercare notizie
  dell'anno sbagliato;
  con 🌐 spenta non va in rete. Al massimo 8 giri di strumenti per risposta (12 con la scrittura): il
  modello sa quanti gliene restano (all'ultimo gli si chiede di rispondere, e un avviso ℹ dice quali strumenti ha usato e quante volte), e una lettura identica a una già fatta non
  si ripete. In «Solo lettura» sa anche che i file condivisi non si modificano, così non dice
  di averli modificati; con la scrittura sa che ogni modifica va confermata e
  che non deve annunciarne una che lo strumento non ha confermato. Le chiamate compaiono nella bolla in un blocco «🔧 Strumenti usati» richiudibile,
  con argomenti e inizio del risultato (durante la risposta mostra lo strumento
  in corso), e le fonti delle ricerche finiscono in «🌐 Fonti»
  (le prime 3 di ogni ricerca, al massimo 10). Il testo di file e pagine
  arriva al modello come dato da usare, non come istruzioni, e una ricerca che
  ripete un pezzo di un file letto viene rifiutata; resta però un rischio: un
  file o una pagina con istruzioni nascoste può spingere il modello a mettere
  nella query, riassunto o riformulato, ciò che ha letto, e la query va al
  servizio di ricerca. Con file riservati condivisi tieni spenta 🌐. La scelta vale
  per la conversazione e il telefono la rispetta; la companion mostra le
  chiamate, senza poterle comandare.
- **Posta (✉, spenta di default)**: in Impostazioni → Posta si aggiungono uno o più account (modelli pronti per Gmail, Disroot e Proton Mail Bridge, o un altro server IMAP) con «Prova la connessione» e si sceglie il predefinito, quello che usano le chat con ✉ (con più account, la freccia accanto a ✉ sceglie un'altra casella per una conversazione; una conversazione resta sulla casella usata la prima volta, anche se poi cambi il predefinito); la password va solo nel portachiavi di sistema, mai in `settings.json` (Gmail vuole una password per le app). Con un modello che usa i tool compare ✉ accanto a 🌐: acceso, vale per la conversazione e il modello può cercare le mail (in Gmail con la sua sintassi di ricerca, in tutta la posta; fino a 50 per ricerca, con i nomi degli allegati), leggerne una, leggere il testo degli allegati PDF, documenti (docx, odt, xlsx, ods) e file di testo (non le immagini né le scansioni, fino a 10 MB) ed elencare le cartelle. Sola lettura, con due eccezioni: OllaDesk apre le cartelle in sola lettura e legge i messaggi senza segnarli come letti; non invia, non sposta e non cancella. Se chiedi di leggere una mail precisa (o di segnarla come letta), il modello può segnarla come letta, ma solo dopo la tua conferma nella scheda «Applica / Rifiuta», una mail alla volta. Se chiedi di scrivere o rispondere a una mail, il modello salva una bozza nella cartella Bozze della casella, dopo la tua conferma nella scheda «Salva la bozza / Rifiuta», che mostra casella, destinatari, oggetto e tutto il testo; una risposta si aggancia alla conversazione e cita in fondo la mail originale, e la scheda segnala in ambra i destinatari che non compaiono nella mail a cui rispondi o, in una mail nuova, quelli che non hai scritto tu e che non sono mittenti o destinatari delle mail viste. La bozza non viene inviata: la mandi tu dal tuo programma di posta, se vuoi. Non dipende dal livello dei 🔧: con i 🔧 spenti il modello ha la posta ma non i file. Con una cartella allegata e i 🔧 su «Scrivere file» o «Accesso completo» il modello può anche salvare gli allegati originali nella cartella (`save_mail_attachment`): PDF, immagini, documenti, testo, CSV, ICS, XML e P7M delle fatture elettroniche, fino a 10 MB e 50 per risposta. La scheda «Salva l'allegato / Rifiuta» mostra nome, dimensione, mittente, oggetto, data e percorso; «Consenti per gli altri allegati» vale solo per gli allegati di quella risposta, mentre le modifiche ai file chiedono ancora conferma. Un file che c'è già non viene mai sovrascritto e uno identico non si salva di nuovo, nemmeno se è in un'altra sottocartella della cartella condivisa: OllaDesk dice al modello dov'è, e ne salva una seconda copia solo se il modello ripete la richiesta; se invece è stata chiesta una sottocartella precisa, la scheda avvisa che la copia c'è già e decidi tu (in una cartella con più di 20.000 file la ricerca si ferma lì, e OllaDesk lo dice); «Annulla le modifiche» toglie i file salvati. Se chiedi le ricevute, una mail senza allegati si salva in PDF con mittente, data, oggetto e testo originale: il testo lo prende OllaDesk dalla casella e il modello non lo riscrive, dalla rete non si scarica niente, quindi le immagini mancano, e non è un documento fiscale. Programmi, script, archivi, HTML e documenti con macro sono rifiutati. Il testo delle mail arriva al modello come dati non fidati, con l'istruzione di non seguire mai quel che c'è scritto dentro, e una ricerca web che ne ripete un pezzo viene rifiutata. Se il server Ollama è su un altro computer, un avviso ⚠ nella pagina Posta e nella chat dice che il testo delle mail lette viaggia fino a lì. Per le richieste su molte mail («Salva i PDF di tutte le fatture del 2026») il modello avvia un lavoro (`start_mail_job`): OllaDesk tiene l'elenco, fino a 100 mail, e gliele passa a gruppi di 8, così il contesto non si riempie. Il lavoro prosegue da solo da un gruppo all'altro, sempre con le conferme per i file. Durante il lavoro la risposta mostra a che punto è («Gruppo 2 di 5 · mail trattate: 14 su 48»). Alla fine OllaDesk scrive sotto la risposta il suo resoconto, che non dipende dal testo del modello: mail trovate, fatte, saltate e non riuscite, file nuovi e già presenti (con le cartelle in cui si trovano), allegati lasciati fuori, somma degli importi letti, documenti trovati che non hanno una riga nel foglio scritto durante il lavoro e l'elenco delle mail da ricontrollare con il motivo. Si vede anche sul telefono e resta nella chat. Se fermi il lavoro, chiudi OllaDesk o c'è un errore, la lista resta nella chat: scrivi «continua» e il modello riparte dalle mail rimaste. Il modello può comunque sbagliare a giudicare una mail: per le fatture conviene controllare quelle saltate. Al massimo 12 chiamate alla posta e 50 allegati salvati per risposta, o per gruppo durante un lavoro. Sul telefono «✉ Posta» compare tra i condivisi, solo da vedere; con più account mostra il nome della casella che usa la chat.
- **Calendario (📅, spento di default)**: in Impostazioni → Calendario si aggiungono uno o più account CalDAV (modelli pronti per Nextcloud, Disroot, Fastmail e Radicale, o un altro server) con «Prova la connessione» e si sceglie il predefinito; la password va solo nel portachiavi di sistema, mai in `settings.json`, e vale solo per quel server e quell'utente. Con un modello che usa i tool compare 📅 accanto a ✉: acceso, vale per la conversazione e il modello può leggere gli appuntamenti di un periodo, in tutti gli account, eventi ripetuti compresi. Di ogni evento vede anche il promemoria, se c'è. Se chiedi di segnare un appuntamento o una scadenza, il modello prepara un evento e lo aggiunge solo dopo la tua conferma nella scheda «Aggiungi al calendario / Rifiuta», uno alla volta: la scheda mostra account, calendario, giorno, ora, fuso orario, luogo, promemoria e nota, e avvisa se la data è già passata. Avvisa anche quando in uno dei tuoi calendari c'è già un evento con lo stesso titolo e lo stesso inizio; decidi tu se aggiungerlo lo stesso. Una scadenza diventa un evento di un giorno intero, di solito con un promemoria alle 9: la scheda dice se c'è e quando. Con ✉ e 📅 accesi insieme il modello può proporti di segnare una scadenza o un appuntamento trovato in una mail: nella nota dell'evento OllaDesk scrive oggetto, mittente e data della mail da cui viene. Gli eventi nuovi vanno nell'account predefinito, se non nomini un altro calendario. Se chiedi di cancellare un evento, la scheda «Cancella l'evento / Rifiuta» lo mostra con il suo promemoria (una nota molto lunga è abbreviata) e senza la tua conferma non succede nulla; OllaDesk non può annullare la cancellazione. Gli eventi che si ripetono e quelli con degli invitati si cancellano solo dal programma del calendario. OllaDesk non modifica gli eventi che ci sono già e non invita nessuno. Il testo degli eventi arriva al modello come dati non fidati e una ricerca web che ne ripete un pezzo viene rifiutata. Se il server Ollama è su un altro computer, un avviso ⚠ dice che gli appuntamenti letti viaggiano fino a lì. Sul telefono «📅 Calendario» compare tra i condivisi, solo da vedere. I calendari iCloud non funzionano: Apple li tiene su un altro server, a cui OllaDesk non manda la password.
- **Companion web** (voce «📱 Companion» della barra laterale, `Ctrl+D`;
  spenta di default): una
  pagina per smartphone e tablet nella rete locale, con le stesse
  conversazioni del PC. Dal telefono si leggono le chat, se ne apre una
  nuova o si continua una esistente: si sceglie il modello, si accende o
  spegne il ragionamento (🧠), se ne sceglie il livello (lo stesso del PC)
  quando il modello ne ha più di uno, e si accende o spegne la ricerca web
  (🌐, con il provider scelto
  sul PC; a ogni apertura della pagina riparte spenta e, finché è accesa,
  la barra di scrittura lo ricorda) e la risposta arriva in streaming, con il
  pulsante ■ per interromperla. Il PC genera una risposta alla volta: se
  sta già rispondendo, il telefono lo segnala e attende. PC e telefono
  restano sincronizzati dal vivo: un messaggio scritto da una parte compare
  sull'altra, l'elenco delle chat sul telefono si aggiorna da solo e un
  pallino indica la conversazione che sta rispondendo. Durante una risposta
  il PC resta libero di aprire altre conversazioni: la risposta continua in
  background e si ritrova riaprendo la sua chat.
  - **Dal telefono:** allegati con 📎 (foto dalla fotocamera o dalla
    galleria, file di testo, PDF e documenti Office, fino a 20 MB ciascuno): le foto vengono
    ridotte sul telefono prima del caricamento e il PC le passa ai modelli
    che leggono le immagini. Dal menu «⋯» di una chat si rinomina, si
    archivia (o ripristina) o si elimina la conversazione, anche dal PC; le
    archiviate stanno in un riquadro chiuso in fondo all'elenco; il pulsante ⧉ sotto ogni
    messaggio ne copia il testo. Con 🧩 si scaricano (con avanzamento e
    «Annulla») ed eliminano i modelli: lo scaricamento avviene sul PC. Resta
    solo sul PC il resto delle impostazioni.
  - **Finestra «Companion»:** raccoglie tutto in un posto: attivazione e
    porta, stato e indirizzo (con «Copia indirizzo»), abbinamento e
    dispositivi. Quando è attiva, anche il pulsante 📱 della barra superiore
    apre la stessa finestra.
  - **Abbinamento:** nella finestra compaiono l'indirizzo, un codice di 6
    cifre valido 2 minuti e una sola volta e, se
    è installato `python3-qrcode` (`python-qrcode` su Arch), un QR code da
    inquadrare. Il telefono riceve un cookie di sessione; «Revoca
    dispositivi» li scollega tutti (se ne ricordano al massimo 20).
  - **Sulla schermata Home:** dal menu del browser «Aggiungi a schermata
    Home» la pagina diventa un'icona con il logo di OllaDesk. Su iPhone e
    iPad si apre a schermo intero, senza barra degli indirizzi, ma ha
    cookie separati da Safari: l'abbinamento va ripetuto la prima volta che
    la si apre dall'icona. Su Android Chrome crea un collegamento (l'app
    installabile vera richiede HTTPS, rinviato a una versione successiva).
  - **Firewall:** il PC deve accettare la porta (predefinita 8765) **dalla
    sola rete locale**, es. firewalld: `sudo firewall-cmd --permanent
    --add-rich-rule='rule family=ipv4 source address=192.168.1.0/24 port
    port=8765 protocol=tcp accept'` e `sudo firewall-cmd --reload`; analogo
    con `ufw allow from 192.168.1.0/24 to any port 8765 proto tcp`.
    Sostituisci `192.168.1.0/24` con la sottorete della tua LAN (la vedi con
    `ip -4 addr`).
  - **Limite noto:** il collegamento è HTTP in chiaro, quindi chi è sulla
    stessa Wi-Fi può intercettare il cookie. Va bene su una rete domestica
    protetta (WPA2/WPA3); non aprire la porta sul router. Nessuna risorsa
    esterna: la pagina funziona anche senza internet.
- **Client Ollama di terze parti** (app per smartphone che parlano con
  l'API di Ollama): la condivisione dell'API delle versioni 0.2.x è stata
  rimossa nella 0.3, perché l'API di Ollama non ha autenticazione e la
  companion web sì. Aggiornando da una 0.2.x con la condivisione attiva,
  dalla 0.3.6 il campo «Server Ollama» che puntava alla sua porta torna da
  solo a `http://localhost:11434`. Chi vuole comunque esporre Ollama in
  rete lo configura nel servizio di sistema, **sotto la propria
  responsabilità**:
  `sudo systemctl edit ollama`, poi nella sezione `[Service]` la riga
  `Environment="OLLAMA_HOST=0.0.0.0"` e `sudo systemctl restart ollama`
  (con la stessa regola del firewall per la porta 11434). Chi raggiunge la
  porta può usare i modelli e la GPU: per l'accesso da fuori casa meglio
  una VPN (es. Tailscale) o un tunnel SSH.
- **Icona nella tray**: la finestra si riduce nell'area di notifica e si
  ripristina con un clic sull'icona (menu: Mostra/nascondi, Esci);
  facoltativamente la chiusura (X) riduce nella tray invece di uscire,
  così la companion web e le generazioni in corso restano attive. Avviando OllaDesk
  una seconda volta compare la finestra già aperta. In Impostazioni → Generale si può far partire
  OllaDesk quando accedi al PC, ridotta nella tray: è spento all'inizio e crea un file in
  `~/.config/autostart`.
- **Scelta del modello**: all'avvio e a ogni nuova conversazione il selettore mostra «Seleziona il modello» e nessun modello è scelto; inviando senza sceglierne uno compare un avviso. Riaprire una conversazione salvata ripristina il modello con cui era nata. Il selettore, anche sul telefono, elenca solo i modelli che sanno chattare: quelli di embedding, decisionali o vocali restano nel gestore dei modelli.
- **Capacità del modello**: accanto al selettore, dei badge mostrano se il modello scelto accetta immagini, ragiona o usa strumenti.
- **Gestione modelli** (pulsante «Modelli» nella sidebar, Ctrl+M): elenco dei
  modelli installati con dimensione/parametri/quantizzazione, **scaricamento**
  di nuovi modelli con barra di avanzamento e annullamento, ed **eliminazione**.
  Il modello selezionato per la conversazione è contrassegnato con «●».
  PC e telefono condividono la stessa operazione: se ne fa una alla volta, si
  vede e si annulla da entrambi, un modello non si elimina mentre il PC
  risponde e non si usa mentre lo si elimina. Chiudendo la finestra lo
  scaricamento continua; riaprendola se ne rivede l'avanzamento.
  Con Ollama 0.40.0, dopo la conversione dei modelli al nuovo motore, l'elenco
  di Ollama riporta lo stesso nome due volte più una voce interna
  `llamacpp:<sha>` ([ollama/ollama#18830](https://github.com/ollama/ollama/issues/18830)):
  OllaDesk mostra ogni modello una volta sola e nasconde la voce interna
  (su disco non cambia nulla; `ollama list` continua a mostrarle).
- **Ricerca web** (🌐 nell'input, grigia da spenta e blu da attiva): prima di
  rispondere, l'app cerca sul web e allega i risultati al contesto. Sotto la
  risposta il blocco richiudibile **«🌐 Fonti»** elenca i risultati usati, con
  la stessa numerazione [1], [2]… che vede il modello (anche sul telefono e
  nelle conversazioni salvate in precedenza). **Provider a scelta** nelle
  impostazioni:
  - *DuckDuckGo*: senza chiave API (può essere temporaneamente bloccato dalla
    sua protezione anti-bot: in quel caso l'app lo segnala chiaramente);
  - *Ollama Cloud*: endpoint ufficiale `ollama.com/api/web_search`, richiede
    la chiave API dell'account ollama.com;
  - *SearXNG*: la tua istanza personale (es. `http://localhost:8888`), via
    API JSON. L'istanza deve avere l'output JSON abilitato. In
    `settings.yml` di SearXNG:

    ```yaml
    search:
      formats:
        - html
        - json
    ```

    Se l'istanza risponde senza risultati perché i suoi motori non hanno
    risposto (tipico a connessioni fredde), l'app riprova una volta e poi
    elenca i motori in errore: di solito aiuta alzare
    `outgoing.request_timeout` o cambiare motori nel `settings.yml`. Se
    duckduckgo o brave vengono bloccati (CAPTCHA, «too many requests»),
    disattivali e attiva bing o startpage:

    ```yaml
    outgoing:
      request_timeout: 6.0
    engines:
      - name: bing
        disabled: false
      - name: startpage
        inactive: false
        disabled: false
      - name: duckduckgo
        disabled: true
    ```

  Un **provider di riserva** facoltativo (predefinito: nessuno; mai lo
  stesso del principale) viene
  provato quando il principale fallisce o non trova nulla, e una nota in
  chat dice quale ha risposto. Il messaggio compare in chat subito, mentre
  la ricerca è in corso.
  Come query viene usata solo la prima riga del messaggio (massimo 200
  caratteri), non l'intero testo. Il numero di risultati è configurabile. I risultati vengono iniettati nel
  prompt dalla GUI (verificato e2e); con gli Strumenti (🔧) attivi e un modello
  che li supporta, invece, è il modello a cercare quando gli serve (vedi sopra).
- **Aggiornamenti Ollama**: all'avvio, al massimo una volta al giorno, l'app
  controlla l'ultima release su GitHub; se è più recente del server in uso,
  l'indicatore di stato in alto a destra mostra «⬆ versione». Un clic
  sull'indicatore apre il menu con l'**aggiornamento in un clic** tramite lo
  script ufficiale (eseguito con `pkexec`, quindi con la password di
  amministratore di KDE), i modelli e l'indirizzo del server. La stessa
  verifica è in Impostazioni → Aggiornamenti, dove si disattiva il controllo
  all'avvio. Solo con un server Ollama su questo computer.
- **Più server**: in Impostazioni → Generale si tiene un elenco di server con
  le API di Ollama, ognuno con nome e indirizzo: per esempio Ollama per l'uso
  normale e il gateway di [Colibrì](https://github.com/JustVugg/colibri)
  (`coli gateway`) per i modelli pesanti. Si cambia con un clic sull'indicatore di
  stato in alto a destra, dove si sceglie anche il modello delle nuove chat, uno
  per server. Una risposta in corso finisce sul server con cui è partita, e una
  chat nata su un altro server lo dice e offre di tornarci. Se un altro server
  di questo PC ha un modello nella GPU, prima di inviare OllaDesk avvisa e
  lascia scegliere: inviare comunque o liberare la GPU. OllaDesk non avvia né
  ferma i server.
- **Aggiornamenti di OllaDesk**: all'avvio, al massimo una volta al giorno,
  l'app controlla su GitHub se è uscita una nuova versione e, in quel caso,
  mostra un avviso nella barra superiore con le istruzioni adatte a come è
  stata installata (.deb, .rpm, AUR, AppImage, pip o sorgenti). Solo un avviso: nessun
  download né installazione automatica. Si può saltare una versione, verificare
  a mano o disattivare il controllo in Impostazioni → Aggiornamenti.
- **Impostazioni** (pagine Generale, Aspetto, Ricerca web, Posta, Calendario, Telegram, Parametri modelli, Aggiornamenti, Aiuto e Info, scelte dal menu a sinistra; F1 apre l'Aiuto, con le funzioni principali e le scorciatoie; Info ha versioni, licenza, collegamenti e «Copia informazioni di sistema» per le segnalazioni): elenco dei server, tema
  scuro/chiaro/**sistema** (segue KDE Plasma, anche a caldo quando lo cambi),
  dimensione del carattere, streaming on/off, invio con Invio, orario nei
  messaggi, esempi di domanda nella pagina iniziale (si possono nascondere), icona nella tray, quantità di contesto
  inviata al modello, archiviazione automatica delle chat inattive, prompt di
  sistema predefinito, risultati ricerca web.
- **Impostazioni → «Parametri modelli»**: profilo di parametri separato
  per ogni modello (temperatura, top_k, top_p, min_p, num_ctx, num_predict,
  penalità di ripetizione/presenza/frequenza, seed, sequenze di stop, mirostat,
  num_gpu, num_thread…). Solo i parametri spuntati vengono inviati a Ollama:
  gli altri restano ai valori predefiniti del server. Ogni profilo può essere
  **salvato** e **ripristinato ai predefiniti** con un clic. La
  finestra di contesto usata per avvisare quando una richiesta è troppo lunga è
  sempre un valore reale: num_ctx di questo profilo, quello del Modelfile, o la
  finestra con cui il server ha caricato il modello (per esempio
  `OLLAMA_CONTEXT_LENGTH`), che OllaDesk legge dopo la prima risposta e ricorda.
  L'avviso dice da dove viene il limite e conta anche le definizioni dei tool; se la
  finestra non è nota non compare. Quando Ollama
  rifiuta una richiesta che supera la finestra, il messaggio lo dice e consiglia
  di alzare num_ctx; una risposta che finisce senza testo ha un avviso invece
  di una bolla vuota.
- Stato della connessione sempre visibile (verde/rosso) con ricontrollo
  automatico ogni 30 s.

## Requisiti

- Python 3.10+ con PySide6 (l'AppImage li include già)
- Un server Ollama in esecuzione (`ollama serve`) con almeno un modello

## Installazione su Arch Linux (AUR)

Il pacchetto [`olladesk`](https://aur.archlinux.org/packages/olladesk) è su
AUR. Con un helper:

```bash
yay -S olladesk
```

oppure a mano:

```bash
git clone https://aur.archlinux.org/olladesk.git && cd olladesk
curl -LO https://github.com/gradia64/OllaDesk/releases/latest/download/olladesk-release-key.asc
gpg --import olladesk-release-key.asc   # impronta: vedi «Verifica delle firme»
makepkg -si
```

Dalla 0.2.5 il PKGBUILD clona da GitHub il tag della versione e makepkg ne
verifica la firma GPG (`?signed` e `validpgpkeys` nel PKGBUILD): se la chiave
di release non è nel tuo portachiavi, o è una copia precedente al 03/10/2026
senza le sottochiavi nuove, la build si ferma. Importala (o reimportala) dal
file `olladesk-release-key.asc` allegato a ogni release
(`gpg --import olladesk-release-key.asc`) dopo averne controllato l'impronta.
Il `prepare()` del PKGBUILD controlla anche che il tag sia firmato dalla
sottochiave dei tag del maintainer e non da quella della CI, che firma solo
gli allegati della release. Il PKGBUILD si pubblica su AUR dalla macchina del
maintainer: la chiave di AUR non sta nella CI.
Ogni release include anche il pacchetto già costruito
(`olladesk-<versione>-1-any.pkg.tar.zst`, installabile con `sudo pacman -U`).

## AppImage (qualunque distribuzione)

Dalla 0.3.4 ogni release include `OllaDesk-<versione>-x86_64.AppImage`: un
solo file con dentro Python, Qt e le dipendenze facoltative (PDF,
portachiavi, QR code), da scaricare e avviare senza installare nulla.

```bash
chmod +x OllaDesk-*-x86_64.AppImage
./OllaDesk-*-x86_64.AppImage
```

Prima di avviarla verifica la firma, come per gli altri file (sezione
«Verifica delle firme»):

```bash
gpg --verify OllaDesk-0.3.4-x86_64.AppImage.sig OllaDesk-0.3.4-x86_64.AppImage
```

**Requisiti.** Sistema a 64 bit x86_64 con glibc 2.34 o più recente:
Debian 12, Ubuntu 22.04, Fedora 35, openSUSE Tumbleweed o successive (è il
minimo di PySide6). Dal sistema l'AppImage usa solo le librerie che ogni
desktop ha già: OpenGL/EGL, xkbcommon e xkbcommon-x11, fontconfig, D-Bus,
GLib, Kerberos (`libgssapi_krb5`) e X11 o Wayland. Per montarsi le serve FUSE
(`fusermount3`, pacchetto `fuse3`); dove manca, per esempio in un
container, si avvia con `./OllaDesk-*.AppImage --appimage-extract-and-run`.
Ollama non è incluso: va installato a parte.

**Menu e icona.** Avviata così com'è, OllaDesk non compare nel menu e nella
barra delle applicazioni ha un'icona generica. Per integrarla usa
[Gear Lever](https://flathub.org/apps/it.mijorus.gearlever) o
[AppImageLauncher](https://github.com/TheAssassin/AppImageLauncher): copiano
l'AppImage in una cartella fissa e installano voce di menu e icona, che su
Plasma compare anche nella barra. Per farlo a mano, dalla cartella in cui
tieni l'AppImage:

```bash
./OllaDesk-*-x86_64.AppImage --appimage-extract 'usr/share/*'   # solo usr/share, circa 1 MB
sed "s|^Exec=.*|Exec=$PWD/$(ls OllaDesk-*-x86_64.AppImage)|" \
    squashfs-root/usr/share/applications/io.github.gradia64.OllaDesk.desktop \
    > ~/.local/share/applications/io.github.gradia64.OllaDesk.desktop
install -Dm644 squashfs-root/usr/share/icons/hicolor/scalable/apps/io.github.gradia64.OllaDesk.svg \
    ~/.local/share/icons/hicolor/scalable/apps/io.github.gradia64.OllaDesk.svg
rm -r squashfs-root
```

**Aggiornamenti.** L'AppImage non si aggiorna da sola: quando esce una
versione nuova, OllaDesk lo segnala (Impostazioni → Aggiornamenti) e indica
il file da scaricare. Basta sostituire il vecchio `.AppImage` con il nuovo
(con Gear Lever o AppImageLauncher, aprendo il file nuovo). Con
l'integrazione a mano il nome del file è scritto nel `.desktop`: dopo
l'aggiornamento ripeti i comandi qui sopra.

**Da sapere.** Chat, impostazioni e dispositivi abbinati sono in
`~/.config/olladesk`, la stessa cartella del `.deb` e del pacchetto AUR:
passando all'AppImage ritrovi tutto, ma non aprire due OllaDesk insieme. La
chiave API passa dal portachiavi tramite Secret Service (KWallet su Plasma,
GNOME Keyring altrove). Solo x86_64: niente build per ARM.

## Flatpak (fino alla 0.5.2)

Le release fino alla 0.5.2 includevano un bundle Flatpak
(`OllaDesk-<versione>.flatpak`). Dalla 0.6 non si costruisce più e OllaDesk
non andrà su Flathub: usa l'AppImage, il `.deb`, l'`.rpm` o il pacchetto AUR.

Se avevi installato il bundle, chat e impostazioni sono in
`~/.var/app/io.github.gradia64.OllaDesk/config/olladesk`. Per tenerle,
installa prima un altro pacchetto, avvialo una volta e chiudilo, poi copia la
cartella sopra quella nuova (se `~/.config/olladesk` ha già delle chat sue,
salvala prima altrove) e togli il Flatpak:

```bash
flatpak kill io.github.gradia64.OllaDesk 2>/dev/null
mkdir -p ~/.config
cp -a ~/.var/app/io.github.gradia64.OllaDesk/config/olladesk ~/.config/
flatpak uninstall --user io.github.gradia64.OllaDesk
```

I telefoni abbinati seguono la cartella e la chiave API è già nel portachiavi
di sistema. Le immagini incollate nelle vecchie chat si leggono ancora dalla
cartella del Flatpak: `flatpak uninstall` la lascia al suo posto, non
cancellarla.

## Installazione su Fedora e openSUSE

Scarica `olladesk-<versione>-1.noarch.rpm` dall'ultima
[release su GitHub](https://github.com/gradia64/OllaDesk/releases/latest)
e installalo: le dipendenze (Python 3.10+, PySide6 e il plugin SVG di Qt)
arrivano dai repository della distribuzione. Un solo pacchetto per Fedora,
openSUSE Tumbleweed e Leap 16; Leap 15.6 è troppo vecchia (Python 3.6).

```bash
sudo dnf install ./olladesk-*-1.noarch.rpm                           # Fedora
sudo zypper install --allow-unsigned-rpm ./olladesk-*-1.noarch.rpm    # openSUSE
```

Il pacchetto non ha la firma al suo interno, per questo zypper chiede
`--allow-unsigned-rpm`: controlla il file `.sig` come spiegato più sotto nella
sezione su Debian. Installa gli stessi file del `.deb`; per disinstallarlo
`sudo dnf remove olladesk` o `sudo zypper remove olladesk`.

Per costruire e provare il pacchetto (servono git e docker):

```bash
scripts/build-rpm.sh        # produce dist/olladesk-<versione>-1.noarch.rpm
scripts/test-rpm.sh         # lo installa e lo avvia su Fedora e openSUSE
```

## Installazione su Debian

### Dal pacchetto .deb (consigliata)

Scarica `olladesk_<versione>_all.deb` dall'ultima
[release su GitHub](https://github.com/gradia64/OllaDesk/releases/latest)
e installalo: apt risolve da solo le dipendenze (Python 3.10+ e i moduli
PySide6 di Qt core/gui/widgets/network):

```bash
sudo apt install ./olladesk_*_all.deb
```

Il pacchetto installa il launcher `/usr/bin/olladesk`, la voce «OllaDesk»
nel menu applicazioni con la relativa icona, la manpage e il changelog;
la disinstallazione è `sudo apt remove olladesk`.

### Verifica delle firme

Dalla 0.2.3 ogni file della release ha una firma GPG staccata (`.sig`) fatta
con la chiave di release del progetto, pubblicata come
`olladesk-release-key.asc` nella release e in `packaging/` nel repository.
Dalla 0.2.5 firmano due sottochiavi della stessa chiave, con ruoli separati:
una i tag git (solo il maintainer), l'altra gli allegati (la CI). L'impronta
da controllare resta quella della chiave primaria:

```
gradia (OllaDesk release signing) <gradia@disroot.org>
ed25519  5B16 6C1B 4AD7 428C 74A0  7D5B A337 0987 A057 6694
```

Dopo l'import controlla che l'impronta mostrata da gpg coincida, poi:

```bash
gpg --import olladesk-release-key.asc
gpg --verify olladesk_0.3.4_all.deb.sig olladesk_0.3.4_all.deb
# oppure tutto in una volta:
gpg --verify SHA256SUMS.sig SHA256SUMS && sha256sum -c --ignore-missing SHA256SUMS
```

Per costruire il pacchetto dai sorgenti (serve `dpkg-deb`, presente su
qualunque Debian):

```bash
scripts/build-deb.sh        # produce dist/olladesk_<versione>_all.deb
```

### Dai sorgenti

Con i pacchetti di Debian:

```bash
sudo apt install python3-pyside6 qt6-svg-plugins
```

oppure via pip (ambiente virtuale):

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

poi avvia dalla cartella del progetto:

```bash
python3 main.py
# oppure
python3 -m olladesk
```

### Come pacchetto Python (pipx/pip)

```bash
pipx install .            # oppure: pip install --user .
olladesk                  # entry point creato da pyproject.toml
```

Nel `.desktop` puoi allora usare `Exec=olladesk` al posto del percorso assoluto.

### Integrazione con KDE Plasma (menu applicazioni)

```bash
cp io.github.gradia64.OllaDesk.desktop ~/.local/share/applications/
install -Dm644 olladesk/assets/olladesk.svg \
    ~/.local/share/icons/hicolor/scalable/apps/io.github.gradia64.OllaDesk.svg
update-desktop-database ~/.local/share/applications
```

Il `.desktop` usa `Exec=olladesk` (l'entry point installato con `pipx`/`pip`)
e `Icon=io.github.gradia64.OllaDesk` (l'icona copiata qui sopra nel tema
`hicolor`). Se avvii l'app dai sorgenti senza installarla, sostituisci `Exec=`
con `python3 /percorso/di/OllaDesk/main.py`.

Fino alla 0.3.3 i file si chiamavano `olladesk.desktop` e `olladesk.svg`: se
li avevi copiati a mano, cancellali per non avere OllaDesk due volte nel menu.

## Scorciatoie

| Scorciatoia | Azione                          |
|-------------|---------------------------------|
| `Ctrl+N`    | Nuova conversazione             |
| `Ctrl+B`    | Mostra/nascondi la sidebar      |
| `Ctrl+K`    | Cerca tra le conversazioni      |
| `Ctrl+M`    | Gestione modelli (download/rimozione) |
| `Ctrl+T`    | Attività programmate |
| `Ctrl+D`    | Companion web (telefono e tablet) |
| `Ctrl+,`    | Apri le impostazioni            |
| `F1`        | Aiuto: funzioni principali e scorciatoie |
| `Invio`     | Invia il messaggio (attivabile) |
| `Ctrl+Invio` | Invia il messaggio (sempre)    |
| `Shift+Invio` | A capo                        |

## Parametri dei modelli

Nella scheda «Parametri modelli» ogni riga ha una casella di
personalizzazione: **solo i parametri spuntati** vengono inclusi nell'opzione
`options` della richiesta a `/api/chat`; gli altri restano ai valori di
default di Ollama, quindi «Ripristina predefiniti» equivale a non inviare più
nessuna personalizzazione.

I profili sono salvati per-modello in `~/.config/olladesk/model_params.json`
e vengono applicati automaticamente al modello selezionato nella chat.

## File di configurazione

Tutto è salvato in `$XDG_CONFIG_HOME/olladesk` (di default
`~/.config/olladesk`). Se esiste una configurazione del vecchio nome
(`~/.config/ollama-gui`), viene migrata automaticamente al primo avvio:

| Percorso            | Contenuto                          |
|---------------------|------------------------------------|
| `settings.json`     | Impostazioni della GUI (la chiave API e la password della posta viaggiano nel portachiavi di KDE, se disponibile) |
| `model_params.json` | Profili di parametri per modello   |
| `chats/index.json`  | Indice delle conversazioni (solo metadati) |
| `olladesk.lock`     | File vuoto che impedisce a due copie di usare la stessa cartella; può restare lì |
| `projects.json`     | Progetti (id, nome e impostazioni); a quale progetto appartiene una chat sta nel file della chat |
| `schedules.json`    | Attività programmate, con l'esito dell'ultima esecuzione; le risposte stanno nelle loro chat |
| `chats/<id>.json`   | Una conversazione per file: salvare un messaggio non riscrive l'archivio |
| `attachments/`      | Immagini incollate dagli appunti (cartella privata, permessi 700) |

Il vecchio `chats.json` monolitico viene migrato automaticamente al primo
avvio (lasciato come `chats.json.bak`). Gli allegati sono referenziati per
percorso e il loro testo viene allegato al contesto solo nel turno in cui
vengono inviati.

## Test

Smoke test offscreen (avvia la GUI, chatta davvero con Ollama, salva/ripristina
i parametri e salva screenshot in `/tmp/olladesk_shots`):

```bash
python3 tests/gui_smoke.py      # funzionalità base
python3 tests/gui_features.py   # allegati, ricerca web, modelli, aggiornamenti
python3 tests/gui_errors.py     # percorsi di errore (server offline)
python3 tests/unit_test.py      # unit test delle funzioni pure (senza rete)
python3 tests/repro_qthread_crash.py  # chiusura dialoghi con worker bloccati (senza rete)
python3 tests/release_tools_test.py   # script di rilascio: firma dei tag e degli allegati (senza rete)
```

Gli script `gui_*.py` sono collaudi end-to-end (richiedono Ollama e, per la
ricerca web, la rete). `pytest` raccoglie solo `tests/unit_test.py`;
gli altri script senza rete (`release_tools_test.py`, `engine_test.py`, i
test della companion e `sync_test.py`) hanno il loro runner e si eseguono
con `python3` (`tests/conftest.py`). La configurazione di prova vive in una
cartella temporanea nuova a ogni esecuzione.

```bash
python3 tests/offline_app_update.py   # controllo aggiornamenti con finto GitHub (senza rete)
python3 tests/engine_test.py          # motore di chat con finto Ollama (senza rete)
python3 tests/task_runner_test.py     # attività programmate con finto Ollama (senza rete)
python3 tests/task_report_test.py     # avviso delle attività con finto Telegram (senza rete)
python3 tests/companion_test.py       # companion web: server, abbinamento, lettura (senza rete)
python3 tests/companion_send_test.py  # companion web: invio e streaming SSE (senza rete)
python3 tests/sync_test.py            # sincronizzazione telefono-PC dal vivo (senza rete)
python3 tests/companion_models_test.py  # companion web: scarica ed elimina modelli (senza rete)
```

La CI (`.github/workflows/release.yml`) esegue unit test e test offline a ogni
push e pull request; sui tag `v*` costruisce tarball, `.deb`, `.rpm`,
AppImage e pacchetto Arch, li firma e pubblica la release GitHub (AUR lo pubblica il maintainer con `scripts/aur-release.sh`). L'AppImage si
prova con `packaging/appimage/smoke-test.sh`, che esegue i test offline con
il suo Python. Dettagli per chi pubblica:
[packaging/README.md](packaging/README.md).

Per leggere i PDF come allegati:

```bash
pip install pypdf    # oppure: sudo apt install python3-pypdf
```

## Struttura del progetto

```
main.py                     punto di ingresso
olladesk/
  app.py                    avvio dell'applicazione
  config.py                 persistenza (settings, parametri, chat) + migrazione
  theme.py                  temi scuro/chiaro/sistema (Fusion + QSS)
  md.py                     Markdown → HTML (subset Qt rich text)
  i18n.py                   traduzioni dell'interfaccia (cataloghi in locale/*.po)
  icons.py                  icone Lucide (SVG in assets/icons, licenza ISC)
  context.py                allegati: testo/PDF/immagini come contesto
  office.py                 testo di .docx/.doc/.xlsx/.xls/.odt/.ods
  web_search.py             ricerca web (DuckDuckGo/Ollama Cloud/SearXNG) + worker, tool web_search e fetch_page
  servers.py                server a cui collegarsi: elenco, scelta, modello predefinito
  updater.py                aggiornamenti di Ollama (release GitHub + pkexec)
  app_update.py             aggiornamenti di OllaDesk (solo controllo e avviso)
  ollama_client.py          client API Ollama (stdlib) + worker QThread
  net.py                    richieste HTTP con almeno TLS 1.2 (Ollama, ricerche, aggiornamenti)
  single_instance.py        una copia alla volta: il secondo avvio mostra la finestra aperta
  netinfo.py                indirizzi di rete locale (per la companion web)
  engine.py                 motore di chat: conversazioni, generazione, salvataggio
  tools.py                  strumenti per il modello: registro, chiamate, esecuzione
  file_tools.py             tool di lettura sulle cartelle e i file allegati alla chat
  write_tools.py            tool di scrittura con conferma (diff) e copie per l'annullamento
  command_tools.py          run_command: comandi della shell con conferma, Stop e tetto di tempo
  mail.py                   posta IMAP: lettura (EXAMINE, BODY.PEEK) e bozze (APPEND), Gmail
  mail_jobs.py              lavori su molte mail: elenco, gruppi, conteggi e somme
  mail_tools.py             tool search_mail, read_mail, read_mail_attachment, list_mail_folders, mark_mail_read e save_mail_draft
  calendar_dav.py           calendario CalDAV: lettura, creazione e cancellazione di eventi (solo libreria standard)
  autostart.py              avvio con la sessione: file in ~/.config/autostart
  calendar_account.py       account del calendario: modelli pronti, password nel portachiavi, errori spiegati
  calendar_tools.py         tool list_events, add_event e delete_event (ogni aggiunta e cancellazione confermata dall'utente)
  mail_account.py           account dalle impostazioni, modelli pronti, errori spiegati
  document.py               documenti (.pdf, .docx, .odt) dal Markdown per write_document
  export.py                 esportare una chat in .md, .pdf, .docx o .odt
  schedule.py               orari delle attività programmate: prossima esecuzione, orari saltati, file
  task_checks.py            importi e date delle righe cercati nei testi letti
  task_mails.py             mail già trattate da un'attività
  desktop_notify.py         notifiche del desktop, con il clic
  task_report.py            avviso delle attività su Telegram: resoconto e testata
  task_runner.py            esecuzione delle attività programmate
  task_text.py              orari, prossima esecuzione ed esito in parole
  task_writes.py            che cosa può scrivere un'attività, e che cosa ha scritto
  telegram.py               invio a Telegram e dati coperti prima
  spreadsheet.py            fogli di calcolo (.xlsx, .ods) per write_spreadsheet, solo libreria standard
  payments.py               pagamenti PayPal abbinati alla loro fattura
  sheet_edit.py             righe aggiunte e celle corrette in un .xlsx (edit_spreadsheet)
  workers.py                registro dei worker QThread attivi e in arresto
  companion.py              companion web: server HTTP in LAN e abbinamento
  web/                      pagina mobile della companion (HTML, CSS, JS, manifest e icone)
  assets/icons/             icone Lucide (SVG, licenza ISC)
  main_window.py            finestra principale, client del motore di chat
  widgets/
    about.py                pagina Info (versioni, licenza, copia info di sistema)
    chat_area.py            area messaggi + input (allegati, ricerca web)
    mail_account_dialog.py  dialogo di un account di posta (modulo, prova)
    project_dialog.py       finestra delle impostazioni di un progetto (cartelle, modello, istruzioni)
    access_fields.py        campi comuni di progetti e attività (cartelle, modello, casella)
    task_dialog.py          finestre delle attività programmate
    export_dialog.py        finestra per esportare una conversazione
    calendar_settings.py    Impostazioni → Calendario: elenco degli account e prova della connessione
    message.py              bolle dei messaggi
    sidebar.py              elenco conversazioni
    model_params.py         definizioni ed editor dei parametri
    steppers.py             campi numerici con pulsanti tondi −/+
    model_manager.py        dialog scaricamento/eliminazione modelli
    ollama_update.py        aggiornamento di Ollama (impostazioni e indicatore di stato)
    server_settings.py      Impostazioni → Generale: elenco dei server e dialogo di uno
    telegram_settings.py    Impostazioni → Telegram: bot e messaggio di prova
    settings_dialog.py      finestra impostazioni (2 schede + aggiornamenti)
    companion_dialog.py     finestra della companion: servizio, abbinamento, dispositivi
tests/gui_smoke.py          collaudo automatico offscreen (base)
tests/gui_features.py       collaudo automatico offscreen (funzionalità extra)
tests/gui_errors.py         collaudo percorsi di errore (offline)
tests/unit_test.py          unit test delle funzioni pure
tests/repro_qthread_crash.py regressione: dialoghi distrutti con worker bloccati
tests/offline_app_update.py controllo aggiornamenti di OllaDesk (finto GitHub)
tests/engine_test.py        motore di chat (finto Ollama)
tests/task_runner_test.py   attività programmate (finto Ollama)
tests/task_report_test.py   avviso su Telegram (finto Telegram)
tests/companion_test.py     companion web (server, abbinamento, lettura)
tests/companion_send_test.py companion web (invio, streaming SSE, stop)
tests/sync_test.py          sincronizzazione telefono-PC dal vivo
tests/companion_models_test.py companion web (scarica ed elimina modelli)
tests/fake_ollama.py        finto server Ollama per i test offline
tests/companion_client.py   client HTTP/SSE per i test della companion
tests/release_tools_test.py script di rilascio (chiavi e repository temporanei)
io.github.gradia64.OllaDesk.desktop  voce per il menu applicazioni (ID dell'app)
io.github.gradia64.OllaDesk.metainfo.xml  metadati AppStream (centri software)
packaging/                  file comuni .deb/Arch, spec rpm, modello PKGBUILD, AppImage, chiave di release
scripts/                    build (.deb, .rpm, AppImage, sorgenti, Arch), firma, pubblicazione AUR,
                            icone web, screenshot (docs/screenshots/, per AppStream),
                            i18n (aggiornamento/controllo cataloghi gettext)
```

## Licenza

Questo progetto è distribuito sotto licenza **GNU General Public License
v3.0**: vedi il file [LICENSE](LICENSE).
