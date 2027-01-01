"""Contenuto delle pagine «Info» e «Aiuto» delle impostazioni.

Qui ci sono solo dati e testi (tradotti con i cataloghi di i18n); le pagine
le costruisce SettingsDialog. I collegamenti sono costanti del progetto: le
etichette che li mostrano aprono solo indirizzi https di GitHub.
"""
from __future__ import annotations

import os
import platform
import sys

from .. import __version__, app_update
from ..i18n import N_, _

REPO_URL = "https://github.com/gradia64/OllaDesk"
MAINTAINER = "gradia <gradia@disroot.org>"
LICENSE_NAME = "GPL-3.0-or-later"
# chiave primaria che certifica le due sottochiavi di firma (tag e allegati):
# la stessa impronta del README, sezione «Verifica delle firme»
RELEASE_KEY = "ed25519  5B16 6C1B 4AD7 428C 74A0  7D5B A337 0987 A057 6694"

# (etichetta, indirizzo)
LINKS = (
    (N_("Codice sorgente"), REPO_URL),
    (N_("Note di rilascio"), f"{REPO_URL}/releases"),
    (N_("Segnala un problema"), f"{REPO_URL}/issues"),
    (N_("Segnala una vulnerabilità (privata)"), f"{REPO_URL}/security/advisories/new"),
    (N_("Licenza"), f"{REPO_URL}/blob/main/LICENSE"),
)


def install_label(method: str) -> str:
    return {
        "deb": _("pacchetto .deb"), "arch": _("pacchetto AUR"), "appimage": "AppImage",
        "rpm": _("pacchetto .rpm"), "source": _("sorgenti (git)"), "pip": _("pacchetto Python"),
    }.get(method, method)


def _os_name() -> str:
    try:
        with open("/etc/os-release", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("PRETTY_NAME="):
                    return line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return platform.system()


def component_versions() -> str:
    """«Python 3.13.5 · Qt 6.11.2 · PySide6 6.11.2»."""
    try:
        import PySide6
        from PySide6.QtCore import qVersion
        qt, pyside = qVersion(), PySide6.__version__
    except ImportError:   # pragma: no cover - l'app non parte senza PySide6
        qt = pyside = "?"
    return f"Python {platform.python_version()} · Qt {qt} · PySide6 {pyside}"


def system_info(ollama_version: str = "") -> str:
    """Testo da incollare in una segnalazione: versioni e ambiente, niente
    dati personali (né percorsi, né indirizzi, né impostazioni)."""
    from .. import i18n
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "?")
    session = os.environ.get("XDG_SESSION_TYPE", "?")
    lines = [
        f"OllaDesk {__version__} ({app_update.install_method()})",
        component_versions(),
        f"Ollama {ollama_version or '?'}",
        f"{_os_name()} · {platform.machine()} · {desktop} ({session})",
        f"lingua: {i18n.language()} · {sys.platform}",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------- aiuto

# (titolo, testo): testo semplice, le righe che iniziano con «•» sono elenchi
HELP_SECTIONS = (
    (N_("Per iniziare"), N_(
        "OllaDesk parla con Ollama, che deve essere in esecuzione su questo computer "
        "o in rete (Impostazioni → Generale → «Server»).\n"
        "• Scegli il modello in alto e scrivi il messaggio: Invio lo invia, Shift+Invio va a capo.\n"
        "• Per scaricare o rimuovere modelli: «Modelli» nella barra laterale (Ctrl+M).\n"
        "• L'indicatore in alto a destra mostra lo stato di Ollama; un clic apre versione, "
        "aggiornamento, modelli e indirizzo del server.")),
    (N_("Conversazioni"), N_(
        "• «＋» in alto o Ctrl+N: nuova conversazione.\n"
        "• L'elenco è diviso per data; il campo di ricerca (Ctrl+K) filtra i titoli.\n"
        "• Tasto destro su una conversazione: rinomina, archivia, esporta o elimina.\n"
        "• «Esporta…» la salva in un file Markdown, PDF, Word o OpenDocument. Ragionamento e "
        "strumenti usati ci entrano solo se lo scegli; di allegati e immagini resta il nome.\n"
        "• L'archivio (accanto al campo di ricerca) contiene le conversazioni archiviate: "
        "non sono eliminate e si ripristinano con il tasto destro.\n"
        "• OllaDesk si apre una volta sola: se la avvii di nuovo compare la finestra già aperta.")),
    (N_("Progetti"), N_(
        "Un progetto raccoglie le conversazioni sullo stesso tema, in cima alla barra laterale.\n"
        "• La cartella con il + accanto a «Nuova chat» crea un progetto; il + accanto al suo nome "
        "vi apre una conversazione nuova. Con il tasto destro su una conversazione la sposti in "
        "un progetto o la togli.\n"
        "• Tasto destro sul progetto → «Impostazioni del progetto…»: cartelle e file, strumenti, "
        "modello, casella e calendario con cui nascono le conversazioni nuove. Quelle che ci "
        "sono già tengono le loro.\n"
        "• Le istruzioni scritte lì valgono in tutte le conversazioni del progetto. Per esempio: "
        "«Nel riepilogo scrivi le date come 2026-12-31.»\n"
        "• Eliminare un progetto non elimina le sue conversazioni.")),
    (N_("Allegati e cartelle"), N_(
        "Con la graffetta nell'input, trascinando o incollando:\n"
        "• file di testo e codice, PDF, documenti Word, Excel e OpenDocument: il modello ne riceve il testo;\n"
        "• immagini, per i modelli che leggono le immagini (badge con l'occhio accanto al modello);\n"
        "• una cartella intera, con i file di testo, codice, PDF e documenti che contiene.\n"
        "I file si leggono al momento dell'invio; un documento molto grande viene allegato in parte, con un avviso.")),
    (N_("Ricerca web"), N_(
        "Il globo nell'input allega al prossimo messaggio i risultati di una ricerca online. Con "
        "gli strumenti accesi è il modello a decidere che cosa cercare e quali pagine leggere. Il"
        " servizio (DuckDuckGo, Ollama Cloud o una tua istanza SearXNG) si sceglie in "
        "Impostazioni → Ricerca web; le fonti compaiono sotto la risposta.")),
    (N_("Strumenti: file e comandi"), N_(
        "La chiave inglese nell'input compare con i modelli che usano gli strumenti. Per ogni "
        "conversazione sceglie che cosa può fare il modello con le cartelle e i file allegati:\n"
        "• «Solo lettura»: elencare, leggere e cercare nei file;\n"
        "• «Scrivere file»: anche creare e modificare file di testo, fogli di calcolo e "
        "documenti, spostare e rinominare file e cartelle;\n"
        "• «Accesso completo»: anche mettere nel cestino ed eseguire comandi.\n"
        "In un foglio .xlsx che c'è già il modello può aggiungere righe o correggere celle: il "
        "resto del foglio non cambia. Prima di sostituire un foglio o un documento OllaDesk ne "
        "salva una copia nella cartella «Copie di sicurezza», lì accanto.\n"
        "Modifiche e comandi aspettano la tua conferma nella conversazione. «Annulla le "
        "modifiche» sotto la risposta rimette a posto i file, ma non gli effetti di un comando.")),
    (N_("Posta"), N_(
        "Aggiungi un account in Impostazioni → Posta, poi accendi la busta nell'input: vale per "
        "quella conversazione e serve un modello che usa gli strumenti.\n"
        "• Il modello cerca e legge le mail e gli allegati di testo, PDF e documenti. Per "
        "esempio: «Cosa devo pagare questa settimana?»\n"
        "• Con la tua conferma salva una bozza di risposta o segna una mail come letta. Non "
        "invia, non sposta e non cancella nulla: la bozza la mandi tu dal tuo programma di posta.\n"
        "• Con una cartella allegata e gli strumenti su «Scrivere file» o «Accesso completo» "
        "salva gli allegati originali (PDF, immagini, documenti, XML e P7M) nella cartella, con la tua conferma. I "
        "file che ci sono già non vengono sovrascritti.\n"
        "• Se chiedi le ricevute, una mail senza allegato si salva in PDF con mittente, data, oggetto e "
        "testo originale. Non scarica niente dalla rete, quindi le immagini mancano. È una copia "
        "leggibile, non un documento fiscale.\n"
        "• Su molte mail lavora a gruppi e alla fine mostra il resoconto. Se si interrompe, "
        "scrivi «continua» nella stessa conversazione.\n"
        "• Con più account, la freccia accanto alla busta sceglie la casella.")),
    (N_("Calendario"), N_(
        "Aggiungi un account CalDAV (Nextcloud, Disroot, Fastmail, Radicale o un altro) in "
        "Impostazioni → Calendario, poi accendi il calendario nell'input, come per la posta.\n"
        "• Chiedi gli impegni di un periodo: «Che impegni ho sabato?»\n"
        "• Con la tua conferma il modello aggiunge un evento, con il promemoria se lo chiedi, o "
        "ne cancella uno. Se un evento uguale c'è già, la conferma lo segnala. La cancellazione "
        "non si può annullare da OllaDesk.\n"
        "• Con la busta e il calendario accesi insieme può segnare una scadenza trovata in una "
        "mail.\n"
        "• Non modifica gli eventi che ci sono già e non invita persone; gli eventi che si "
        "ripetono e quelli con invitati si cancellano dal programma del calendario.")),
    (N_("Attività programmate"), N_(
        "«Attività» nella barra laterale (Ctrl+T) fa partire una richiesta da sola: una volta, "
        "ogni giorno, in certi giorni della settimana o del mese, ogni tot ore. Per esempio: "
        "«Riassumi le mail arrivate da ieri e gli impegni di oggi», ogni giorno alle 8.\n"
        "• OllaDesk deve essere aperta, anche solo nella tray: in Impostazioni → Generale puoi farla "
        "partire da sola quando accedi al PC. Un orario saltato si recupera una "
        "volta sola, se lo vuoi.\n"
        "• Per ogni attività scegli modello, cartelle, casella, calendario e ricerca web. Se non "
        "le dai altri permessi legge soltanto.\n"
        "• Se lo permetti, scrive nelle cartelle e nei file scelti senza conferma: crea, cambia e "
        "salva gli allegati, non elimina. Di ogni file cambiato resta prima una copia. "
        "Se sparirebbero delle righe si ferma. In fondo alla chat c'è l'elenco di ciò che ha scritto.\n"
        "• Importi e date delle righe nuove si cercano nelle mail e nei file letti: se non ci sono la "
        "cella resta vuota e la riga è segnalata. Il controllo dice che il numero c'è, non che sia il "
        "totale giusto.\n"
        "• Un pagamento PayPal la cui fattura è nel foglio va nelle note di quella riga e non diventa "
        "un'altra spesa: serve lo stesso importo, e la stessa data o lo stesso fornitore entro 7 giorni. "
        "Nel dubbio la riga resta, segnata da controllare. Vale anche in chat, con la posta accesa.\n"
        "• 25 USD non sono 25 €: un importo in un'altra valuta resta scritto com'è, senza conversione, "
        "e in fondo alla chat c'è un totale per ogni valuta. Contano le righe con una data; una colonna "
        "che contiene formule non si somma. Si riconoscono euro, dollari, sterline e "
        "franchi svizzeri.\n"
        "• Le mail già trattate, con gli allegati salvati e la riga nel foglio, le esecuzioni dopo non "
        "le riprendono. L'esito dice quante sono; «Ricomincia da capo» le rimette da fare. Con i fogli "
        ".csv vengono rilette ogni volta.\n"
        "• Tre permessi a parte, spenti all'inizio: spostare e rinominare i file, preparare bozze di "
        "risposta, aggiungere eventi al calendario. Le bozze non partono mai da sole e una mail ne "
        "riceve una sola; un evento che c'è già non si ripete. Non elimina file, mail o eventi.\n"
        "• Con «Periodo» le date le calcola OllaDesk: mese precedente, ultimi giorni o dall'ultima "
        "esecuzione riuscita. Le ricerche nella posta non ne escono.\n"
        "• Ogni attività ha la sua chat, con tutte le risposte. Se ci scrivi tu, vale come una "
        "conversazione normale.\n"
        "• Quando finisce arriva una notifica con l'esito; il clic "
        "apre la chat. Non riporta la risposta del modello.\n"
        "• «Avvisami su Telegram» manda anche un breve resoconto scritto dal modello, con il bot che "
        "imposti in Impostazioni → Telegram. Importi, email, IBAN e percorsi si coprono; i nomi di "
        "persone e aziende no. Il testo mandato resta nella chat.\n"
        "• Se manca qualcosa, come il modello o la casella, non parte e l'elenco dice perché. Se "
        "Ollama non risponde o il portachiavi è chiuso riprova dopo 10 minuti.\n"
        "• «Esegui ora» la prova subito, anche se è sospesa.")),
    (N_("Ragionamento"), N_(
        "Il cervello nell'input attiva o spegne il ragionamento dei modelli che lo supportano "
        "(badge con il cervello accanto al modello). Il pensiero compare sopra la risposta, "
        "in un blocco che si apre e si chiude.\n"
        "• Se il modello ha più livelli, la freccia accanto al cervello li elenca: la scelta "
        "resta salvata per quel modello e accende il ragionamento. I livelli bassi di solito "
        "rispondono prima.\n"
        "• «min» accanto al cervello spento: quel modello non può smettere di ragionare e usa "
        "il suo livello più basso.\n"
        "• Il livello si sceglie anche dal telefono, ed è lo stesso del PC.")),
    (N_("Risposte e codice"), N_(
        "• Ogni blocco di codice ha il nome del linguaggio e «Copia».\n"
        "• Il pulsante di copia del messaggio compare passando con il mouse.\n"
        "• Il pulsante di invio diventa un quadrato durante la risposta: premilo per interromperla.")),
    (N_("Companion web: OllaDesk dal telefono"), N_(
        "«Companion» nella barra laterale (Ctrl+D) avvia una pagina web per il telefono, sulla "
        "stessa rete. Il telefono si abbina con un codice di 6 cifre o con il QR code; le "
        "conversazioni sono le stesse del PC, con i progetti in cima all'elenco: una conversazione "
        "creata lì dentro nasce con le impostazioni del progetto. Modifiche ai file, comandi, bozze ed eventi si "
        "confermano solo dal PC.")),
    (N_("Modelli e parametri"), N_(
        "In Impostazioni → Parametri modelli ogni modello ha i suoi parametri (temperatura, "
        "finestra di contesto…): si inviano solo quelli spuntati. In Impostazioni → Generale "
        "si scrivono il prompt di sistema e quanti messaggi precedenti inviare.")),
    (N_("Più server"), N_(
        "In Impostazioni → Generale si aggiungono altri server con le API di Ollama, per esempio il "
        "gateway di Colibrì per i modelli pesanti. Si passa dall'uno all'altro con un clic sullo stato "
        "in alto a destra; lì si sceglie anche il modello delle nuove chat, uno per server. "
        "OllaDesk non avvia i server. Se un altro server di questo PC occupa la GPU, "
        "prima di inviare lo dice e lascia scegliere.")),
    (N_("Se qualcosa non va"), N_(
        "• «offline» in alto: controlla che Ollama sia avviato (ollama serve) e l'indirizzo del "
        "server.\n"
        "• Il modello dimentica l'inizio della conversazione: aumenta «num_ctx» nei parametri del"
        " modello o riduci allegati e messaggi inviati.\n"
        "• Mancano la chiave inglese, la busta o il calendario: scegli un modello che usa gli "
        "strumenti (badge con la chiave inglese accanto al modello); per posta e calendario serve"
        " anche un account nelle Impostazioni.\n"
        "• Posta o calendario rifiutano la password: con la verifica in due passaggi serve una "
        "password per app, che si crea nelle impostazioni di quel servizio.\n"
        "• Un'attività è «finita a metà»: il modello ha usato tutti i passaggi o il contesto era pieno. "
        "Falla ripartire con «Esegui ora» e riprende le mail non ancora trattate; se succede spesso, "
        "dividila in due attività.\n"
        "• Per una segnalazione: Impostazioni → Info → «Copia informazioni di sistema».")),
)

# (tasti, descrizione): i nomi dei tasti con «Invio» si traducono
SHORTCUTS = (
    ("Ctrl+N", N_("Nuova conversazione")),
    ("Ctrl+K", N_("Cerca tra le conversazioni")),
    ("Ctrl+B", N_("Mostra o nasconde la barra laterale")),
    ("Ctrl+M", N_("Gestione dei modelli")),
    ("Ctrl+T", N_("Attività programmate")),
    ("Ctrl+D", N_("Companion web")),
    ("Ctrl+,", N_("Impostazioni")),
    ("F1", N_("Questo aiuto")),
    (N_("Ctrl+Invio"), N_("Invia sempre, anche con «Invio rapido» spento")),
    (N_("Shift+Invio"), N_("A capo nel messaggio")),
)
