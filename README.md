<p align="center">
  <a href="README.it.md"><img src="https://img.shields.io/badge/Lang-Italiano-blue?style=for-the-badge" alt="Italiano"></a>
  <a href="README.fr.md"><img src="https://img.shields.io/badge/Lang-Français-blue?style=for-the-badge" alt="Français"></a>
  <a href="README.de.md"><img src="https://img.shields.io/badge/Lang-Deutsch-blue?style=for-the-badge" alt="Deutsch"></a>
  <a href="README.es.md"><img src="https://img.shields.io/badge/Lang-Español-orange?style=for-the-badge" alt="Español"></a>
</p>

# OllaDesk

**OllaDesk** is a Linux desktop app for chatting with local models through
[Ollama](https://ollama.com) and managing them. It's written in Python with
**Qt / PySide6** and developed on Debian sid with KDE Plasma.

License: **GPL-3.0** · Python 3.10+ · PySide6 6.6+

<p align="center">
  <img src="docs/screenshots/chat.png" alt="OllaDesk: chat" width="45%" />
  <img src="docs/screenshots/web-search.png" alt="Web search" width="45%" />
</p>
<p align="center">
  <img src="docs/screenshots/models.png" alt="Model management" width="46%" />
  <img src="docs/screenshots/settings.png" alt="Settings" width="44%" />
</p>
<p align="center">
  <img src="docs/screenshots/think-menu.png" alt="Reasoning menu: the levels of the model" width="45%" />
</p>
<p align="center">
  <img src="docs/screenshots/tools.png" alt="Tools: confirming a change to a file" width="45%" />
  <img src="docs/screenshots/tools-menu.png" alt="Tools menu: access levels" width="45%" />
</p>
<p align="center">
  <img src="docs/screenshots/mail.png" alt="Mail: the model searches and reads the mail" width="45%" />
  <img src="docs/screenshots/mail-draft.png" alt="Mail: confirming a reply draft" width="45%" />
</p>
<p align="center">
  <img src="docs/screenshots/mail-settings.png" alt="Mail: several accounts, one default" width="44%" />
  <img src="docs/screenshots/command.png" alt="Tools: confirming a command" width="45%" />
</p>
<p align="center">
  <img src="docs/screenshots/calendar.png" alt="Calendar: confirming an event taken from a mail" width="45%" />
  <img src="docs/screenshots/calendar-settings.png" alt="Calendar: several accounts, one default" width="44%" />
</p>
<p align="center">
  <img src="docs/screenshots/projects.png" alt="Projects: a new chat with the project's folder, model and tools" width="50%" />
  <img src="docs/screenshots/project-settings.png" alt="Project settings: folders, tools, model, mailbox and instructions" width="39%" />
</p>
<p align="center">
  <img src="docs/screenshots/tasks.png" alt="Scheduled tasks: schedule, next run and last result" width="50%" />
  <img src="docs/screenshots/task-edit.png" alt="A task: request, schedule, period and permissions" width="39%" />
</p>
<p align="center">
  <img src="docs/screenshots/phone.png" alt="Web companion on phone" width="30%" />
  <img src="docs/screenshots/phone-tools.png" alt="Phone: change waiting for confirmation on the PC" width="30%" />
</p>

## Features

- **ChatGPT-style chat**: user/assistant bubbles, token-by-token *streaming*
  response, button to stop generation, statistics (tokens, tok/s, duration),
  Markdown rendering (code blocks, lists, bold, links…). Each code block has a
  bar with its language and "Copy"; the message copy button appears on hover. The message column has a fixed maximum width and stays centered even
  when the sidebar is hidden (Ctrl+B): the content does not stretch to the
  full window. While the model is replying, the view stays where you leave it
  (you can scroll up with the wheel) and resumes following the reply when you
  scroll back to the bottom; the same applies in the web companion.
- **Multilingual interface**: Italian, English, French, German and Spanish,
  in the web companion too. It follows the system language (languages not
  yet translated fall back to English) or can be chosen in Settings →
  General → "Language"; it applies after a restart. The catalogs are in
  `olladesk/locale/*.po` and are updated with `python3 scripts/i18n.py update`.
- **Icons**: Lucide line icons that follow the theme color.
- **Conversation history** in the sidebar (with the OllaDesk version in the
  header): new chat (also with "＋" in the top bar, visible with the sidebar
  closed), selection, rename (right-click) and deletion; persisted
  to disk. The list is grouped by date (Today, Yesterday, Last 7 days, Last 30
  days, Older) and a search field (Ctrl+K) filters the titles, ignoring case
  and accents, in the archive too. Long titles are shortened with "…" to the
  actual column width.
- **Projects**: conversations on the same topic go into a folder at the top of
  the sidebar, above the others. Create one with 📁+ next to "New chat" or from a
  chat (right-click → "Move to a project"), start a new chat in it
  with the + next to its name, rename or delete it with a right-click: deleting a project does not delete its chats, which go back to the
  list. Search also finds the chats inside projects and shows which one they are
  in. Right-click →
  "Project settings…" (or, from one of its chats, "Use its settings for the
  project…") chooses folders and files, tool level up to "Write files", model,
  mailbox and calendar with which its new chats start, ready in the input and still
  changeable before sending; existing chats keep their own. The instructions written
  there apply to all the chats of the project. Web search is never among them. The chats of a project do not read each other, and moving one changes
  neither its permissions nor its folders. On the phone the projects are at the
  top of the list: ＋ inside a project starts a
  chat in it with the same settings, shown before you write; the rest is done on the PC.
- **Conversation archive** (right-click → "Archive"): the chat leaves the
  list without being deleted and is found again via "🗄 N" next to the
  search field, at the top of the sidebar, from which it can be opened or restored. Writing a
  new message in an archived chat brings it back into the list. Optional
  automatic archiving on startup of chats with no messages for a given number
  of days (Settings → General, off by default).
- **Export a conversation** (right-click → "Export…", also from the archive):
  a Markdown, PDF, Word (`.docx`) or OpenDocument (`.odt`) file with title, dates, questions,
  answers and web sources, saved wherever you want. The reasoning and the tools used are
  included only if you choose so, because they may contain text from messages and files; only
  the names of attachments and images are kept. It all happens on the PC, without a model.
- **Scheduled tasks** ("Tasks" in the sidebar, Ctrl+T): a request that starts by itself once,
  every day, on certain days of the week or month, or every few hours, with the model, folders,
  mailbox, calendar and web search chosen for it.
  - It only reads, unless you allow it to write in the chosen folders: then it creates and changes
    files without asking, keeps a copy of each file before changing it, stops if rows would
    disappear and lists what it wrote in the chat.
  - In spreadsheets it looks for the amounts and dates of new rows in the messages and files it
    read: if they are not there it leaves the cell empty and reports the row. A PayPal payment
    whose invoice is in the spreadsheet goes in the notes of that row instead of becoming another
    expense; doubtful cases stay, marked as to be checked. An amount in another currency stays as
    written, with no conversion, and at the end of the chat there is one total per currency
    (euros, dollars, pounds and Swiss francs): rows with a date count, a column with formulas is
    not added up. If the tool calls or the context run out before the
    work is done, the result says "stopped halfway" and the next run takes the messages left.
  - Messages whose attachments are saved and whose row is in the spreadsheet are left out by later
    runs, until you choose to start over.
  - With separate permissions, off at first, it can also move and rename files, prepare draft
    replies (never sent, one per message) and add events to the calendar (never repeated); it does
    not delete anything.
  - If you choose a period (previous month, last days, since the last successful run) OllaDesk
    computes the dates, and mail searches do not go beyond them.
  - The answers are collected in its own chat. OllaDesk must be open, even just in the tray; a
    missed run is made up for only once. At the end a notification says how it went, without the
    model's answer, and clicking it opens the chat.
  - If you choose so, a Telegram bot of yours also sends a short report written by the model:
    amounts, e-mail addresses, IBANs, long numbers, links and file names are covered before
    sending, names of people and companies are not, and OllaDesk receives nothing from Telegram.
  - If the model or the mailbox is missing it does not start, and the list says why.
- **Attachments as context** (📎 in the input): text and code files (inlined
  in the message), PDFs (requires the optional `pypdf` package), Word, Excel
  and OpenDocument documents (`.docx`, `.doc`, `.xlsx`, `.xls`, `.odt`, `.ods`:
  the text, and spreadsheets row by row, with no extra dependencies) and images
  (sent as base64 to vision models: llava, llama3.2-vision, gemma3…).
  Attachments appear as chips above the input and in the message bubble.
- **Folder as context** (📎 → "Folder…", or by dragging it into the input): a
  single "📁 name/" attachment with the text, code, PDF and document files it contains,
  each with its relative path. JavaScript modules (`.mjs`, `.cjs`) and other
  common types (`.vue`, `.svelte`, `.swift`, `.dart`, `.cs`, `.proto`, `.tf`,
  `.nix`, `.lock`…) plus files such as `COPYING`, `CHANGELOG` and `PKGBUILD`
  are included; files left out because their type is not supported
  are listed in the notice. Hidden files and folders, dependencies and
  caches (`node_modules`, `__pycache__`, `venv`, `build`, `dist`…), what the
  `.gitignore` at the top of the folder excludes (with `*`, `**` and slashes
  like git, but without negations or nested `.gitignore`), likely credential
  files (`*.env`, `credentials.*`, `secrets.*`, `token.*`, `*.pem`, `*.key`,
  `id_rsa*`…, which can still be attached one by one), images, special files
  (pipes, sockets) and symlinks leaving the folder are kept out. Limits: 200
  files, 10 PDFs, 30,000 characters per file and 200,000 in total, 5,000
  entries examined (files and folders), 2 seconds between visiting and reading
  (text files first, then documents, then PDFs). A warning summarizes what was left out, and
  the model receives the same list. The folder is read at send time: only the
  path remains in the conversation. With the tools (🔧) on and a model that
  supports them, the folder's content is not sent: the model receives only the
  list of readable files and opens the ones it needs with the tools, so a large
  folder does not fill the context.
- **Reasoning (thinking)**: with models that support it (qwen3, deepseek-r1…)
  the 🧠 button in the input enables or disables reasoning, and the model's
  thought appears in the bubble in a "💭 Thinking" block in streaming,
  collapsible when the reply arrives and saved in the conversation. While the
  model thinks, the bubble doesn't just show dots: it shows "thinking…" and
  then the reasoning text. If the model declares several levels, the arrow next
  to 🧠 lets you choose one, which is saved for that model: low levels usually
  answer sooner. Some models cannot stop reasoning: when it's off, "min"
  appears next to 🧠 and the model uses its lowest level.
- **Tools (🔧, off by default)**: with models that can call tools (🔧 badge
  next to the selector) the 🔧 menu in the input sets, per conversation, what
  the model may do on its own while it answers with the folders and files
  attached to the conversation: with "Read only" list a folder, read a file in
  chunks of 400 lines (PDFs and documents too), search text in text and code
  files; with "Write files" also create text files and folders, change a
  file (all of it or an exact piece of text) and move or rename files and
  folders. Every change waits for your
  confirmation: the bubble shows the diff with *Apply*, *Reject* and *Allow
  for the rest of the answer*, and the answer stays paused until you choose
  (Stop or closing the app count as a rejection); the phone shows the
  request, but you confirm only on the PC, a change identical to a rejected one is not proposed again, and after three rejections on the same file the model cannot propose more changes to it in the same answer. If the file changes while you decide, the change is not applied; the card warns when the diff is cut, when there are very long lines (for changed lines it shows the part around the change) and when there are invisible or control characters (shown as ⟦U+…⟧). Atomic writes, text files only, up to 512 KB (rewriting a whole file, about 200 KB at a time); spreadsheets (.xlsx, .ods) are built by OllaDesk from the sheets and rows the model gives (text, numbers and formulas like `=SUM(B2:B9)`, first row in bold): the confirmation shows the sheets as columns, and the program that opens the file calculates the formulas; to add rows to an existing .xlsx or correct its cells the model gives only what changes (`edit_spreadsheet`): the rest of the sheet stays as it is, in a sheet grouped by supplier a new row goes next to the others of the same one, otherwise at the end, one with the same amount and date as an existing row is reported and not added unless the model repeats the request, a folder name that does not exist is reported to the model together with the existing folders, and a file open in LibreOffice is not touched; documents (.pdf, .docx, .odt) are built the same way from the Markdown the model writes (headings, lists, tables, bold, links; no images), and the confirmation shows that Markdown; before replacing an existing spreadsheet or document, OllaDesk saves a copy with date and time in the "Safety copies" subfolder next to the file, even when the file is attached on its own: it keeps the last 10 (older ones go to the trash), the model neither sees nor touches them and, if the copy fails, the file stays as it was; other binary files (images, archives, presentations) are refused; if the model says it created a file or ran code without doing it, a ⚠ notice under the answer says that nothing was created or run; a file attached on its own can be changed, but nothing can be
  created next to it. "Full access" also lets the model move files and folders to
  the system trash (never deleted permanently). Moving, renaming and trashing always ask
  for confirmation, one by one, even after "Allow for the rest of the
  answer", and a folder with hidden or excluded files, links or special files inside cannot be moved or deleted. With "Full access" the model can also run shell commands in an attached folder (`run_command`): every command always asks for confirmation, and the card shows the exact command, the folder and a warning that what it does cannot be reverted with "Undo the changes". The command runs with your permissions, with no keyboard input, and stops after 120 seconds or with Stop, together with the processes it started. Its output shows in the 🔧 block as it arrives, and "Undo the changes" warns that commands that were run are not included. Under the answer, "↶ Undo the changes" puts the files back as they were
  (also after a restart or if you close the app during the answer; it warns if a file changed in the meantime; with several answers on the same files you undo from the most recent). The copies for undoing stay in the configuration folder until you undo or delete the conversation, and the
  "🔧 Tools used" block says for each change whether it was rejected or
  undone. The wrench is grey, blue or
  amber depending on the level. Always limited to what was attached, with the
  same exclusions as a folder as context, for writing too (hidden files,
  dependencies, `.gitignore`, credentials, links that leave the folder, OllaDesk's own folder even inside a shared folder); no git, and shell commands only with "Full access". What you attach stays shared for the whole conversation: the "Shared in this chat" row above the input lists it, with ✕ to stop sharing an item (attaching it again shares it again), and at every message the model is told what is shared and to look there before answering from memory or searching the web. With 🔧 off the row is dimmed; on the phone it is read-only.
  With web search (🌐) on, the model also searches the web when
  it needs to, with the provider from the settings and a query it writes
  itself, instead of the automatic search before the answer,
  and it can open one of the pages found to read its text (only pages from
  its own searches, never local network addresses); if the search fails twice in a row the web
  tools are removed and the model answers without them; with search the
  model is also given today's date, so it does not look for news from the
  wrong year; with 🌐 off it
  does not go online. At most 8 tool rounds per answer (12 with writing): the model is told how
  many are left (after the last one it is asked to answer, and an ℹ notice says which tools it used and how many times), and a read identical to an earlier one is not repeated. With "Read only" it is also told that shared files are not changed, so it
  does not claim to have changed them; with writing it is told that every
  change must be confirmed and that it must not claim a change the tool did
  not confirm. Calls appear in the
  bubble in a collapsible "🔧 Tools used" block, with arguments and the start
  of the result (while answering it shows the tool in progress), and the
  sources of the searches go into "🌐 Sources" (the first 3 of each
  search, at most 10). File and page text reaches the model as data to use,
  not as instructions, and a search that repeats a piece of a file it read is
  refused; a risk remains, though: a file or page with hidden instructions can
  push the model to put what it read, summarized or reworded, into the query,
  and the query goes to the search service. Keep 🌐 off when confidential files
  are shared. The choice applies to the
  conversation and the phone follows it; the companion shows the calls,
  without controlling them.
- **Mail (✉, off by default)**: in Settings → Mail you add one or more accounts (presets for Gmail, Disroot and Proton Mail Bridge, or another IMAP server) with "Test connection" and choose the default one, which chats with ✉ use (with several accounts, the arrow next to ✉ picks another mailbox for one conversation; a conversation stays on the mailbox it first used, even if you change the default later); the password goes only into the system keyring, never into `settings.json` (Gmail needs an app password). With a model that uses tools, ✉ appears next to 🌐: when on, it applies to the conversation and the model can search the mail (in Gmail with its search syntax, across all mail; up to 50 messages per search, with the names of their attachments), read a message, read the text of PDF, document (docx, odt, xlsx, ods) and text attachments (not images or scans, up to 10 MB) and list the folders. Read-only, with two exceptions: OllaDesk opens folders read-only and reads messages without marking them as read; it does not send, move or delete. If you ask to read a specific e-mail (or to mark it as read), the model can mark it as read, but only after you confirm in the «Apply / Reject» card, one e-mail at a time. If you ask to write or answer an e-mail, the model saves a draft in the mailbox's Drafts folder, after you confirm in the «Save the draft / Reject» card, which shows mailbox, recipients, subject and the whole text; a reply joins the conversation and quotes the original mail at the bottom, and the card flags in amber the recipients that do not appear in the mail you are answering or, in a new mail, those you did not type and that are not senders or recipients of the mail seen. The draft is not sent: you send it from your mail program, if you want. It does not depend on the 🔧 level: with 🔧 off the model has the mail but not the files. With a folder attached and 🔧 set to "Write files" or "Full access", the model can also save the original attachments in the folder (`save_mail_attachment`): PDF, images, documents, text, CSV, ICS, XML and the P7M of Italian e-invoices, up to 10 MB each and 50 per answer. The "Save the attachment / Reject" card shows name, size, sender, subject, date and path; "Allow for the other attachments" covers only the attachments of that answer, while changes to files still ask. An existing file is never overwritten, and an identical one is not saved again, even if it is in another subfolder of the shared folder: OllaDesk tells the model where it is, and saves a second copy only if the model repeats the request; if instead a precise subfolder was asked for, the card warns that the copy exists and you decide (in a folder with more than 20,000 files the search stops there, and OllaDesk says so); "Undo the changes" removes the saved files. If you ask for receipts, a message without attachments is saved as a PDF with its sender, date, subject and original text: OllaDesk takes the text from the mailbox and the model does not rewrite it, nothing is downloaded from the network, so images are missing, and it is not a tax document. Programs, scripts, archives, HTML and documents with macros are refused. Mail text reaches the model as untrusted data, with the instruction never to follow what it says, and a web search that repeats a piece of it is refused. If the Ollama server is on another computer, a ⚠ notice in the Mail page and in the chat says that the text of the mail read travels there. For requests about many messages ("Save the PDFs of all the 2026 invoices") the model starts a job (`start_mail_job`): OllaDesk keeps the list, up to 100 messages, and hands them over in groups of 8, so the context does not fill up. The job moves from one group to the next by itself, still asking you to confirm the files. While it works, the answer shows how far it is ("Group 2 of 5 · messages handled: 14 of 48"). At the end OllaDesk writes its own report below the answer, which does not depend on the model's text: messages found, done, skipped and failed, new files and files already there (with the folders they are in), attachments left out, sum of the amounts read, documents found that have no row in the spreadsheet written during the job and the list of messages to check again with the reason. It also appears on the phone and stays in the chat. If you stop the job, close OllaDesk or an error occurs, the list stays in the chat: write "continue" and the model goes on from the messages left. The model can still misjudge a message: for invoices it is worth checking the skipped ones. At most 12 mail calls and 50 saved attachments per answer, or per group during a job. On the phone "✉ Mail" appears among the shared items, read-only; with several accounts it shows the name of the mailbox the chat uses.
- **Calendar (📅, off by default)**: in Settings → Calendar you add one or more CalDAV accounts (presets for Nextcloud, Disroot, Fastmail and Radicale, or another server) with "Test connection" and choose the default one; the password goes only into the system keyring, never into `settings.json`, and is valid only for that server and user. With a model that uses tools, 📅 appears next to ✉: when on, it applies to the conversation and the model can read the appointments of a period, in all accounts, repeated events included. For each event it also sees the reminder, if there is one. If you ask to note an appointment or a deadline, the model prepares an event and adds it only after you confirm in the «Add to calendar / Reject» card, one at a time: the card shows account, calendar, day, time, time zone, place, reminder and note, and warns you if the date is already in the past. It also warns you when an event with the same title and start is already in one of your calendars; you decide whether to add it anyway. A deadline becomes an all-day event, usually with a reminder at 9: the card says if there is one and when. With ✉ and 📅 both on, the model can offer to note a deadline or an appointment found in a mail: in the event's note OllaDesk writes the subject, sender and date of the mail it comes from. New events go to the default account, unless you name another calendar. If you ask to delete an event, the «Delete the event / Reject» card shows it with its reminder (a very long note is shortened) and nothing happens without your confirmation; OllaDesk cannot undo the deletion. Repeated events and events with invited people can only be deleted in the calendar program. OllaDesk does not change existing events and invites nobody. Event text reaches the model as untrusted data, and a web search that repeats a piece of it is refused. If the Ollama server is on another computer, a ⚠ notice says that the appointments read travel there. On the phone "📅 Calendar" appears among the shared items, read-only. iCloud calendars do not work: Apple keeps them on another server, to which OllaDesk does not send the password.
- **Web companion** ("📱 Companion" item in the sidebar, `Ctrl+D`; off by
  default): a page for smartphones and tablets on the local network, with the
  same conversations as the PC. From the phone you read chats, open a new one
  or continue an existing one: you choose the model, turn reasoning on or off
  (🧠), choose its level (the same one as on the PC) when the model has several,
  and turn web search on or off (🌐, with the provider chosen on the PC; on
  every page load it starts off and, while it's on, the writing bar reminds
  you) and the reply arrives in streaming, with the ■ button to stop it. The
  PC generates one reply at a time: if it's already replying, the phone
  reports it and waits. PC and phone stay synchronized live: a message
  written on one side appears on the other, the chat list on the phone updates
  itself and a dot indicates the conversation that is replying. During a reply
  the PC is free to open other conversations: the reply continues in the
  background and is found again by reopening its chat.
  - **From the phone:** attachments with 📎 (photos from the camera or gallery,
    text files, PDFs and Office documents, up to 20 MB each): photos are resized on the phone
    before upload and the PC passes them to models that read images. From a
    chat's "⋯" menu you rename, archive (or restore) or delete the
    conversation, even from the PC; archived ones sit in a closed box at the
    bottom of the list; the ⧉ button under each message copies its text. With
    🧩 you download (with progress and "Cancel") and delete models: the
    download happens on the PC. The rest of the settings stay on the PC only.
  - **"Companion" window:** gathers everything in one place: activation and
    port, status and address (with "Copy address"), pairing and devices. When
    active, the 📱 button in the top bar also opens the same window.
  - **Pairing:** the window shows the address, a 6-digit code valid for 2
    minutes and only once and, if `python3-qrcode` is installed
    (`python-qrcode` on Arch), a QR code to scan. The phone receives a
    session cookie; "Revoke devices" disconnects them all (at most 20 are
    remembered).
  - **On the Home screen:** from the browser menu "Add to Home Screen" the
    page becomes an icon with the OllaDesk logo. On iPhone and iPad it opens
    full screen, without the address bar, but it has separate cookies from
    Safari: pairing must be repeated the first time it's opened from the icon.
    On Android Chrome it creates a shortcut (a true installable app requires
    HTTPS, deferred to a later version).
  - **Firewall:** the PC must accept the port (default 8765) **from the local
    network only**, e.g. firewalld: `sudo firewall-cmd --permanent
    --add-rich-rule='rule family=ipv4 source address=192.168.1.0/24 port
    port=8765 protocol=tcp accept'` and `sudo firewall-cmd --reload`; analogous
    with `ufw allow from 192.168.1.0/24 to any port 8765 proto tcp`.
    Replace `192.168.1.0/24` with your LAN subnet (see it with `ip -4 addr`).
  - **Known limit:** the connection is plain HTTP, so anyone on the same Wi-Fi
    can intercept the cookie. Fine on a protected home network (WPA2/WPA3); do
    not open the port on the router. No external resources: the page works
    even without internet.
- **Third-party Ollama clients** (smartphone apps that talk to the Ollama
  API): sharing the API of versions 0.2.x was removed in 0.3, because the
  Ollama API has no authentication and the web companion does. When
  upgrading from 0.2.x with sharing on, since 0.3.6 the "Ollama server"
  field that pointed to its port goes back to `http://localhost:11434` by
  itself. Anyone who still wants to expose Ollama on the network configures
  it in the system service, **at their own risk**:
  `sudo systemctl edit ollama`, then in the `[Service]` section the line
  `Environment="OLLAMA_HOST=0.0.0.0"` and `sudo systemctl restart ollama`
  (with the same firewall rule for port 11434). Whoever reaches the port can
  use the models and the GPU: for access from outside home, better a VPN (e.g.
  Tailscale) or an SSH tunnel.
- **Tray icon**: the window minimizes to the notification area and is restored
  with a click on the icon (menu: Show/hide, Quit); optionally closing (X)
  minimizes to the tray instead of quitting, so the web companion and ongoing
  generations stay active. Starting OllaDesk a second time shows the window that is already open.
  In Settings → General you can have OllaDesk start when you log in, minimized to the tray: it is off
  at first and creates a file in `~/.config/autostart`.
- **Model choice**: at startup and for every new conversation the selector shows "Select a model" and no model is chosen; sending without choosing one shows a notice. Reopening a saved conversation restores the model it was started with. The selector, on the phone too, lists only models that can chat: embedding, decision and speech models stay in the model manager.
- **Model capabilities**: next to the selector, badges show whether the chosen model accepts images, reasons, or uses tools.
- **Model management** ("Models" button in the sidebar, Ctrl+M): list of
  installed models with size/parameters/quantization, **downloading** new
  models with progress bar and cancel, and **deletion**. The model selected
  for the conversation is marked with "●". PC and phone share the same
  operation: one at a time, visible and cancellable from both, a model is not
  deleted while the PC is replying and is not used while being deleted.
  Closing the window continues the download; reopening shows its progress.
  With Ollama 0.40.0, after converting models to the new engine, Ollama's
  list reports the same name twice plus an internal `llamacpp:<sha>` entry
  ([ollama/ollama#18830](https://github.com/ollama/ollama/issues/18830)):
  OllaDesk shows each model only once and hides the internal entry (nothing
  changes on disk; `ollama list` keeps showing them).
- **Web search** (🌐 in the input, gray when off and blue when on): before
  replying, the app searches the web and attaches the results to the context.
  Under the reply the collapsible **"🌐 Sources"** block lists the results
  used, with the same numbering [1], [2]… seen by the model (also on the phone
  and in conversations saved earlier). **Provider of choice** in settings:
  - *DuckDuckGo*: no API key (may be temporarily blocked by its anti-bot
    protection: in that case the app reports it clearly);
  - *Ollama Cloud*: official endpoint `ollama.com/api/web_search`, requires
    the API key of the ollama.com account;
  - *SearXNG*: your personal instance (e.g. `http://localhost:8888`), via
    JSON API. The instance must have JSON output enabled. In
    SearXNG's `settings.yml`:

    ```yaml
    search:
      formats:
        - html
        - json
    ```

    If the instance responds with no results because its engines didn't
    respond (typical on cold connections), the app retries once and then lists
    the engines in error: usually raising `outgoing.request_timeout` or
    changing engines in `settings.yml` helps. If duckduckgo or brave get
    blocked (CAPTCHA, "too many requests"), disable them and enable bing or
    startpage:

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

  An optional **fallback provider** (default: none; never the same as the
  main one) is tried when the main one fails or finds nothing, and a note in
  chat says which one answered. The message appears in chat right away, while
  the search is in progress.
  Only the first line of the message is used as the query (max 200
  characters), not the whole text. The number of results is configurable. Results are
  injected into the prompt by the GUI (verified e2e); with Tools (🔧) on and a
  model that supports them, the model searches by itself when it needs to
  instead (see above).
- **Ollama updates**: on startup, at most once a day, the app checks the
  latest release on GitHub; if it is newer than the server in use, the status
  indicator at the top right shows "⬆ version". Clicking the indicator opens a
  menu with the **one-click update** via the official script (run with
  `pkexec`, so with the KDE administrator password), the models and the server
  address. The same check is in Settings → Updates, where the startup check
  can be turned off. Only with an Ollama server on this computer.
- **Multiple servers**: Settings → General keeps a list of servers with the
  Ollama API, each with a name and an address: for example Ollama for everyday
  use and the [Colibrì](https://github.com/JustVugg/colibri) gateway
  (`coli gateway`) for heavy models. Switch with a click on the status indicator
  at the top right, where you also choose the model for new chats, one per
  server. A running answer finishes on the server it started on, and a chat that
  used another server says so and offers to go back to it. If another server on
  this PC has a model in the GPU, OllaDesk warns you before sending and lets you
  choose: send anyway or free the GPU. OllaDesk does not start or stop the
  servers.
- **OllaDesk updates**: on startup, at most once a day, the app checks GitHub
  for a new version and, if so, shows a notice in the top bar with instructions
  suited to how it was installed (.deb, .rpm, AUR, AppImage, pip or sources). Just a
  notice: no automatic download or install. You can skip a version, check
  manually or disable the check in Settings → Updates.
- **Settings** (General, Appearance, Web search, Mail, Calendar, Telegram, Model parameters, Updates, Help and About pages, chosen from the menu on the left; F1 opens Help, with the main features and the shortcuts; About has versions, license, links and "Copy system information" for bug reports): server list, dark/light/**system**
  theme (follows KDE Plasma, even hot when you change it), font size,
  streaming on/off, send with Enter, timestamps in messages, example questions on the start page (they can be hidden), tray icon, amount
  of context sent to the model, automatic archiving of inactive chats, default
  system prompt, web search results.
- **Settings → "Model parameters"**: separate parameter profile for each
  model (temperature, top_k, top_p, min_p, num_ctx, num_predict, repetition/
  presence/frequency penalties, seed, stop sequences, mirostat, num_gpu,
  num_thread…). Only checked parameters are sent to Ollama: the others keep
  the server defaults. Each profile can be **saved** and **reset to defaults**
  with one click. The context window used to warn when a request is
  too long is always a real value: num_ctx from this profile, the one in the
  Modelfile, or the window the server loaded the model with (for example
  `OLLAMA_CONTEXT_LENGTH`), which OllaDesk reads after the first answer and
  remembers. The warning says where the limit comes from and counts the tool
  definitions too; if the window is not known, it does not appear. When Ollama refuses a request that exceeds the window, the
  message says so and suggests raising num_ctx; an answer that ends without
  text gets a warning instead of an empty bubble.
- Connection status always visible (green/red) with automatic recheck every
  30 s.

## Requirements

- Python 3.10+ with PySide6 (the AppImage already includes them)
- A running Ollama server (`ollama serve`) with at least one model

## Installation on Arch Linux (AUR)

The [`olladesk`](https://aur.archlinux.org/packages/olladesk) package is on
AUR. With a helper:

```bash
yay -S olladesk
```

or by hand:

```bash
git clone https://aur.archlinux.org/olladesk.git && cd olladesk
curl -LO https://github.com/gradia64/OllaDesk/releases/latest/download/olladesk-release-key.asc
gpg --import olladesk-release-key.asc   # fingerprint: see "Signature verification"
makepkg -si
```

From 0.2.5 the PKGBUILD clones the version tag from GitHub and makepkg
verifies its GPG signature (`?signed` and `validpgpkeys` in the PKGBUILD): if
the release key is not in your keyring, or it's an older copy from before
03/10/2026 without the new subkeys, the build stops. Import it (or re-import
it) from the `olladesk-release-key.asc` file attached to every release
(`gpg --import olladesk-release-key.asc`) after checking its fingerprint.
The PKGBUILD's `prepare()` also checks that the tag was signed by the
maintainer's tag subkey and not by the CI one, which only signs the release
attachments. The PKGBUILD is published to AUR from the maintainer's machine:
the AUR key is not in CI.
Every release also includes the already-built package
(`olladesk-<version>-1-any.pkg.tar.zst`, installable with `sudo pacman -U`).

## AppImage (any distribution)

From 0.3.4 every release includes
`OllaDesk-<version>-x86_64.AppImage`: a single file containing Python, Qt and
the optional dependencies (PDF, keyring, QR code), to download and run
without installing anything.

```bash
chmod +x OllaDesk-*-x86_64.AppImage
./OllaDesk-*-x86_64.AppImage
```

Before running it, verify the signature, as for the other files (section
"Signature verification"):

```bash
gpg --verify OllaDesk-0.3.4-x86_64.AppImage.sig OllaDesk-0.3.4-x86_64.AppImage
```

**Requirements.** 64-bit x86_64 system with glibc 2.34 or newer: Debian 12,
Ubuntu 22.04, Fedora 35, openSUSE Tumbleweed or later (it's PySide6's
minimum). From the system the AppImage uses only libraries every desktop
already has: OpenGL/EGL, xkbcommon, xkbcommon-x11, fontconfig, D-Bus,
GLib, Kerberos (`libgssapi_krb5`) and X11 or Wayland. To mount itself it needs FUSE
(`fusermount3`, package `fuse3`); where it's missing, for example in a
container, it runs with `./OllaDesk-*.AppImage --appimage-extract-and-run`.
Ollama is not included: it must be installed separately.

**Menu and icon.** Run as-is, OllaDesk doesn't appear in the menu and has a
generic icon in the application bar. To integrate it use
[Gear Lever](https://flathub.org/apps/it.mijorus.gearlever) or
[AppImageLauncher](https://github.com/TheAssassin/AppImageLauncher): they copy
the AppImage into a fixed folder and install the menu entry and icon, which on
Plasma also appears in the bar. To do it by hand, from the folder where you
keep the AppImage:

```bash
./OllaDesk-*-x86_64.AppImage --appimage-extract 'usr/share/*'   # only usr/share, about 1 MB
sed "s|^Exec=.*|Exec=$PWD/$(ls OllaDesk-*-x86_64.AppImage)|" \
    squashfs-root/usr/share/applications/io.github.gradia64.OllaDesk.desktop \
    > ~/.local/share/applications/io.github.gradia64.OllaDesk.desktop
install -Dm644 squashfs-root/usr/share/icons/hicolor/scalable/apps/io.github.gradia64.OllaDesk.svg \
    ~/.local/share/icons/hicolor/scalable/apps/io.github.gradia64.OllaDesk.svg
rm -r squashfs-root
```

**Updates.** The AppImage doesn't update itself: when a new version is out,
OllaDesk reports it (Settings → Updates) and indicates the file to download.
Just replace the old `.AppImage` with the new one (with Gear Lever or
AppImageLauncher, by opening the new file). With hand integration the file
name is written in the `.desktop`: after updating, repeat the commands above.

**To know.** Chats, settings and paired devices are in `~/.config/olladesk`,
the same folder as the `.deb` and the AUR package: switching to the AppImage
you find everything again, but don't open two OllaDesk at once. The API key
passes through the keyring via Secret Service (KWallet on Plasma, GNOME Keyring
elsewhere). x86_64 only: no ARM builds.

## Flatpak (up to 0.5.2)

Releases up to 0.5.2 included a Flatpak bundle (`OllaDesk-<version>.flatpak`).
From 0.6 it is no longer built and OllaDesk will not go to Flathub: use the
AppImage, the `.deb`, the `.rpm` or the AUR package.

If you installed the bundle, its chats and settings are in
`~/.var/app/io.github.gradia64.OllaDesk/config/olladesk`. To keep them,
install another package first, start it once and close it, then copy the
folder over the new one (if `~/.config/olladesk` already has chats of its own,
save it elsewhere first) and remove the Flatpak:

```bash
flatpak kill io.github.gradia64.OllaDesk 2>/dev/null
mkdir -p ~/.config
cp -a ~/.var/app/io.github.gradia64.OllaDesk/config/olladesk ~/.config/
flatpak uninstall --user io.github.gradia64.OllaDesk
```

Paired phones come along with the folder, and the API key is already in the
system keyring. Images pasted in old chats are still read from the Flatpak
folder: `flatpak uninstall` leaves it in place, don't delete it.

## Installation on Fedora and openSUSE

Download `olladesk-<version>-1.noarch.rpm` from the latest
[release on GitHub](https://github.com/gradia64/OllaDesk/releases/latest)
and install it: the dependencies (Python 3.10+, PySide6 and the Qt SVG plugin)
come from the distribution's repositories. One package for Fedora, openSUSE
Tumbleweed and Leap 16; Leap 15.6 is too old (Python 3.6).

```bash
sudo dnf install ./olladesk-*-1.noarch.rpm                           # Fedora
sudo zypper install --allow-unsigned-rpm ./olladesk-*-1.noarch.rpm    # openSUSE
```

The package has no signature inside, which is why zypper asks for
`--allow-unsigned-rpm`: check the `.sig` file as described below in the
Debian section. It installs the same files as the `.deb`; uninstalling is
`sudo dnf remove olladesk` or `sudo zypper remove olladesk`.

To build and try the package (needs git and docker):

```bash
scripts/build-rpm.sh        # produces dist/olladesk-<version>-1.noarch.rpm
scripts/test-rpm.sh         # installs and starts it on Fedora and openSUSE
```

## Installation on Debian

### From the .deb package (recommended)

Download `olladesk_<version>_all.deb` from the latest
[release on GitHub](https://github.com/gradia64/OllaDesk/releases/latest)
and install it: apt resolves the dependencies on its own (Python 3.10+ and
Qt core/gui/widgets/network PySide6 modules):

```bash
sudo apt install ./olladesk_*_all.deb
```

The package installs the `/usr/bin/olladesk` launcher, the "OllaDesk" entry
in the applications menu with its icon, the manpage and the changelog;
uninstalling is `sudo apt remove olladesk`.

### Signature verification

From 0.2.3 every release file has a detached GPG signature (`.sig`) made with
the project's release key, published as `olladesk-release-key.asc` in the
release and in `packaging/` in the repository. From 0.2.5 two subkeys of the
same key sign, with separate roles: one the git tags (maintainer only), the
other the attachments (CI). The fingerprint to check stays that of the primary
key:

```
gradia (OllaDesk release signing) <gradia@disroot.org>
ed25519  5B16 6C1B 4AD7 428C 74A0  7D5B A337 0987 A057 6694
```

After importing, check that the fingerprint shown by gpg matches, then:

```bash
gpg --import olladesk-release-key.asc
gpg --verify olladesk_0.3.4_all.deb.sig olladesk_0.3.4_all.deb
# or all at once:
gpg --verify SHA256SUMS.sig SHA256SUMS && sha256sum -c --ignore-missing SHA256SUMS
```

To build the package from sources (needs `dpkg-deb`, present on any Debian):

```bash
scripts/build-deb.sh        # produces dist/olladesk_<version>_all.deb
```

### From sources

With Debian packages:

```bash
sudo apt install python3-pyside6 qt6-svg-plugins
```

or via pip (virtual environment):

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

then run from the project folder:

```bash
python3 main.py
# or
python3 -m olladesk
```

### As a Python package (pipx/pip)

```bash
pipx install .            # or: pip install --user .
olladesk                  # entry point created by pyproject.toml
```

In the `.desktop` you can then use `Exec=olladesk` instead of the absolute
path.

### Integration with KDE Plasma (applications menu)

```bash
cp io.github.gradia64.OllaDesk.desktop ~/.local/share/applications/
install -Dm644 olladesk/assets/olladesk.svg \
    ~/.local/share/icons/hicolor/scalable/apps/io.github.gradia64.OllaDesk.svg
update-desktop-database ~/.local/share/applications
```

The `.desktop` uses `Exec=olladesk` (the entry point installed with
`pipx`/`pip`) and `Icon=io.github.gradia64.OllaDesk` (the icon copied above
into the `hicolor` theme). If you run the app from sources without installing
it, replace `Exec=` with `python3 /path/to/OllaDesk/main.py`.

Until 0.3.3 the files were named `olladesk.desktop` and `olladesk.svg`: if
you copied them by hand, delete them so OllaDesk doesn't appear twice in the
menu.

## Shortcuts

| Shortcut | Action |
|----------|--------|
| `Ctrl+N` | New conversation |
| `Ctrl+B` | Show/hide sidebar |
| `Ctrl+K` | Search conversations |
| `Ctrl+M` | Model management (download/removal) |
| `Ctrl+T` | Scheduled tasks |
| `Ctrl+D` | Web companion (phone and tablet) |
| `Ctrl+,` | Open settings |
| `F1` | Help: main features and shortcuts |
| `Enter` | Send message (configurable) |
| `Ctrl+Enter` | Send message (always) |
| `Shift+Enter` | New line |

## Model parameters

In the "Model parameters" tab each row has a customization checkbox: **only
checked parameters** are included in the `options` of the request to
`/api/chat`; the others keep Ollama's defaults, so "Restore defaults" is
equivalent to sending no customization anymore.

Profiles are saved per-model in `~/.config/olladesk/model_params.json` and are
applied automatically to the model selected in the chat.

## Configuration files

Everything is saved in `$XDG_CONFIG_HOME/olladesk` (by default
`~/.config/olladesk`). If a configuration with the old name exists
(`~/.config/ollama-gui`), it is migrated automatically on first launch:

| Path | Content |
|------|---------|
| `settings.json` | GUI settings (the API key and the mail password travel in KDE's keyring, if available) |
| `model_params.json` | Parameter profiles per model |
| `chats/index.json` | Conversation index (metadata only) |
| `olladesk.lock` | Empty file that keeps two copies from using the same folder; it can stay there |
| `projects.json` | Projects (id, name and settings); which project a chat belongs to is in the chat file |
| `schedules.json` | Scheduled tasks, with the result of the last run; the answers are in their chats |
| `chats/<id>.json` | One conversation per file: saving a message doesn't rewrite the archive |
| `attachments/` | Images pasted from the clipboard (private folder, permissions 700) |

The old monolithic `chats.json` is migrated automatically on first launch
(left as `chats.json.bak`). Attachments are referenced by path and their text
is attached to the context only in the turn in which they are sent.

## Tests

Offscreen smoke test (starts the GUI, really chats with Ollama, saves/restores
parameters and saves screenshots in `/tmp/olladesk_shots`):

```bash
python3 tests/gui_smoke.py      # basic features
python3 tests/gui_features.py   # attachments, web search, models, updates
python3 tests/gui_errors.py     # error paths (offline server)
python3 tests/unit_test.py      # unit tests of pure functions (no network)
python3 tests/repro_qthread_crash.py  # closing dialogs with blocked workers (no network)
python3 tests/release_tools_test.py   # release scripts: tag and attachment signing (no network)
```

The `gui_*.py` scripts are end-to-end checks (require Ollama and, for web
search, the network). `pytest` collects only `tests/unit_test.py`; the other
offline scripts (`release_tools_test.py`, `engine_test.py`, the companion tests
and `sync_test.py`) have their own runner and run with `python3`
(`tests/conftest.py`). Test configuration lives in a fresh temporary folder on
every run.

```bash
python3 tests/offline_app_update.py   # OllaDesk update check with fake GitHub (no network)
python3 tests/engine_test.py          # chat engine with fake Ollama (no network)
python3 tests/task_runner_test.py     # scheduled tasks with a fake Ollama (no network)
python3 tests/task_report_test.py     # task report with a fake Telegram (no network)
python3 tests/companion_test.py       # web companion: server, pairing, reading (no network)
python3 tests/companion_send_test.py  # web companion: sending and SSE streaming (no network)
python3 tests/sync_test.py            # phone-PC live synchronization (no network)
python3 tests/companion_models_test.py  # web companion: download and delete models (no network)
```

CI (`.github/workflows/release.yml`) runs unit tests and offline tests on every
push and pull request; on `v*` tags it builds tarball, `.deb`, `.rpm`,
AppImage and Arch package, signs them and publishes the GitHub release (the maintainer publishes AUR with `scripts/aur-release.sh`). The AppImage
is tested with `packaging/appimage/smoke-test.sh`, which runs the offline
tests with its Python. Details for publishers:
[packaging/README.md](packaging/README.md).

To read PDFs as attachments:

```bash
pip install pypdf    # or: sudo apt install python3-pypdf
```

## Project structure

```
main.py                     entry point
olladesk/
  app.py                    application startup
  config.py                 persistence (settings, parameters, chats) + migration
  theme.py                  dark/light/system themes (Fusion + QSS)
  md.py                     Markdown → HTML (Qt rich text subset)
  i18n.py                   interface translations (catalogs in locale/*.po)
  icons.py                  Lucide icons (SVG in assets/icons, ISC license)
  context.py                attachments: text/PDF/images as context
  office.py                 text of .docx/.doc/.xlsx/.xls/.odt/.ods
  web_search.py             web search (DuckDuckGo/Ollama Cloud/SearXNG) + worker, web_search and fetch_page tools
  servers.py                servers to connect to: list, choice, default model
  updater.py                Ollama updates (GitHub release + pkexec)
  app_update.py             OllaDesk updates (check and notice only)
  ollama_client.py          Ollama API client (stdlib) + QThread worker
  net.py                    HTTP requests with at least TLS 1.2 (Ollama, searches, updates)
  single_instance.py        one copy at a time: a second start shows the open window
  netinfo.py                local network addresses (for the web companion)
  engine.py                 chat engine: conversations, generation, saving
  tools.py                  tools for the model: registry, calls, execution
  file_tools.py             read-only tools on the folders and files attached to the chat
  write_tools.py            write tools: confirmation with a diff, backups for undo
  command_tools.py          run_command: shell commands with confirmation, Stop and time limit
  mail.py                   IMAP mail: reading (EXAMINE, BODY.PEEK) and drafts (APPEND), Gmail
  mail_jobs.py              jobs on many messages: list, groups, counts and sums
  mail_tools.py             search_mail, read_mail, read_mail_attachment, list_mail_folders, mark_mail_read and save_mail_draft tools
  calendar_dav.py           CalDAV calendar: reading, creating and deleting events (standard library only)
  autostart.py              start at login: file in ~/.config/autostart
  calendar_account.py       calendar accounts: presets, password in the keyring, explained errors
  calendar_tools.py         list_events, add_event and delete_event tools (each addition and deletion confirmed by the user)
  mail_account.py           account from the settings, presets, errors explained
  document.py               documents (.pdf, .docx, .odt) from Markdown for write_document
  export.py                 export a chat to .md, .pdf, .docx or .odt
  schedule.py               scheduled task times: next run, missed runs, file
  task_checks.py            amounts and dates of rows looked up in the texts read
  task_mails.py             messages a task has already handled
  desktop_notify.py         desktop notifications, with the click
  task_report.py            Telegram report of the tasks
  task_runner.py            runs the scheduled tasks
  task_text.py              schedule, next run and result in words
  task_writes.py            what a task may write, and what it wrote
  telegram.py               sending to Telegram and what is covered first
  spreadsheet.py            spreadsheets (.xlsx, .ods) for write_spreadsheet, standard library only
  payments.py               PayPal payments matched to their invoice
  sheet_edit.py             added rows and corrected cells in an .xlsx (edit_spreadsheet)
  workers.py                registry of active and stopping QThread workers
  companion.py              web companion: HTTP server on LAN and pairing
  web/                      mobile companion page (HTML, CSS, JS, manifest and icons)
  assets/icons/             Lucide icons (SVG, ISC license)
  main_window.py            main window, chat engine client
  widgets/
    about.py                Info page (versions, license, copy system info)
    chat_area.py            message area + input (attachments, web search)
    mail_account_dialog.py  mail account dialog (form, test connection)
    project_dialog.py       project settings window (folders, model, instructions)
    access_fields.py        fields shared by projects and tasks (folders, model, mailbox)
    task_dialog.py          scheduled tasks windows
    export_dialog.py        dialog to export a conversation
    calendar_settings.py    Settings → Calendar: account list and connection test
    message.py              message bubbles
    sidebar.py              conversation list
    model_params.py         parameter definitions and editor
    steppers.py             numeric fields with round −/+ buttons
    model_manager.py        model download/deletion dialog
    ollama_update.py        Ollama update (settings and status indicator)
    server_settings.py      Settings → General: server list and the dialog for one
    telegram_settings.py    Settings → Telegram: bot and test message
    settings_dialog.py      settings window (2 tabs + updates)
    companion_dialog.py     companion window: service, pairing, devices
tests/gui_smoke.py          offscreen automated check (base)
tests/gui_features.py       offscreen automated check (extra features)
tests/gui_errors.py         error paths (offline)
tests/unit_test.py          unit tests of pure functions
tests/repro_qthread_crash.py regression: dialogs destroyed with blocked workers
tests/offline_app_update.py OllaDesk update check (fake GitHub)
tests/engine_test.py        chat engine (fake Ollama)
tests/task_runner_test.py   scheduled tasks (fake Ollama)
tests/task_report_test.py   Telegram report (fake Telegram)
tests/companion_test.py     web companion (server, pairing, reading)
tests/companion_send_test.py web companion (sending, SSE streaming, stop)
tests/sync_test.py          phone-PC live synchronization
tests/companion_models_test.py web companion (download and delete models)
tests/fake_ollama.py        fake Ollama server for offline tests
tests/companion_client.py   HTTP/SSE client for companion tests
tests/release_tools_test.py release scripts (keys and temporary repositories)
io.github.gradia64.OllaDesk.desktop  entry for the applications menu (app ID)
io.github.gradia64.OllaDesk.metainfo.xml  AppStream metadata (software centers)
packaging/                  common .deb/Arch files, rpm spec, PKGBUILD template, AppImage, release key
scripts/                    build (.deb, .rpm, AppImage, sources, Arch), signing, AUR publishing,
                            web icons, screenshots (docs/screenshots/, for AppStream),
                            i18n (update/check of gettext catalogs)
```

## License

This project is distributed under the **GNU General Public License
v3.0**: see the [LICENSE](LICENSE) file.
