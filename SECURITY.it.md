<p align="center">
  <a href="SECURITY.md"><img src="https://img.shields.io/badge/Lang-English-green?style=for-the-badge" alt="English"></a>
</p>

# Sicurezza

## Versioni supportate

OllaDesk è un progetto personale: le correzioni di sicurezza escono solo
nell'ultima release pubblicata. Chi usa una versione precedente deve
aggiornare.

| Versione                 | Correzioni di sicurezza |
| ------------------------ | ----------------------- |
| [ultima release][latest] | ✅                      |
| versioni precedenti      | ❌ (aggiornare)         |

[latest]: https://github.com/gradia64/OllaDesk/releases/latest

## Come segnalare una vulnerabilità

Non aprire una issue pubblica. Usa la segnalazione privata di GitHub:
scheda **Security** del repository → **Report a vulnerability**
(<https://github.com/gradia64/OllaDesk/security/advisories/new>).

Indica la versione di OllaDesk, il sistema operativo, i passi per
riprodurre il problema e l'impatto che ti aspetti. Di norma rispondo entro
una settimana; la correzione esce in una nuova release, e la segnalazione
viene resa pubblica (con il tuo nome, se lo desideri) dopo il rilascio.

## Perimetro

Rientrano nel perimetro soprattutto:

- la **companion web** (`olladesk/companion.py`, `olladesk/web/`): accesso
  senza abbinamento, aggiramento del codice di 6 cifre o del limite ai
  tentativi, furto del token di sessione con mezzi diversi dall'ascolto
  della rete (vedi sotto), esposizione di dati che la pagina non deve
  mostrare (percorsi dei file, allegati, risultati web completi);
- gli **strumenti del modello**: un testo ostile (mail, evento, file, pagina
  web) che porta a una scrittura, un comando, una bozza o una modifica del
  calendario senza la conferma dell'utente, o diversi da quelli mostrati
  nella scheda; accesso a file fuori da quelli condivisi nella chat; dati
  privati copiati in una ricerca web;
- la **posta** e il **calendario**: password inviate a un server diverso da
  quello configurato o in chiaro fuori da questo computer, scritture diverse
  da quelle confermate, messaggi, allegati o eventi che bloccano l'app;
- la gestione dei file locali: conversazioni, impostazioni, token dei
  dispositivi, password e chiave API della ricerca web;
- il processo di rilascio: firme dei pacchetti e verifica degli
  aggiornamenti.

Non rientrano:

- l'API di Ollama, che non ha autenticazione per scelta del progetto
  Ollama: esporla in rete (`OLLAMA_HOST=0.0.0.0`) è una scelta
  dell'utente, documentata nel README;
- ciò che fa un **comando confermato dall'utente**: gira con i suoi permessi,
  rete compresa, per scelta;
- un modello che **riscrive o riassume** un dato privato in una ricerca web: il
  controllo ferma la copia diretta, non le parafrasi;
- i **limiti noti della companion web**, già dichiarati nel README e nel
  dialogo di abbinamento: il collegamento è **HTTP in chiaro**, quindi chi
  è sulla stessa rete può intercettare il cookie di sessione. È pensata per
  una rete domestica protetta (WPA2/WPA3), con la porta mai aperta sul
  router. Un HTTPS con certificato autofirmato è previsto in una versione
  successiva.
