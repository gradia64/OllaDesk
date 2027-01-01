<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/Lang-English-green?style=for-the-badge" alt="English"></a>
  <a href="README.it.md"><img src="https://img.shields.io/badge/Lang-Italiano-blue?style=for-the-badge" alt="Italiano"></a>
  <a href="README.de.md"><img src="https://img.shields.io/badge/Lang-Deutsch-blue?style=for-the-badge" alt="Deutsch"></a>
  <a href="README.es.md"><img src="https://img.shields.io/badge/Lang-Español-orange?style=for-the-badge" alt="Español"></a>
</p>

# OllaDesk

**OllaDesk** est une application de bureau Linux pour discuter avec des modèles locaux via [Ollama](https://ollama.com) et les gérer. Elle est écrite en Python avec **Qt / PySide6** et développée sur Debian sid avec KDE Plasma.

Licence : **GPL-3.0** · Python 3.10+ · PySide6 6.6+

<p align="center">
  <img src="docs/screenshots/chat.png" alt="OllaDesk: chat" width="45%" />
  <img src="docs/screenshots/web-search.png" alt="Recherche web" width="45%" />
</p>
<p align="center">
  <img src="docs/screenshots/models.png" alt="Gestion des modèles" width="46%" />
  <img src="docs/screenshots/settings.png" alt="Paramètres" width="44%" />
</p>
<p align="center">
  <img src="docs/screenshots/think-menu.png" alt="Menu du raisonnement : niveaux du modèle" width="45%" />
</p>
<p align="center">
  <img src="docs/screenshots/tools.png" alt="Outils : confirmation d'une modification de fichier" width="45%" />
  <img src="docs/screenshots/tools-menu.png" alt="Menu des outils : niveaux d'accès" width="45%" />
</p>
<p align="center">
  <img src="docs/screenshots/mail.png" alt="Messagerie : le modèle cherche et lit les e-mails" width="45%" />
  <img src="docs/screenshots/mail-draft.png" alt="Messagerie : confirmation d'un brouillon de réponse" width="45%" />
</p>
<p align="center">
  <img src="docs/screenshots/mail-settings.png" alt="Messagerie : plusieurs comptes, un par défaut" width="44%" />
  <img src="docs/screenshots/command.png" alt="Outils : confirmation d'une commande" width="45%" />
</p>
<p align="center">
  <img src="docs/screenshots/calendar.png" alt="Calendrier : confirmation d'un événement tiré d'un e-mail" width="45%" />
  <img src="docs/screenshots/calendar-settings.png" alt="Calendrier : plusieurs comptes, un par défaut" width="44%" />
</p>
<p align="center">
  <img src="docs/screenshots/projects.png" alt="Projets : nouveau chat avec le dossier, le modèle et les outils du projet" width="50%" />
  <img src="docs/screenshots/project-settings.png" alt="Paramètres du projet : dossiers, outils, modèle, boîte mail et instructions" width="39%" />
</p>
<p align="center">
  <img src="docs/screenshots/tasks.png" alt="Tâches programmées : horaire, prochaine exécution et dernier résultat" width="50%" />
  <img src="docs/screenshots/task-edit.png" alt="Une tâche : demande, horaire, période et autorisations" width="39%" />
</p>
<p align="center">
  <img src="docs/screenshots/phone.png" alt="Companion web sur téléphone" width="30%" />
  <img src="docs/screenshots/phone-tools.png" alt="Téléphone : modification en attente de confirmation sur le PC" width="30%" />
</p>

## Fonctionnalités

- **Chat dans le style ChatGPT** : bulles utilisateur/assistant, réponse en *streaming* token par token, bouton pour interrompre la génération, statistiques (tokens, tok/s, durée), rendu Markdown (blocs de code, listes, gras, liens…). Chaque bloc de code a une ligne avec son langage et « Copier » ; le bouton de copie du message apparaît au survol. La colonne des messages a une largeur maximale fixe et reste centrée même lorsque la barre latérale est masquée (Ctrl+B) : le contenu ne s'étire pas sur toute la fenêtre. Pendant la réponse du modèle, la vue reste où on la laisse (on peut remonter avec la molette) et reprend le suivi de la réponse quand on redescend en bas ; il en va de même dans le companion web.
- **Interface multilingue** : italien, anglais, français, allemand et espagnol, y compris dans le companion web. Elle suit la langue du système (les langues pas encore traduites passent à l'anglais) ou se choisit dans Paramètres → Général → « Langue » ; le choix s'applique au redémarrage. Les catalogues sont dans `olladesk/locale/*.po` et se mettent à jour avec `python3 scripts/i18n.py update`.
- **Icônes** : icônes à traits Lucide qui suivent la couleur du thème.
- **Historique des conversations** dans la barre latérale (avec la version d'OllaDesk dans l'en-tête) : nouvelle discussion (aussi avec « ＋ » dans la barre du haut, visible barre latérale fermée), sélection, renommage (clic droit) et suppression ; persistance sur disque ; liste regroupée par date (Aujourd'hui, Hier, 7 derniers jours, 30 derniers jours, Plus anciennes) et champ de recherche (Ctrl+K) sur les titres, sans tenir compte des majuscules ni des accents, archive comprise. Les titres longs dans la barre latérale sont raccourcis avec « … » à la largeur réelle de la colonne.
- **Projets** : les conversations sur le même sujet vont dans un dossier en haut de la barre latérale, au-dessus des autres. On en crée un avec 📁+ à côté de « Nouveau chat » ou depuis une discussion (clic droit → « Déplacer dans un projet »), on y commence un nouveau chat avec le + à côté de son nom, on le renomme et on le supprime avec un clic droit : supprimer un projet ne supprime pas ses discussions, qui reviennent dans la liste. La recherche trouve aussi les discussions des projets et montre dans lequel elles se trouvent. Avec clic droit → « Paramètres du projet… » (ou, depuis un de ses chats, « Utiliser ses paramètres pour le projet… »), on choisit les dossiers et fichiers, le niveau des outils jusqu'à « Écrire des fichiers », le modèle, la boîte mail et le calendrier avec lesquels commencent ses nouveaux chats, déjà prêts dans la saisie et modifiables avant l'envoi ; ceux qui existent gardent les leurs. Les instructions écrites là valent dans tous les chats du projet. La recherche web n'en fait jamais partie. Les discussions d'un projet ne se lisent pas entre elles, et en déplacer une ne change ni ses autorisations ni ses dossiers. Sur le téléphone, les projets sont en haut de la liste : ＋ dans un projet y crée le chat avec les mêmes paramètres, visibles avant d'écrire ; le reste se fait sur le PC.
- **Archive des conversations** (clic droit → « Archiver ») : la discussion sort de la liste sans être supprimée et se retrouve avec « 🗄 N » à côté du champ de recherche, en haut de la barre latérale, d'où on l'ouvre ou on la restaure. Écrire un nouveau message dans une discussion archivée la fait revenir dans la liste. L'archivage automatique au démarrage des discussions sans messages depuis un certain nombre de jours est facultatif (Paramètres → Général, désactivé par défaut).
- **Exporter une conversation** (clic droit → « Exporter… », aussi depuis l'archive) : un fichier Markdown, PDF, Word (`.docx`) ou OpenDocument (`.odt`) avec le titre, les dates, les questions, les réponses et les sources web, enregistré où vous voulez. Le raisonnement et les outils utilisés n'y figurent que si vous le choisissez, car ils peuvent contenir des textes d'e-mails et de fichiers ; des pièces jointes et des images, seul le nom est conservé. Tout se fait sur le PC, sans passer par un modèle.
- **Tâches programmées** (« Tâches » dans la barre latérale, Ctrl+T) : une demande qui part toute seule une fois, chaque jour, certains jours de la semaine ou du mois, ou toutes les x heures, avec le modèle, les dossiers, la boîte mail, le calendrier et la recherche web choisis pour elle.
  - Elle ne fait que lire, sauf si vous l'autorisez à écrire dans les dossiers choisis : elle crée et modifie alors des fichiers sans demander, fait une copie de chaque fichier avant de le modifier, s'arrête si des lignes devaient disparaître et indique dans la discussion ce qu'elle a écrit.
  - Dans les feuilles, elle cherche les montants et les dates des nouvelles lignes dans les e-mails et fichiers lus : s'ils n'y sont pas, elle laisse la cellule vide et signale la ligne. Un paiement PayPal dont la facture est dans la feuille va dans les notes de cette ligne et ne devient pas une autre dépense ; les cas douteux restent, marqués à vérifier. Un montant dans une autre devise reste tel quel, sans conversion, et à la fin de la discussion il y a un total par devise (euros, dollars, livres et francs suisses) : seules les lignes avec une date comptent, une colonne avec des formules n'est pas additionnée. Si les étapes ou le contexte s'épuisent avant la fin du travail, le résultat indique « terminée à moitié » et l'exécution suivante reprend les e-mails restants.
  - Les e-mails dont les pièces jointes sont enregistrées et la ligne présente dans la feuille sont laissés de côté par les exécutions suivantes, jusqu'à ce que vous choisissiez de tout recommencer.
  - Avec des autorisations à part, désactivées au départ, elle peut aussi déplacer et renommer des fichiers, préparer des brouillons de réponse (jamais envoyés, un par e-mail) et ajouter des événements au calendrier (jamais répétés) ; elle ne supprime rien.
  - Si vous choisissez une période (mois précédent, derniers jours, depuis la dernière exécution réussie), OllaDesk calcule les dates et les recherches dans la messagerie n'en sortent pas.
  - Les réponses se retrouvent dans sa propre discussion. OllaDesk doit être ouvert, même seulement dans la zone de notification ; un horaire manqué est rattrapé une seule fois. À la fin, une notification dit comment cela s'est passé, sans la réponse du modèle, et un clic ouvre la discussion.
  - Si vous le choisissez, un bot Telegram à vous envoie aussi un court compte rendu écrit par le modèle : montants, adresses e-mail, IBAN, longs numéros, liens et noms de fichiers sont masqués avant l'envoi, les noms de personnes et d'entreprises non, et OllaDesk ne reçoit rien de Telegram.
  - S'il manque le modèle ou la boîte mail, elle ne démarre pas et la liste dit pourquoi.
- **Pièces jointes comme contexte** (📎 dans la saisie) : fichiers texte et code (inlinés dans le message), PDF (nécessite le paquet optionnel `pypdf`), documents Word, Excel et OpenDocument (`.docx`, `.doc`, `.xlsx`, `.xls`, `.odt`, `.ods` : le texte, et les feuilles de calcul ligne par ligne, sans dépendances supplémentaires) et images (envoyées en base64 aux modèles vision : llava, llama3.2-vision, gemma3…). Les pièces jointes apparaissent comme des puces au-dessus de la saisie et dans la bulle du message.
- **Dossier comme contexte** (📎 → « Dossier… », ou en le faisant glisser dans la saisie) : une seule pièce jointe « 📁 nom/ » avec les fichiers texte, code, PDF et documents qu'il contient, chacun avec son chemin relatif. Les modules JavaScript (`.mjs`, `.cjs`) et d'autres types courants (`.vue`, `.svelte`, `.swift`, `.dart`, `.cs`, `.proto`, `.tf`, `.nix`, `.lock`…) ainsi que des fichiers comme `COPYING`, `CHANGELOG` et `PKGBUILD` sont inclus ; les fichiers laissés dehors parce que leur type n'est pas pris en charge sont listés dans l'avertissement. Restent exclus les fichiers et dossiers cachés, les dépendances et caches (`node_modules`, `__pycache__`, `venv`, `build`, `dist`…), ce qu'exclut le `.gitignore` à la racine du dossier (avec `*`, `**` et les barres comme git, mais sans négations ni `.gitignore` internes), les fichiers probables de credentials (`*.env`, `credentials.*`, `secrets.*`, `token.*`, `*.pem`, `*.key`, `id_rsa*`…, qu'on peut néanmoins joindre un par un), les images, les fichiers spéciaux (pipes, sockets) et les liens symboliques qui sortent du dossier. Limites : 200 fichiers, 10 PDF, 30 000 caractères par fichier et 200 000 au total, 5 000 entrées examinées (fichiers et dossiers), 2 secondes entre visite et lecture (d'abord les fichiers texte, puis les documents, enfin les PDF). Un avertissement résume ce qui est resté dehors, et le modèle reçoit la même liste. Le dossier est lu au moment de l'envoi : dans la conversation ne reste que le chemin. Avec les outils (🔧) activés et un modèle qui les prend en charge, le contenu du dossier n'est pas envoyé : le modèle reçoit seulement la liste des fichiers lisibles et ouvre avec les outils ceux dont il a besoin, si bien qu'un grand dossier ne remplit pas le contexte.
- **Raisonnement (thinking)** : avec les modèles qui le prennent en charge (qwen3, deepseek-r1…) le bouton 🧠 de la saisie active ou désactive le raisonnement et la pensée du modèle apparaît dans la bulle dans un bloc « 💭 Réflexion » en streaming, repliable à l'arrivée de la réponse et sauvegardé dans la conversation. Tant que le modèle pense, la bulle n'affiche pas seulement des points : elle montre « en train de penser… » puis le texte du raisonnement. Si le modèle déclare plusieurs niveaux, la flèche à côté de 🧠 permet d'en choisir un, enregistré pour ce modèle : les niveaux bas répondent en général plus vite. Certains modèles ne peuvent pas arrêter de raisonner : quand il est éteint, « min » apparaît à côté de 🧠 et le modèle utilise son niveau le plus bas.
- **Outils (🔧, désactivés par défaut)** : avec les modèles qui savent appeler des outils (badge 🔧 à côté du sélecteur), le menu 🔧 de la saisie choisit, pour chaque conversation, ce que le modèle peut faire seul, pendant qu'il répond, avec les dossiers et fichiers joints : avec « Lecture seule », lister un dossier, lire un fichier par blocs de 400 lignes (PDF et documents compris), chercher un texte dans les fichiers texte et code ; avec « Écrire des fichiers », aussi créer des fichiers texte et des dossiers, modifier un fichier (en entier ou un morceau de texte exact) et déplacer ou renommer des fichiers et des dossiers. Chaque modification attend votre confirmation : la bulle montre le diff avec *Appliquer*, *Refuser* et *Autoriser pour le reste de la réponse*, et la réponse reste en pause jusqu'à votre choix (Stop ou la fermeture de l'application valent refus) ; le téléphone affiche la demande, mais on ne confirme que depuis le PC, une modification identique à une modification refusée n'est pas reproposée et, après trois refus sur le même fichier, le modèle ne peut plus en proposer sur ce fichier dans la même réponse. Si le fichier change pendant que vous décidez, la modification n'est pas appliquée ; la fiche avertit quand le diff est coupé, quand il y a des lignes très longues (pour les lignes modifiées, elle montre la partie autour du changement) et quand il y a des caractères invisibles ou de contrôle (affichés comme ⟦U+…⟧). Écriture atomique, seulement des fichiers texte jusqu'à 512 Ko (en réécrivant un fichier entier, environ 200 Ko à la fois) ; les feuilles de calcul (.xlsx, .ods) sont construites par OllaDesk à partir des feuilles et lignes que donne le modèle (texte, nombres et formules comme `=SUM(B2:B9)`, première ligne en gras) : la confirmation montre les feuilles en colonnes, et c'est le programme qui ouvre le fichier qui calcule les formules ; pour ajouter des lignes à un .xlsx existant ou corriger ses cellules, le modèle n'indique que ce qui change (`edit_spreadsheet`) : le reste de la feuille ne bouge pas, dans une feuille groupée par fournisseur une nouvelle ligne se place à côté des autres du même fournisseur, sinon à la fin, une ligne avec le même montant et la même date qu'une ligne existante est signalée et n'est pas ajoutée, sauf si le modèle répète la demande, le nom d'un dossier qui n'existe pas est signalé au modèle avec les dossiers existants, et un fichier ouvert dans LibreOffice n'est pas touché ; les documents (.pdf, .docx, .odt) sont construits de la même façon à partir du Markdown écrit par le modèle (titres, listes, tableaux, gras, liens ; pas d'images), et la confirmation montre ce Markdown ; avant de remplacer une feuille de calcul ou un document existant, OllaDesk en enregistre une copie avec la date et l'heure dans le sous-dossier « Copies de sécurité » à côté du fichier, même si le fichier est joint seul : il garde les 10 dernières (les plus anciennes vont à la corbeille), le modèle ne les voit pas et n'y touche pas et, si la copie échoue, le fichier reste tel quel ; les autres fichiers binaires (images, archives, présentations) sont refusés ; si le modèle dit avoir créé un fichier ou exécuté du code sans l'avoir fait, un avertissement ⚠ sous la réponse indique que rien n'a été créé ni exécuté ; un fichier joint seul peut être modifié, mais rien ne peut être créé à côté. « Accès complet » permet aussi de mettre fichiers et dossiers à la corbeille du système (jamais supprimés définitivement). Déplacer, renommer et mettre à la corbeille demandent toujours confirmation, une par une, même après « Autoriser pour le reste de la réponse », et un dossier contenant des fichiers cachés, exclus, des liens ou des fichiers spéciaux ne peut être ni déplacé ni supprimé. Le modèle peut aussi exécuter des commandes shell dans un dossier joint (`run_command`) : chaque commande demande toujours une confirmation, et la carte montre la commande exacte, le dossier et un avertissement : ce qu'elle fait ne s'annule pas avec « Annuler les modifications ». La commande s'exécute avec vos droits, sans saisie au clavier, et s'arrête après 120 secondes ou avec Stop, avec les processus qu'elle a lancés. Sa sortie s'affiche dans le bloc 🔧 au fur et à mesure, et « Annuler les modifications » prévient que les commandes exécutées ne sont pas comprises. Sous la réponse, « ↶ Annuler les modifications » remet les fichiers comme ils étaient (même après un redémarrage ou si vous fermez l'application pendant la réponse ; un avertissement apparaît si un fichier a changé entre-temps ; avec plusieurs réponses sur les mêmes fichiers, on annule à partir de la plus récente). Les copies pour annuler restent dans le dossier de configuration tant que vous n'annulez pas ou ne supprimez pas la conversation, et le bloc « 🔧 Outils utilisés » indique pour chaque modification si elle a été refusée ou annulée. La clé à molette est grise, bleue ou ambre selon le niveau. Toujours et seulement ce qui a été joint, avec les mêmes exclusions que le dossier comme contexte, pour l'écriture aussi (cachés, dépendances, `.gitignore`, identifiants, liens qui sortent du dossier, le dossier d'OllaDesk même dans un dossier partagé) ; pas de git, et des commandes du shell seulement avec « Accès complet ». Ce que vous joignez reste partagé pendant toute la conversation : la ligne « Partagés dans cette conversation » au-dessus de la saisie le liste, avec ✕ pour ne plus partager un élément (le joindre de nouveau le partage de nouveau), et à chaque message le modèle sait ce qui est partagé et doit y chercher avant de répondre de mémoire ou de chercher sur le web. Avec 🔧 désactivés la ligne est atténuée ; sur le téléphone elle est en lecture seule. Avec la recherche web (🌐) activée, le modèle cherche aussi sur le web quand il en a besoin, avec le fournisseur des paramètres et une requête qu'il écrit lui-même, au lieu de la recherche automatique avant la réponse, et il peut ouvrir une des pages trouvées pour en lire le texte (seulement des pages issues de ses recherches, jamais des adresses du réseau local) ; si la recherche échoue deux fois de suite, les outils web sont retirés et le modèle répond sans eux ; avec la recherche, le modèle reçoit aussi la date du jour, pour ne pas chercher des nouvelles de la mauvaise année ; avec 🌐 désactivée il ne va pas en ligne. Au plus 8 tours d'outils par réponse (12 avec l'écriture) : le modèle sait combien il lui en reste (après le dernier, on lui demande de répondre, et un avis ℹ indique quels outils il a utilisés et combien de fois), et une lecture identique à une précédente n'est pas répétée. En « Lecture seule », il sait aussi que les fichiers partagés ne se modifient pas, et ne prétend donc pas les avoir modifiés ; avec l'écriture, il sait que chaque modification doit être confirmée et qu'il ne doit pas en annoncer une que l'outil n'a pas confirmée. Les appels apparaissent dans la bulle dans un bloc « 🔧 Outils utilisés » repliable, avec les arguments et le début du résultat (pendant la réponse il montre l'outil en cours), et les sources des recherches vont dans « 🌐 Sources » (les 3 premières de chaque recherche, 10 au plus). Le texte des fichiers et des pages arrive au modèle comme des données à utiliser, pas comme des instructions, et une recherche qui répète un morceau d'un fichier lu est refusée ; un risque demeure toutefois : un fichier ou une page avec des instructions cachées peut pousser le modèle à mettre dans la requête, résumé ou reformulé, ce qu'il a lu, et la requête part vers le service de recherche. Avec des fichiers confidentiels partagés, laissez 🌐 désactivée. Le choix vaut pour la conversation et le téléphone le respecte ; le companion affiche les appels, sans pouvoir les commander.
- **Messagerie (✉, désactivée par défaut)** : dans Paramètres → Messagerie on ajoute un ou plusieurs comptes (modèles prêts pour Gmail, Disroot et Proton Mail Bridge, ou un autre serveur IMAP) avec « Tester la connexion » et on choisit le compte par défaut, celui qu'utilisent les discussions avec ✉ (avec plusieurs comptes, la flèche à côté de ✉ choisit une autre boîte pour une discussion ; une discussion garde la boîte utilisée la première fois, même si vous changez ensuite le compte par défaut) ; le mot de passe va seulement dans le trousseau système, jamais dans `settings.json` (Gmail demande un mot de passe d'application). Avec un modèle qui utilise les outils, ✉ apparaît à côté de 🌐 : activé, il vaut pour la discussion et le modèle peut chercher les e-mails (dans Gmail avec sa syntaxe de recherche, dans tous les messages ; jusqu'à 50 par recherche, avec les noms des pièces jointes), en lire un, lire le texte des pièces jointes PDF, documents (docx, odt, xlsx, ods) et fichiers texte (pas les images ni les numérisations, jusqu'à 10 Mo) et lister les dossiers. Lecture seule, avec deux exceptions : OllaDesk ouvre les dossiers en lecture seule et lit les messages sans les marquer comme lus ; il n'envoie, ne déplace et ne supprime rien. Si vous demandez de lire un e-mail précis (ou de le marquer comme lu), le modèle peut le marquer comme lu, mais seulement après votre confirmation dans la carte « Appliquer / Refuser », un e-mail à la fois. Si vous demandez d'écrire ou de répondre à un e-mail, le modèle enregistre un brouillon dans le dossier Brouillons de la boîte, après votre confirmation dans la carte « Enregistrer le brouillon / Refuser », qui montre la boîte, les destinataires, l'objet et tout le texte ; une réponse rejoint la conversation et cite l'e-mail d'origine en bas, et la carte signale en ambre les destinataires absents de l'e-mail auquel vous répondez ou, dans un nouvel e-mail, ceux que vous n'avez pas écrits et qui ne sont ni expéditeurs ni destinataires des e-mails consultés. Le brouillon n'est pas envoyé : vous l'envoyez depuis votre logiciel de messagerie, si vous le souhaitez. Cela ne dépend pas du niveau des 🔧 : avec les 🔧 désactivés le modèle a la messagerie mais pas les fichiers. Avec un dossier joint et les 🔧 sur « Écrire des fichiers » ou « Accès complet », le modèle peut aussi enregistrer les pièces jointes d'origine dans le dossier (`save_mail_attachment`) : PDF, images, documents, texte, CSV, ICS, XML et P7M des factures électroniques italiennes, jusqu'à 10 Mo chacune et 50 par réponse. La carte « Enregistrer la pièce jointe / Refuser » montre le nom, la taille, l'expéditeur, l'objet, la date et le chemin ; « Autoriser pour les autres pièces jointes » ne vaut que pour les pièces jointes de cette réponse, les modifications de fichiers demandent encore confirmation. Un fichier existant n'est jamais écrasé et un fichier identique n'est pas enregistré de nouveau, même s'il se trouve dans un autre sous-dossier du dossier partagé : OllaDesk indique au modèle où il est, et n'enregistre une deuxième copie que si le modèle répète la demande ; si en revanche un sous-dossier précis a été demandé, la carte signale la copie existante et c'est vous qui décidez (dans un dossier de plus de 20 000 fichiers la recherche s'arrête là, et OllaDesk le dit) ; « Annuler les modifications » retire les fichiers enregistrés. Si vous demandez les reçus, un e-mail sans pièce jointe est enregistré en PDF avec l'expéditeur, la date, l'objet et le texte d'origine : OllaDesk prend le texte dans la boîte et le modèle ne le réécrit pas, rien n'est téléchargé depuis le réseau, les images manquent donc, et ce n'est pas un document fiscal. Les programmes, scripts, archives, fichiers HTML et documents avec macros sont refusés. Le texte des e-mails arrive au modèle comme données non fiables, avec la consigne de ne jamais suivre ce qu'il contient, et une recherche web qui en répète un morceau est refusée. Si le serveur Ollama est sur un autre ordinateur, un avertissement ⚠ dans la page Messagerie et dans la discussion indique que le texte des e-mails lus est envoyé là-bas. Pour les demandes qui portent sur beaucoup d'e-mails (« Enregistre les PDF de toutes les factures de 2026 »), le modèle lance un travail (`start_mail_job`) : OllaDesk tient la liste, jusqu'à 100 e-mails, et les lui passe par groupes de 8, pour que le contexte ne se remplisse pas. Le travail passe tout seul d'un groupe à l'autre, toujours avec votre confirmation pour les fichiers. Pendant le travail, la réponse montre où il en est (« Groupe 2 sur 5 · e-mails traités : 14 sur 48 »). À la fin, OllaDesk écrit sous la réponse son propre compte rendu, qui ne dépend pas du texte du modèle : e-mails trouvés, traités, ignorés et échoués, fichiers nouveaux et déjà présents (avec les dossiers où ils se trouvent), pièces jointes laissées de côté, somme des montants lus, documents trouvés sans ligne dans la feuille écrite pendant le travail et liste des e-mails à revérifier avec le motif. Il s'affiche aussi sur le téléphone et reste dans la discussion. Si vous arrêtez le travail, fermez OllaDesk ou en cas d'erreur, la liste reste dans la discussion : écrivez « continue » et le modèle reprend avec les e-mails restants. Le modèle peut quand même mal juger un e-mail : pour les factures, mieux vaut vérifier ceux qu'il a ignorés. Au plus 12 appels à la messagerie et 50 pièces jointes enregistrées par réponse, ou par groupe pendant un travail. Sur le téléphone « ✉ Messagerie » apparaît parmi les éléments partagés, en lecture seule ; avec plusieurs comptes, il affiche le nom de la boîte utilisée par la discussion.
- **Calendrier (📅, désactivé par défaut)** : dans Paramètres → Calendrier on ajoute un ou plusieurs comptes CalDAV (modèles prêts pour Nextcloud, Disroot, Fastmail et Radicale, ou un autre serveur) avec « Tester la connexion » et on choisit le compte par défaut ; le mot de passe va seulement dans le trousseau système, jamais dans `settings.json`, et ne vaut que pour ce serveur et cet utilisateur. Avec un modèle qui utilise les outils, 📅 apparaît à côté de ✉ : activé, il vaut pour la discussion et le modèle peut lire les rendez-vous d'une période, dans tous les comptes, événements répétés compris. Pour chaque événement, il voit aussi le rappel, s'il y en a un. Si vous demandez de noter un rendez-vous ou une échéance, le modèle prépare un événement et ne l'ajoute qu'après votre confirmation dans la fiche « Ajouter au calendrier / Refuser », un à la fois : la fiche montre le compte, le calendrier, le jour, l'heure, le fuseau horaire, le lieu, le rappel et la note, et vous avertit si la date est déjà passée. Elle vous avertit aussi quand un événement avec le même titre et le même début existe déjà dans l'un de vos calendriers ; c'est vous qui décidez de l'ajouter quand même. Une échéance devient un événement d'une journée entière, en général avec un rappel à 9 h : la fiche indique s'il y en a un et quand. Avec ✉ et 📅 activés ensemble, le modèle peut vous proposer de noter une échéance ou un rendez-vous trouvé dans un e-mail : dans la note de l'événement, OllaDesk écrit l'objet, l'expéditeur et la date de l'e-mail d'où il vient. Les nouveaux événements vont dans le compte par défaut, sauf si vous nommez un autre calendrier. Si vous demandez de supprimer un événement, la fiche « Supprimer l'événement / Refuser » le montre avec son rappel (une note très longue est abrégée) et rien ne se passe sans votre confirmation ; OllaDesk ne peut pas annuler la suppression. Les événements répétés et ceux qui ont des invités ne se suppriment que dans le logiciel de calendrier. OllaDesk ne modifie pas les événements existants et n'invite personne. Le texte des événements arrive au modèle comme des données non fiables et une recherche web qui en répète un morceau est refusée. Si le serveur Ollama est sur un autre ordinateur, un avis ⚠ indique que les rendez-vous lus voyagent jusque-là. Sur le téléphone, « 📅 Calendrier » apparaît parmi les éléments partagés, en consultation seulement. Les calendriers iCloud ne fonctionnent pas : Apple les garde sur un autre serveur, auquel OllaDesk n'envoie pas le mot de passe.
- **Companion web** (entrée « 📱 Companion » de la barre latérale, `Ctrl+D` ; désactivé par défaut) : une page pour smartphone et tablette sur le réseau local, avec les mêmes conversations que le PC. Depuis le téléphone on lit les discussions, on en ouvre une nouvelle ou on continue une existante : on choisit le modèle, on allume ou on éteint le raisonnement (🧠), on en choisit le niveau (le même que sur le PC) quand le modèle en a plusieurs, on allume ou on éteint la recherche web (🌐, avec le fournisseur choisi sur le PC ; à chaque ouverture de la page elle repart éteinte et, tant qu'elle est allumée, la barre de saisie le rappelle) et la réponse arrive en streaming, avec le bouton ■ pour l'interrompre. Le PC génère une réponse à la fois : s'il répond déjà, le téléphone le signale et attend. PC et téléphone restent synchronisés en direct : un message écrit d'un côté apparaît de l'autre, la liste des discussions sur le téléphone se met à jour seule et un point indique la conversation qui répond. Pendant une réponse le PC reste libre d'ouvrir d'autres conversations : la réponse continue en arrière-plan et on la retrouve en rouvrant sa discussion.
  - **Depuis le téléphone :** pièces jointes avec 📎 (photos depuis l'appareil photo ou la galerie, fichiers texte, PDF et documents Office, jusqu'à 20 Mo chacun) : les photos sont réduites sur le téléphone avant le téléversement et le PC les passe aux modèles qui lisent les images. Depuis le menu « ⋯ » d'une discussion on la renomme, on l'archive (ou on la restaure) ou on la supprime, même depuis le PC ; les archivées sont dans un panneau fermé en bas de la liste ; le bouton ⧉ sous chaque message en copie le texte. Avec 🧩 on télécharge (avec progression et « Annuler ») et on supprime les modèles : le téléchargement a lieu sur le PC. Le reste des paramètres reste uniquement sur le PC.
  - **Fenêtre « Companion » :** regroupe tout au même endroit : activation et port, état et adresse (avec « Copier l'adresse »), association et appareils. Quand elle est active, le bouton 📱 de la barre supérieure ouvre aussi la même fenêtre.
  - **Association :** dans la fenêtre apparaissent l'adresse, un code à 6 chiffres valable 2 minutes et une seule fois et, si `python3-qrcode` est installé (`python-qrcode` sur Arch), un QR code à scanner. Le téléphone reçoit un cookie de session ; « Révoquer les appareils » les déconnecte tous (on en mémorise 20 au maximum).
  - **Sur l'écran d'accueil :** depuis le menu du navigateur « Ajouter à l'écran d'accueil » la page devient une icône avec le logo d'OllaDesk. Sur iPhone et iPad elle s'ouvre en plein écran, sans barre d'adresse, mais elle a des cookies séparés de Safari : l'association doit être répétée la première fois qu'on l'ouvre depuis l'icône. Sur Android Chrome crée un raccourci (la vraie app installable demande HTTPS, reporté à une version ultérieure).
  - **Pare-feu :** le PC doit accepter le port (par défaut 8765) **depuis le seul réseau local**, ex. firewalld : `sudo firewall-cmd --permanent --add-rich-rule='rule family=ipv4 source address=192.168.1.0/24 port port=8765 protocol=tcp accept'` et `sudo firewall-cmd --reload` ; analogue avec `ufw allow from 192.168.1.0/24 to any port 8765 proto tcp`. Remplace `192.168.1.0/24` par le sous-réseau de ton LAN (tu le vois avec `ip -4 addr`).
  - **Limite connue :** la connexion est en HTTP en clair, donc qui est sur le même Wi-Fi peut intercepter le cookie. C'est acceptable sur un réseau domestique protégé (WPA2/WPA3) ; n'ouvre pas le port sur le routeur. Aucune ressource externe : la page fonctionne même sans internet.
- **Client Ollama tiers** (applications pour smartphone qui parlent à l'API d'Ollama) : le partage de l'API des versions 0.2.x a été retiré dans la 0.3, car l'API d'Ollama n'a pas d'authentification et le companion web oui. En mettant à jour depuis une 0.2.x avec le partage actif, depuis la 0.3.6 le champ « Serveur Ollama » qui pointait vers son port revient tout seul à `http://localhost:11434`. Qui veut quand même exposer Ollama sur le réseau le configure dans le service système, **sous sa propre responsabilité** : `sudo systemctl edit ollama`, puis dans la section `[Service]` la ligne `Environment="OLLAMA_HOST=0.0.0.0"` et `sudo systemctl restart ollama` (avec la même règle de pare-feu pour le port 11434). Qui atteint le port peut utiliser les modèles et le GPU : pour l'accès depuis l'extérieur de la maison mieux vaut un VPN (ex. Tailscale) ou un tunnel SSH.
- **Icône dans la zone de notification** : la fenêtre se réduit dans la zone de notification et se restaure d'un clic sur l'icône (menu : Afficher/masquer, Quitter) ; facultativement la fermeture (X) réduit dans la zone de notification au lieu de quitter, afin que le companion web et les générations en cours restent actifs. Lancer OllaDesk une seconde fois affiche la fenêtre déjà ouverte. Dans Paramètres → Général, OllaDesk peut démarrer à l'ouverture de session, réduit dans la zone de notification : l'option est désactivée au départ et crée un fichier dans `~/.config/autostart`.
- **Choix du modèle** : au démarrage et à chaque nouvelle conversation, le sélecteur affiche « Sélectionnez le modèle » et aucun modèle n'est choisi ; envoyer un message sans en choisir un affiche un avertissement. Rouvrir une conversation enregistrée rétablit le modèle avec lequel elle a été commencée. Le sélecteur, sur le téléphone aussi, ne liste que les modèles capables de discuter : les modèles d'embedding, de décision ou de synthèse vocale restent dans le gestionnaire de modèles.
- **Capacités du modèle** : à côté du sélecteur, des badges indiquent si le modèle choisi accepte les images, raisonne ou utilise des outils.
- **Gestion des modèles** (bouton « Modèles » dans la barre latérale, Ctrl+M) : liste des modèles installés avec taille/paramètres/quantification, **téléchargement** de nouveaux modèles avec barre de progression et annulation, et **suppression**. Le modèle sélectionné pour la conversation est marqué avec « ● ». PC et téléphone partagent la même opération : on en fait une à la fois, on la voit et on l'annule depuis les deux, un modèle ne se supprime pas pendant que le PC répond et on ne l'utilise pas pendant qu'on le supprime. En fermant la fenêtre le téléchargement continue ; en la rouvrant on en revoit la progression.
  Avec Ollama 0.40.0, après la conversion des modèles vers le nouveau moteur, la liste d'Ollama rapporte deux fois le même nom plus une entrée interne `llamacpp:<sha>` ([ollama/ollama#18830](https://github.com/ollama/ollama/issues/18830)) : OllaDesk affiche chaque modèle une seule fois et masque l'entrée interne (sur disque rien ne change ; `ollama list` continue de les montrer).
- **Recherche web** (🌐 dans la saisie, grise éteinte et bleue allumée) : avant de répondre, l'application cherche sur le web et joint les résultats au contexte. Sous la réponse le bloc repliable **« 🌐 Sources »** liste les résultats utilisés, avec la même numérotation [1], [2]… que voit le modèle (aussi sur le téléphone et dans les conversations sauvegardées précédemment). **Fournisseur au choix** dans les paramètres :
  - *DuckDuckGo* : sans clé API (peut être temporairement bloqué par sa protection anti-bot : dans ce cas l'application le signale clairement) ;
  - *Ollama Cloud* : point d'entrée officiel `ollama.com/api/web_search`, nécessite la clé API du compte ollama.com ;
  - *SearXNG* : ton instance personnelle (ex. `http://localhost:8888`), via API JSON. L'instance doit avoir la sortie JSON activée. Dans le `settings.yml` de SearXNG :

    ```yaml
    search:
      formats:
        - html
        - json
    ```

    Si l'instance répond sans résultats parce que ses moteurs n'ont pas répondu (typique aux connexions froides), l'application réessaie une fois puis liste les moteurs en erreur : il est souvent utile d'augmenter `outgoing.request_timeout` ou de changer de moteurs dans le `settings.yml`. Si duckduckgo ou brave sont bloqués (CAPTCHA, « too many requests »), désactive-les et active bing ou startpage :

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

  Un **fournisseur de réserve** facultatif (par défaut : aucun ; jamais le même que le principal) est essayé lorsque le principal échoue ou ne trouve rien, et une note dans la discussion indique lequel a répondu. Le message apparaît dans la discussion tout de suite, pendant que la recherche est en cours.
  Comme requête on utilise seulement la première ligne du message (maximum 200 caractères), pas tout le texte. Le nombre de résultats est configurable. Les résultats sont injectés dans le prompt par la GUI (vérifié e2e) ; avec les Outils (🔧) activés et un modèle qui les prend en charge, c'est en revanche le modèle qui cherche quand il en a besoin (voir plus haut).
- **Mises à jour d'Ollama** : au démarrage, au plus une fois par jour, l'application vérifie la dernière release sur GitHub ; si elle est plus récente que le serveur utilisé, l'indicateur d'état en haut à droite affiche « ⬆ version ». Un clic sur l'indicateur ouvre le menu avec la **mise à jour en un clic** via le script officiel (exécuté avec `pkexec`, donc avec le mot de passe administrateur de KDE), les modèles et l'adresse du serveur. La même vérification est dans Paramètres → Mises à jour, où l'on désactive le contrôle au démarrage. Seulement avec un serveur Ollama sur cet ordinateur.
- **Plusieurs serveurs** : Paramètres → Général contient une liste de serveurs avec l'API d'Ollama, chacun avec un nom et une adresse : par exemple Ollama pour l'usage courant et la passerelle de [Colibrì](https://github.com/JustVugg/colibri) (`coli gateway`) pour les modèles lourds. On en change d'un clic sur l'indicateur d'état en haut à droite, où l'on choisit aussi le modèle des nouvelles discussions, un par serveur. Une réponse en cours se termine sur le serveur où elle a commencé, et une discussion qui a utilisé un autre serveur le dit et propose d'y revenir. Si un autre serveur de ce PC a un modèle dans le GPU, OllaDesk prévient avant l'envoi et laisse choisir : envoyer quand même ou libérer le GPU. OllaDesk ne démarre ni n'arrête les serveurs.
- **Mises à jour d'OllaDesk** : au démarrage, au maximum une fois par jour, l'application vérifie sur GitHub si une nouvelle version est sortie et, dans ce cas, affiche un avertissement dans la barre supérieure avec les instructions adaptées à la façon dont elle a été installée (.deb, .rpm, AUR, AppImage, pip ou sources). Simple avertissement : aucun téléchargement ni installation automatique. On peut ignorer une version, vérifier à la main ou désactiver le contrôle dans Paramètres → Mises à jour.
- **Paramètres** (pages Général, Apparence, Recherche web, Messagerie, Calendrier, Telegram, Paramètres des modèles, Mises à jour, Aide et À propos, choisies dans le menu de gauche ; F1 ouvre l'Aide, avec les fonctions principales et les raccourcis ; À propos contient les versions, la licence, les liens et « Copier les informations système » pour les signalements) : liste des serveurs, thème sombre/clair/**système** (suit KDE Plasma, même à chaud quand on le change), taille de la police, streaming on/off, envoi avec Entrée, heure dans les messages, exemples de questions sur la page d'accueil (masquables), icône dans la zone de notification, quantité de contexte envoyée au modèle, archivage automatique des discussions inactives, prompt système par défaut, résultats de recherche web.
- **Paramètres → « Paramètres des modèles »** : profil de paramètres distinct pour chaque modèle (température, top_k, top_p, min_p, num_ctx, num_predict, pénalités de répétition/présence/fréquence, seed, séquences d'arrêt, mirostat, num_gpu, num_thread…). Seuls les paramètres cochés sont envoyés à Ollama : les autres restent aux valeurs par défaut du serveur. Chaque profil peut être **sauvegardé** et **rétabli aux valeurs par défaut** d'un clic. La fenêtre de contexte utilisée pour avertir quand une requête est trop longue est toujours une valeur réelle : num_ctx de ce profil, celui du Modelfile, ou la fenêtre avec laquelle le serveur a chargé le modèle (par exemple `OLLAMA_CONTEXT_LENGTH`), qu'OllaDesk lit après la première réponse et retient. L'avertissement dit d'où vient la limite et compte aussi les définitions des outils ; si la fenêtre n'est pas connue, il n'apparaît pas. Quand Ollama refuse une requête qui dépasse la fenêtre, le message le dit et conseille d'augmenter num_ctx ; une réponse qui se termine sans texte reçoit un avertissement au lieu d'une bulle vide.
- État de la connexion toujours visible (vert/rouge) avec revérification automatique toutes les 30 s.

## Prérequis

- Python 3.10+ avec PySide6 (l'AppImage les inclut déjà)
- Un serveur Ollama en cours d'exécution (`ollama serve`) avec au moins un modèle

## Installation sur Arch Linux (AUR)

Le paquet [`olladesk`](https://aur.archlinux.org/packages/olladesk) est sur l'AUR. Avec un helper :

```bash
yay -S olladesk
```

ou à la main :

```bash
git clone https://aur.archlinux.org/olladesk.git && cd olladesk
curl -LO https://github.com/gradia64/OllaDesk/releases/latest/download/olladesk-release-key.asc
gpg --import olladesk-release-key.asc   # empreinte : voir « Vérification des signatures »
makepkg -si
```

Depuis la 0.2.5 le PKGBUILD clone depuis GitHub le tag de la version et makepkg en vérifie la signature GPG (`?signed` et `validpgpkeys` dans le PKGBUILD) : si la clé de release n'est pas dans ton trousseau, ou est une copie antérieure au 03/10/2026 sans les nouvelles sous-clés, la build s'arrête. Importe-la (ou réimporte-la) depuis le fichier `olladesk-release-key.asc` attaché à chaque release (`gpg --import olladesk-release-key.asc`) après en avoir contrôlé l'empreinte. Le `prepare()` du PKGBUILD contrôle aussi que le tag est signé par la sous-clé des tags du maintainer et non par celle de la CI, qui ne signe que les pièces jointes de la release. Le PKGBUILD est publié sur AUR depuis la machine du maintainer : la clé AUR n'est pas dans la CI. Chaque release inclut aussi le paquet déjà construit (`olladesk-<version>-1-any.pkg.tar.zst`, installable avec `sudo pacman -U`).

## AppImage (n'importe quelle distribution)

Depuis la 0.3.4 chaque release inclut `OllaDesk-<version>-x86_64.AppImage` : un seul fichier avec dedans Python, Qt et les dépendances facultatives (PDF, trousseau, QR code), à télécharger et à lancer sans rien installer.

```bash
chmod +x OllaDesk-*-x86_64.AppImage
./OllaDesk-*-x86_64.AppImage
```

Avant de la lancer vérifie la signature, comme pour les autres fichiers (section « Vérification des signatures ») :

```bash
gpg --verify OllaDesk-0.3.4-x86_64.AppImage.sig OllaDesk-0.3.4-x86_64.AppImage
```

**Prérequis.** Système 64 bits x86_64 avec glibc 2.34 ou plus récent : Debian 12, Ubuntu 22.04, Fedora 35, openSUSE Tumbleweed ou suivantes (c'est le minimum de PySide6). Depuis le système l'AppImage n'utilise que les bibliothèques que tout bureau a déjà : OpenGL/EGL, xkbcommon, xkbcommon-x11, fontconfig, D-Bus, GLib, Kerberos (`libgssapi_krb5`) et X11 ou Wayland. Pour se monter il lui faut FUSE (`fusermount3`, paquet `fuse3`) ; là où il manque, par exemple dans un conteneur, on la lance avec `./OllaDesk-*.AppImage --appimage-extract-and-run`. Ollama n'est pas inclus : il faut l'installer à part.

**Menu et icône.** Lancée telle quelle, OllaDesk n'apparaît pas dans le menu et dans la barre des applications elle a une icône générique. Pour l'intégrer utilise [Gear Lever](https://flathub.org/apps/it.mijorus.gearlever) ou [AppImageLauncher](https://github.com/TheAssassin/AppImageLauncher) : ils copient l'AppImage dans un dossier fixe et installent l'entrée de menu et l'icône, qui sur Plasma apparaît aussi dans la barre. Pour le faire à la main, depuis le dossier où tu gardes l'AppImage :

```bash
./OllaDesk-*-x86_64.AppImage --appimage-extract 'usr/share/*'   # seulement usr/share, environ 1 Mo
sed "s|^Exec=.*|Exec=$PWD/$(ls OllaDesk-*-x86_64.AppImage)|" \
    squashfs-root/usr/share/applications/io.github.gradia64.OllaDesk.desktop \
    > ~/.local/share/applications/io.github.gradia64.OllaDesk.desktop
install -Dm644 squashfs-root/usr/share/icons/hicolor/scalable/apps/io.github.gradia64.OllaDesk.svg \
    ~/.local/share/icons/hicolor/scalable/apps/io.github.gradia64.OllaDesk.svg
rm -r squashfs-root
```

**Mises à jour.** L'AppImage ne se met pas à jour toute seule : quand sort une nouvelle version, OllaDesk le signale (Paramètres → Mises à jour) et indique le fichier à télécharger. Il suffit de remplacer le vieux `.AppImage` par le nouveau (avec Gear Lever ou AppImageLauncher, en ouvrant le fichier nouveau). Avec l'intégration à la main le nom du fichier est écrit dans le `.desktop` : après la mise à jour répète les commandes ci-dessus.

**À savoir.** Discussions, paramètres et appareils associés sont dans `~/.config/olladesk`, le même dossier que le `.deb` et le paquet AUR : en passant à l'AppImage on retrouve tout, mais ne pas ouvrir deux OllaDesk en même temps. La clé API passe par le trousseau via Secret Service (KWallet sur Plasma, GNOME Keyring ailleurs). Seulement x86_64 : pas de build pour ARM.

## Flatpak (jusqu'à la 0.5.2)

Les releases jusqu'à la 0.5.2 incluaient un bundle Flatpak
(`OllaDesk-<version>.flatpak`). Depuis la 0.6 il n'est plus construit et
OllaDesk n'ira pas sur Flathub : utilisez l'AppImage, le `.deb`, le `.rpm` ou le paquet AUR.

Si vous aviez installé le bundle, conversations et réglages sont dans
`~/.var/app/io.github.gradia64.OllaDesk/config/olladesk`. Pour les garder,
installez d'abord un autre paquet, lancez-le une fois et fermez-le, puis copiez
le dossier par-dessus le nouveau (si `~/.config/olladesk` contient déjà ses
propres conversations, sauvegardez-le d'abord ailleurs) et supprimez le Flatpak :

```bash
flatpak kill io.github.gradia64.OllaDesk 2>/dev/null
mkdir -p ~/.config
cp -a ~/.var/app/io.github.gradia64.OllaDesk/config/olladesk ~/.config/
flatpak uninstall --user io.github.gradia64.OllaDesk
```

Les téléphones appairés suivent le dossier, et la clé API est déjà dans le
trousseau du système. Les images collées dans les anciennes conversations se
lisent encore depuis le dossier du Flatpak : `flatpak uninstall` le laisse en
place, ne le supprimez pas.

## Installation sur Fedora et openSUSE

Téléchargez `olladesk-<version>-1.noarch.rpm` depuis la dernière
[release sur GitHub](https://github.com/gradia64/OllaDesk/releases/latest)
et installez-le : les dépendances (Python 3.10+, PySide6 et le plugin SVG de
Qt) viennent des dépôts de la distribution. Un seul paquet pour Fedora,
openSUSE Tumbleweed et Leap 16 ; Leap 15.6 est trop ancienne (Python 3.6).

```bash
sudo dnf install ./olladesk-*-1.noarch.rpm                           # Fedora
sudo zypper install --allow-unsigned-rpm ./olladesk-*-1.noarch.rpm    # openSUSE
```

Le paquet ne contient pas de signature, c'est pourquoi zypper demande
`--allow-unsigned-rpm` : vérifiez le fichier `.sig` comme expliqué plus bas
dans la section sur Debian. Il installe les mêmes fichiers que le `.deb` ;
pour le désinstaller, `sudo dnf remove olladesk` ou `sudo zypper remove olladesk`.

Pour construire et essayer le paquet (git et docker nécessaires) :

```bash
scripts/build-rpm.sh        # produit dist/olladesk-<version>-1.noarch.rpm
scripts/test-rpm.sh         # l'installe et le lance sur Fedora et openSUSE
```

## Installation sur Debian

### Depuis le paquet .deb (recommandée)

Télécharge `olladesk_<version>_all.deb` depuis la dernière [release sur GitHub](https://github.com/gradia64/OllaDesk/releases/latest) et installe-le : apt résout tout seul les dépendances (Python 3.10+ et les modules PySide6 de Qt core/gui/widgets/network) :

```bash
sudo apt install ./olladesk_*_all.deb
```

Le paquet installe le lanceur `/usr/bin/olladesk`, l'entrée « OllaDesk » dans le menu applications avec l'icône correspondante, la manpage et le changelog ; la désinstallation est `sudo apt remove olladesk`.

### Vérification des signatures

Depuis la 0.2.3 chaque fichier de la release a une signature GPG détachée (`.sig`) faite avec la clé de release du projet, publiée comme `olladesk-release-key.asc` dans la release et dans `packaging/` dans le dépôt. Depuis la 0.2.5 deux sous-clés de la même clé signent, avec des rôles séparés : l'une les tags git (seulement le maintainer), l'autre les pièces jointes (la CI). L'empreinte à contrôler reste celle de la clé primaire :

```
gradia (OllaDesk release signing) <gradia@disroot.org>
ed25519  5B16 6C1B 4AD7 428C 74A0  7D5B A337 0987 A057 6694
```

Après l'import contrôle que l'empreinte affichée par gpg coïncide, puis :

```bash
gpg --import olladesk-release-key.asc
gpg --verify olladesk_0.3.4_all.deb.sig olladesk_0.3.4_all.deb
# ou tout d'un coup :
gpg --verify SHA256SUMS.sig SHA256SUMS && sha256sum -c --ignore-missing SHA256SUMS
```

Pour construire le paquet depuis les sources (il faut `dpkg-deb`, présent sur toute Debian) :

```bash
scripts/build-deb.sh        # produit dist/olladesk_<version>_all.deb
```

### Depuis les sources

Avec les paquets de Debian :

```bash
sudo apt install python3-pyside6 qt6-svg-plugins
```

ou via pip (environnement virtuel) :

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

puis lance depuis le dossier du projet :

```bash
python3 main.py
# ou
python3 -m olladesk
```

### Comme paquet Python (pipx/pip)

```bash
pipx install .            # ou : pip install --user .
olladesk                  # entry point créé par pyproject.toml
```

Dans le `.desktop` tu peux alors utiliser `Exec=olladesk` à la place du chemin absolu.

### Intégration avec KDE Plasma (menu applications)

```bash
cp io.github.gradia64.OllaDesk.desktop ~/.local/share/applications/
install -Dm644 olladesk/assets/olladesk.svg \
    ~/.local/share/icons/hicolor/scalable/apps/io.github.gradia64.OllaDesk.svg
update-desktop-database ~/.local/share/applications
```

Le `.desktop` utilise `Exec=olladesk` (le point d'entrée installé avec `pipx`/`pip`) et `Icon=io.github.gradia64.OllaDesk` (l'icône copiée ci-dessus dans le thème `hicolor`). Si tu lances l'app depuis les sources sans l'installer, remplace `Exec=` par `python3 /chemin/vers/OllaDesk/main.py`.

Jusqu'à la 0.3.3 les fichiers s'appelaient `olladesk.desktop` et `olladesk.svg` : si tu les avais copiés à la main, supprime-les pour ne pas avoir OllaDesk deux fois dans le menu.

## Raccourcis

| Raccourci | Action |
|-----------|--------|
| `Ctrl+N` | Nouvelle conversation |
| `Ctrl+B` | Afficher/masquer la barre latérale |
| `Ctrl+K` | Rechercher dans les conversations |
| `Ctrl+M` | Gestion des modèles (téléchargement/suppression) |
| `Ctrl+T` | Tâches programmées |
| `Ctrl+D` | Companion web (téléphone et tablette) |
| `Ctrl+,` | Ouvrir les paramètres |
| `F1` | Aide : fonctions principales et raccourcis |
| `Entrée` | Envoyer le message (activable) |
| `Ctrl+Entrée` | Envoyer le message (toujours) |
| `Maj+Entrée` | Retour à la ligne |

## Paramètres des modèles

Dans l'onglet « Paramètres des modèles » chaque ligne a une case de personnalisation : **seuls les paramètres cochés** sont inclus dans l'option `options` de la requête à `/api/chat` ; les autres restent aux valeurs par défaut d'Ollama, donc « Rétablir les valeurs par défaut » équivaut à ne plus envoyer aucune personnalisation.

Les profils sont sauvegardés par modèle dans `~/.config/olladesk/model_params.json` et s'appliquent automatiquement au modèle sélectionné dans la discussion.

## Fichiers de configuration

Tout est sauvegardé dans `$XDG_CONFIG_HOME/olladesk` (par défaut `~/.config/olladesk`). S'il existe une configuration de l'ancien nom (`~/.config/ollama-gui`), elle est migrée automatiquement au premier démarrage :

| Chemin | Contenu |
|--------|---------|
| `settings.json` | Paramètres de la GUI (la clé API et le mot de passe de messagerie voyagent dans le trousseau de KDE, si disponible) |
| `model_params.json` | Profils de paramètres par modèle |
| `chats/index.json` | Index des conversations (seulement métadonnées) |
| `olladesk.lock` | Fichier vide qui empêche deux copies d'utiliser le même dossier ; il peut rester là |
| `projects.json` | Projets (id, nom et paramètres) ; le projet auquel appartient une discussion est dans le fichier de la discussion |
| `schedules.json` | Tâches programmées, avec le résultat de la dernière exécution ; les réponses sont dans leurs discussions |
| `chats/<id>.json` | Une conversation par fichier : sauvegarder un message ne réécrit pas l'archive |
| `attachments/` | Images collées depuis le presse-papiers (dossier privé, permissions 700) |

L'ancien `chats.json` monolithique est migré automatiquement au premier démarrage (laissé comme `chats.json.bak`). Les pièces jointes sont référencées par chemin et leur texte est joint au contexte seulement dans le tour où elles sont envoyées.

## Tests

Smoke test offscreen (lance la GUI, discute vraiment avec Ollama, sauvegarde/restaure les paramètres et enregistre des captures dans `/tmp/olladesk_shots`) :

```bash
python3 tests/gui_smoke.py      # fonctionnalités de base
python3 tests/gui_features.py   # pièces jointes, recherche web, modèles, mises à jour
python3 tests/gui_errors.py     # chemins d'erreur (serveur hors ligne)
python3 tests/unit_test.py      # tests unitaires des fonctions pures (hors ligne)
python3 tests/repro_qthread_crash.py  # fermeture de dialogues avec des workers bloqués (hors ligne)
python3 tests/release_tools_test.py   # scripts de release : signature des tags et des pièces jointes (hors ligne)
```

Les scripts `gui_*.py` sont des essais de bout en bout (nécessitent Ollama et, pour la recherche web, le réseau). `pytest` ne collecte que `tests/unit_test.py` ; les autres scripts sans réseau (`release_tools_test.py`, `engine_test.py`, les tests du companion et `sync_test.py`) ont leur runner et s'exécutent avec `python3` (`tests/conftest.py`). La configuration de test vit dans un dossier temporaire nouveau à chaque exécution.

```bash
python3 tests/offline_app_update.py   # contrôle des mises à jour avec un faux GitHub (hors ligne)
python3 tests/engine_test.py          # moteur de chat avec un faux Ollama (hors ligne)
python3 tests/task_runner_test.py     # tâches programmées avec un faux Ollama (hors ligne)
python3 tests/task_report_test.py     # compte rendu des tâches avec un faux Telegram (hors ligne)
python3 tests/companion_test.py       # companion web : serveur, association, lecture (hors ligne)
python3 tests/companion_send_test.py  # companion web : envoi et streaming SSE (hors ligne)
python3 tests/sync_test.py            # synchronisation téléphone-PC en direct (hors ligne)
python3 tests/companion_models_test.py  # companion web : télécharge et supprime des modèles (hors ligne)
```

La CI (`.github/workflows/release.yml`) exécute les tests unitaires et les tests hors ligne à chaque push et pull request ; sur les tags `v*` elle construit tarball, `.deb`, `.rpm`, AppImage et paquet Arch, les signe et publie la release GitHub (AUR, c'est le maintainer qui le publie avec `scripts/aur-release.sh`). L'AppImage se teste avec `packaging/appimage/smoke-test.sh`, qui exécute les tests hors ligne avec son Python. Détails pour qui publie : [packaging/README.md](packaging/README.md).

Pour lire les PDF comme pièces jointes :

```bash
pip install pypdf    # ou : sudo apt install python3-pypdf
```

## Structure du projet

```
main.py                     point d'entrée
olladesk/
  app.py                    démarrage de l'application
  config.py                 persistance (réglages, paramètres, chat) + migration
  theme.py                  thèmes sombre/clair/système (Fusion + QSS)
  md.py                     Markdown → HTML (sous-ensemble Qt rich text)
  i18n.py                   traductions de l'interface (catalogues dans locale/*.po)
  icons.py                  icônes Lucide (SVG dans assets/icons, licence ISC)
  context.py                pièces jointes : texte/PDF/images comme contexte
  office.py                 texte des .docx/.doc/.xlsx/.xls/.odt/.ods
  web_search.py             recherche web (DuckDuckGo/Ollama Cloud/SearXNG) + worker, outils web_search et fetch_page
  servers.py                serveurs auxquels se connecter : liste, choix, modèle par défaut
  updater.py                mises à jour d'Ollama (release GitHub + pkexec)
  app_update.py             mises à jour d'OllaDesk (contrôle et avis seulement)
  ollama_client.py          client API Ollama (stdlib) + worker QThread
  net.py                    requêtes HTTP avec au moins TLS 1.2 (Ollama, recherches, mises à jour)
  single_instance.py        une copie à la fois : un second lancement affiche la fenêtre ouverte
  netinfo.py                adresses du réseau local (pour le companion web)
  engine.py                 moteur de chat : discussions, génération, sauvegarde
  tools.py                  outils pour le modèle : registre, appels, exécution
  file_tools.py             outils de lecture sur les dossiers et fichiers joints à la discussion
  write_tools.py            outils d'écriture : confirmation avec diff, copies pour l'annulation
  command_tools.py          run_command : commandes du shell avec confirmation, Stop et limite de temps
  mail.py                   messagerie IMAP : lecture (EXAMINE, BODY.PEEK) et brouillons (APPEND), Gmail
  mail_jobs.py              travaux sur beaucoup d'e-mails : liste, groupes, décomptes et sommes
  mail_tools.py             outils search_mail, read_mail, read_mail_attachment, list_mail_folders, mark_mail_read et save_mail_draft
  calendar_dav.py           calendrier CalDAV : lecture, création et suppression d'événements (bibliothèque standard seulement)
  autostart.py              démarrage avec la session : fichier dans ~/.config/autostart
  calendar_account.py       comptes de calendrier : modèles prêts, mot de passe dans le trousseau, erreurs expliquées
  calendar_tools.py         outils list_events, add_event et delete_event (chaque ajout et suppression confirmé par l'utilisateur)
  mail_account.py           compte depuis les paramètres, modèles prêts, erreurs expliquées
  document.py               documents (.pdf, .docx, .odt) à partir du Markdown pour write_document
  export.py                 exporter une discussion en .md, .pdf, .docx ou .odt
  schedule.py               horaires des tâches programmées : prochaine exécution, horaires manqués, fichier
  task_checks.py            montants et dates des lignes cherchés dans les textes lus
  task_mails.py             e-mails déjà traités par une tâche
  desktop_notify.py         notifications du bureau, avec le clic
  task_report.py            compte rendu des tâches sur Telegram
  task_runner.py            exécution des tâches programmées
  task_text.py              horaires, prochaine exécution et résultat en toutes lettres
  task_writes.py            ce qu'une tâche peut écrire, et ce qu'elle a écrit
  telegram.py               envoi à Telegram et données masquées avant
  spreadsheet.py            feuilles de calcul (.xlsx, .ods) pour write_spreadsheet, bibliothèque standard seule
  payments.py               paiements PayPal associés à leur facture
  sheet_edit.py             lignes ajoutées et cellules corrigées dans un .xlsx (edit_spreadsheet)
  workers.py                registre des workers QThread actifs et en cours d'arrêt
  companion.py              companion web : serveur HTTP sur le LAN et association
  web/                      page mobile du companion (HTML, CSS, JS, manifest et icônes)
  assets/icons/             icônes Lucide (SVG, licence ISC)
  main_window.py            fenêtre principale, client du moteur de chat
  widgets/
    about.py                page À propos (versions, licence, copie des infos système)
    chat_area.py            zone des messages + saisie (pièces jointes, recherche web)
    mail_account_dialog.py  fenêtre d'un compte de messagerie (formulaire, test)
    project_dialog.py       fenêtre des paramètres d'un projet (dossiers, modèle, instructions)
    access_fields.py        champs communs aux projets et aux tâches (dossiers, modèle, boîte mail)
    task_dialog.py          fenêtres des tâches programmées
    export_dialog.py        fenêtre pour exporter une conversation
    calendar_settings.py    Paramètres → Calendrier : liste des comptes et test de connexion
    message.py              bulles des messages
    sidebar.py              liste des discussions
    model_params.py         définitions et éditeur des paramètres
    steppers.py             champs numériques avec boutons ronds −/+
    model_manager.py        dialogue téléchargement/suppression des modèles
    ollama_update.py        mise à jour d'Ollama (paramètres et indicateur d'état)
    server_settings.py      Paramètres → Général : liste des serveurs et dialogue de l'un d'eux
    telegram_settings.py    Paramètres → Telegram : bot et message d'essai
    settings_dialog.py      fenêtre des réglages (2 onglets + mises à jour)
    companion_dialog.py     fenêtre du companion : service, association, appareils
tests/gui_smoke.py          test automatique offscreen (base)
tests/gui_features.py       test automatique offscreen (fonctions en plus)
tests/gui_errors.py         test des chemins d'erreur (hors ligne)
tests/unit_test.py          tests unitaires des fonctions pures
tests/repro_qthread_crash.py régression : dialogues détruits avec des workers bloqués
tests/offline_app_update.py contrôle des mises à jour d'OllaDesk (faux GitHub)
tests/engine_test.py        moteur de chat (faux Ollama)
tests/task_runner_test.py   tâches programmées (faux Ollama)
tests/task_report_test.py   compte rendu Telegram (faux Telegram)
tests/companion_test.py     companion web (serveur, association, lecture)
tests/companion_send_test.py companion web (envoi, streaming SSE, arrêt)
tests/sync_test.py          synchronisation téléphone-PC en direct
tests/companion_models_test.py companion web (télécharge et supprime des modèles)
tests/fake_ollama.py        faux serveur Ollama pour les tests hors ligne
tests/companion_client.py   client HTTP/SSE pour les tests du companion
tests/release_tools_test.py scripts de release (clés et dépôts temporaires)
io.github.gradia64.OllaDesk.desktop entrée du menu des applications (ID de l'app)
io.github.gradia64.OllaDesk.metainfo.xml métadonnées AppStream (centres de logiciels)
packaging/                  fichiers communs .deb/Arch, spec rpm, modèle PKGBUILD, AppImage, clé de release
scripts/                    build (.deb, .rpm, AppImage, sources, Arch), signature, publication AUR,
                            icônes web, captures (docs/screenshots/, pour AppStream),
                            i18n (mise à jour/contrôle des catalogues gettext)
```

## Licence

Ce projet est distribué sous licence **GNU General Public License v3.0** : voir le fichier [LICENSE](LICENSE).
