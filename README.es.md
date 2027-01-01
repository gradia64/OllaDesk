<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/Lang-English-green?style=for-the-badge" alt="English"></a>
  <a href="README.it.md"><img src="https://img.shields.io/badge/Lang-Italiano-blue?style=for-the-badge" alt="Italiano"></a>
  <a href="README.fr.md"><img src="https://img.shields.io/badge/Lang-Français-blue?style=for-the-badge" alt="Français"></a>
  <a href="README.de.md"><img src="https://img.shields.io/badge/Lang-Deutsch-blue?style=for-the-badge" alt="Deutsch"></a>
</p>

# OllaDesk

**OllaDesk** es una aplicación de escritorio para Linux para chatear con modelos locales mediante [Ollama](https://ollama.com) y gestionarlos. Está escrita en Python con **Qt / PySide6** y se desarrolla en Debian sid con KDE Plasma.

Licencia: **GPL-3.0** · Python 3.10+ · PySide6 6.6+

<p align="center">
  <img src="docs/screenshots/chat.png" alt="OllaDesk: chat" width="45%" />
  <img src="docs/screenshots/web-search.png" alt="Búsqueda web" width="45%" />
</p>
<p align="center">
  <img src="docs/screenshots/models.png" alt="Gestión de modelos" width="46%" />
  <img src="docs/screenshots/settings.png" alt="Ajustes" width="44%" />
</p>
<p align="center">
  <img src="docs/screenshots/think-menu.png" alt="Menú del razonamiento: niveles del modelo" width="45%" />
</p>
<p align="center">
  <img src="docs/screenshots/tools.png" alt="Herramientas: confirmación de un cambio en un archivo" width="45%" />
  <img src="docs/screenshots/tools-menu.png" alt="Menú de herramientas: niveles de acceso" width="45%" />
</p>
<p align="center">
  <img src="docs/screenshots/mail.png" alt="Correo: el modelo busca y lee el correo" width="45%" />
  <img src="docs/screenshots/mail-draft.png" alt="Correo: confirmación de un borrador de respuesta" width="45%" />
</p>
<p align="center">
  <img src="docs/screenshots/mail-settings.png" alt="Correo: varias cuentas, una predeterminada" width="44%" />
  <img src="docs/screenshots/command.png" alt="Herramientas: confirmación de un comando" width="45%" />
</p>
<p align="center">
  <img src="docs/screenshots/calendar.png" alt="Calendario: confirmación de un evento sacado de un correo" width="45%" />
  <img src="docs/screenshots/calendar-settings.png" alt="Calendario: varias cuentas, una predeterminada" width="44%" />
</p>
<p align="center">
  <img src="docs/screenshots/projects.png" alt="Proyectos: chat nuevo con la carpeta, el modelo y las herramientas del proyecto" width="50%" />
  <img src="docs/screenshots/project-settings.png" alt="Ajustes del proyecto: carpetas, herramientas, modelo, buzón e instrucciones" width="39%" />
</p>
<p align="center">
  <img src="docs/screenshots/tasks.png" alt="Tareas programadas: horario, próxima ejecución y último resultado" width="50%" />
  <img src="docs/screenshots/task-edit.png" alt="Una tarea: petición, horario, período y permisos" width="39%" />
</p>
<p align="center">
  <img src="docs/screenshots/phone.png" alt="Companion web en el teléfono" width="30%" />
  <img src="docs/screenshots/phone-tools.png" alt="Teléfono: cambio a la espera de confirmación en el PC" width="30%" />
</p>

## Funcionalidades

- **Chat estilo ChatGPT**: burbujas usuario/asistente, respuesta en *streaming* token a token, botón para interrumpir la generación, estadísticas (token, tok/s, duración), renderizado Markdown (bloques de código, listas, negritas, enlaces…). Cada bloque de código tiene una línea con su lenguaje y «Copiar»; el botón de copia del mensaje aparece al pasar el ratón. La columna de mensajes tiene ancho máximo fijo y permanece centrada incluso cuando la barra lateral está oculta (Ctrl+B): el contenido no se estira a toda la ventana. Mientras el modelo responde, la vista se queda donde la dejas (se puede subir con la rueda) y vuelve a seguir la respuesta cuando bajas de nuevo al final; lo mismo vale en la companion web.
- **Interfaz multilingüe**: italiano, inglés, francés, alemán y español, también en la companion web. Sigue el idioma del sistema (los idiomas aún no traducidos usan el inglés) o se elige en Ajustes → General → «Idioma»; se aplica tras reiniciar. Los catálogos están en `olladesk/locale/*.po` y se actualizan con `python3 scripts/i18n.py update`.
- **Iconos**: iconos de línea Lucide que siguen el color del tema.
- **Historial de conversaciones** en la barra lateral (con la versión de OllaDesk en el encabezado): nuevo chat (también con «＋» en la barra superior, visible con la barra lateral cerrada), selección, renombrar (clic derecho) y eliminación; persistencia en disco; lista agrupada por fecha (Hoy, Ayer, Últimos 7 días, Últimos 30 días, Más antiguas) y campo de búsqueda (Ctrl+K) en los títulos, sin distinguir mayúsculas ni acentos, también en el archivo. Los títulos largos en la barra lateral se acortan con «…» al ancho real de la columna.
- **Proyectos**: las conversaciones sobre el mismo tema van en una carpeta arriba en la barra lateral, encima de las demás. Se crea con 📁+ junto a «Nuevo chat» o desde un chat (clic derecho → «Mover a un proyecto»), se abre un chat nuevo dentro con el + junto al nombre, y se renombra o se elimina con el clic derecho: eliminar un proyecto no elimina sus chats, que vuelven a la lista. La búsqueda encuentra también los chats de los proyectos y muestra en cuál están. Con clic derecho → «Ajustes del proyecto…» (o, desde uno de sus chats, «Usar sus ajustes para el proyecto…») se eligen carpetas y archivos, nivel de las herramientas hasta «Escribir archivos», modelo, buzón y calendario con los que empiezan los chats nuevos, ya listos en la entrada y modificables antes de enviar; los que ya existen conservan los suyos. Las instrucciones escritas allí valen en todos los chats del proyecto. La búsqueda web nunca está incluida. Los chats de un proyecto no se leen entre sí, y mover uno no cambia sus permisos ni sus carpetas. En el teléfono los proyectos están arriba en la lista: ＋ dentro de un proyecto crea allí el chat con los mismos ajustes, visibles antes de escribir; lo demás se hace en el PC.
- **Archivo de conversaciones** (clic derecho → «Archivar»): la chat sale de la lista sin eliminarse y se encuentra con «🗄 N» junto al campo de búsqueda, arriba en la barra lateral, desde donde se abre o se restaura. Escribir un nuevo mensaje en una chat archivada la devuelve a la lista. Opcional el archivado automático al iniciar las chats sin mensajes desde cierto número de días (Ajustes → General, desactivado por defecto).
- **Exportar una conversación** (clic derecho → «Exportar…», también desde el archivo): un archivo Markdown, PDF, Word (`.docx`) u OpenDocument (`.odt`) con el título, las fechas, las preguntas, las respuestas y las fuentes web, guardado donde quieras. El razonamiento y las herramientas usadas solo entran si lo eliges, porque pueden contener textos de correos y archivos; de los adjuntos y las imágenes queda el nombre. Todo se hace en el PC, sin pasar por un modelo.
- **Tareas programadas** («Tareas» en la barra lateral, Ctrl+T): una petición que se inicia sola una vez, cada día, ciertos días de la semana o del mes, o cada varias horas, con el modelo, las carpetas, el buzón, el calendario y la búsqueda web elegidos para ella.
  - Solo lee, salvo que le permitas escribir en las carpetas elegidas: entonces crea y cambia archivos sin preguntar, hace una copia de cada archivo antes de cambiarlo, se detiene si desaparecerían filas y enumera en el chat lo que ha escrito.
  - En las hojas busca los importes y las fechas de las filas nuevas en los correos y archivos leídos: si no están, deja la celda vacía y señala la fila. Un pago de PayPal cuya factura está en la hoja va a las notas de esa fila y no se convierte en otro gasto; los casos dudosos se quedan, marcados para revisar. Un importe en otra moneda se queda como está, sin conversión, y al final del chat hay un total por cada moneda (euros, dólares, libras y francos suizos): cuentan las filas con una fecha, una columna con fórmulas no se suma. Si los pasos o el contexto se agotan antes de terminar el trabajo, el resultado dice «terminada a medias» y la ejecución siguiente sigue con los correos que faltan.
  - Los correos con los adjuntos guardados y la fila en la hoja se omiten en las ejecuciones siguientes, hasta que elijas empezar de cero.
  - Con permisos aparte, desactivados al principio, también puede mover y renombrar archivos, preparar borradores de respuesta (nunca enviados, uno por correo) y añadir eventos al calendario (nunca repetidos); no elimina nada.
  - Si eliges un periodo (mes anterior, últimos días, desde la última ejecución correcta), OllaDesk calcula las fechas y las búsquedas en el correo no salen de ellas.
  - Las respuestas se reúnen en su propio chat. OllaDesk debe estar abierto, aunque sea solo en la bandeja; un horario perdido se recupera una sola vez. Al terminar, una notificación dice cómo ha ido, sin la respuesta del modelo, y al hacer clic se abre el chat.
  - Si lo eliges, un bot de Telegram tuyo envía también un breve informe escrito por el modelo: importes, correos, IBAN, números largos, enlaces y nombres de archivo se tapan antes del envío, los nombres de personas y empresas no, y OllaDesk no recibe nada de Telegram.
  - Si falta el modelo o el buzón no se inicia, y la lista dice por qué.
- **Adjuntos como contexto** (📎 en el input): archivos de texto y código (insertados en el mensaje), PDF (requiere el paquete opcional `pypdf`), documentos Word, Excel y OpenDocument (`.docx`, `.doc`, `.xlsx`, `.xls`, `.odt`, `.ods`: el texto, y las hojas de cálculo fila por fila, sin dependencias adicionales) e imágenes (enviadas en base64 a los modelos de visión: llava, llama3.2-vision, gemma3…). Los adjuntos aparecen como chips sobre el input y en la burbuja del mensaje.
- **Carpeta como contexto** (📎 → «Carpeta…», o arrastrándola al input): un solo adjunto «📁 nombre/» con los archivos de texto, código, PDF y documentos que contiene, cada uno con la ruta relativa. Los módulos JavaScript (`.mjs`, `.cjs`) y otros tipos comunes (`.vue`, `.svelte`, `.swift`, `.dart`, `.cs`, `.proto`, `.tf`, `.nix`, `.lock`…) más archivos como `COPYING`, `CHANGELOG` y `PKGBUILD` se incluyen; los archivos que quedan fuera porque su tipo no está soportado se listan en el aviso. Quedan fuera los archivos y carpetas ocultos, dependencias y caché (`node_modules`, `__pycache__`, `venv`, `build`, `dist`…), lo que excluye el `.gitignore` en la raíz de la carpeta (con `*`, `**` y las barras como git, pero sin negaciones ni `.gitignore` internos), los probables archivos de credenciales (`*.env`, `credentials.*`, `secrets.*`, `token.*`, `*.pem`, `*.key`, `id_rsa*`…, que se pueden adjuntar uno por uno), las imágenes, los archivos especiales (pipes, sockets) y los enlaces simbólicos que salen de la carpeta. Límites: 200 archivos, 10 PDF, 30.000 caracteres por archivo y 200.000 en total, 5000 entradas examinadas (archivos y carpetas), 2 segundos entre visita y lectura (primero los archivos de texto, luego los documentos y por último los PDF). Un aviso resume lo que quedó fuera, y el modelo recibe la misma lista. La carpeta se lee en el momento del envío: en la conversación queda solo la ruta. Con las Herramientas (🔧) activadas y un modelo que las admita, el contenido de la carpeta no se envía: el modelo recibe solo la lista de archivos legibles y abre con las herramientas los que necesita, así una carpeta grande no llena el contexto.
- **Razonamiento (thinking)**: con los modelos que lo soportan (qwen3, deepseek-r1…) el botón 🧠 del input activa o desactiva el razonamiento y el pensamiento del modelo aparece en la burbuja en un bloque «💭 Razonamiento» en streaming, plegable al llegar la respuesta y guardado en la conversación. Mientras el modelo piensa no se ven solo los puntos: la burbuja muestra «está pensando…» y luego el texto del razonamiento. Si el modelo declara varios niveles, la flecha junto a 🧠 permite elegir uno, que queda guardado para ese modelo: los niveles bajos suelen responder antes. Algunos modelos no pueden dejar de razonar: con el razonamiento apagado, junto a 🧠 aparece «mín» y el modelo usa su nivel más bajo.
- **Herramientas (🔧, desactivadas por defecto)**: con los modelos que saben llamar herramientas (insignia 🔧 junto al selector), el menú 🔧 de la entrada elige, para cada conversación, qué puede hacer el modelo por sí solo, mientras responde, con las carpetas y archivos adjuntos: con «Solo lectura», listar una carpeta, leer un archivo en bloques de 400 líneas (también PDF y documentos), buscar un texto en los archivos de texto y código; con «Escribir archivos», también crear archivos de texto y carpetas, modificar un archivo (entero o un trozo de texto exacto) y mover o renombrar archivos y carpetas. Cada cambio espera tu confirmación: la burbuja muestra el diff con *Aplicar*, *Rechazar* y *Permitir durante el resto de la respuesta*, y la respuesta queda en pausa hasta que eliges (Stop o el cierre de la app cuentan como rechazo); el teléfono muestra la solicitud, pero solo se confirma desde el PC, un cambio idéntico a uno rechazado no se vuelve a proponer y, tras tres rechazos sobre el mismo archivo, el modelo ya no puede proponer cambios en ese archivo en la misma respuesta. Si el archivo cambia mientras decides, el cambio no se aplica; la tarjeta avisa cuando el diff está cortado, cuando hay líneas muy largas (de las líneas cambiadas muestra la parte alrededor del cambio) y cuando hay caracteres invisibles o de control (mostrados como ⟦U+…⟧). Escritura atómica, solo archivos de texto de hasta 512 KB (reescribiendo un archivo entero, unos 200 KB cada vez); las hojas de cálculo (.xlsx, .ods) las construye OllaDesk a partir de las hojas y filas que pasa el modelo (texto, números y fórmulas como `=SUM(B2:B9)`, primera fila en negrita): la confirmación muestra las hojas en columnas y las fórmulas las calcula el programa que abre el archivo; para añadir filas a un .xlsx que ya existe o corregir sus celdas, el modelo indica solo lo que cambia (`edit_spreadsheet`): el resto de la hoja queda como está, en una hoja agrupada por proveedor una fila nueva va junto a las demás del mismo, y si no al final, una con el mismo importe y fecha que otra ya presente se señala y no se añade, salvo que el modelo repita la petición, el nombre de una carpeta que no existe se señala al modelo junto con las carpetas que hay, y un archivo abierto en LibreOffice no se toca; los documentos (.pdf, .docx, .odt) se construyen igual a partir del Markdown que escribe el modelo (títulos, listas, tablas, negrita, enlaces; sin imágenes), y la confirmación muestra ese Markdown; antes de sustituir una hoja de cálculo o un documento que ya existe, OllaDesk guarda una copia con fecha y hora en la subcarpeta «Copias de seguridad» junto al archivo, aunque el archivo esté adjunto solo: conserva las 10 últimas (las más antiguas van a la papelera), el modelo no las ve ni las toca y, si la copia falla, el archivo se queda como estaba; los demás archivos binarios (imágenes, archivos comprimidos, presentaciones) se rechazan; si el modelo dice que ha creado un archivo o ejecutado código sin haberlo hecho, un aviso ⚠ bajo la respuesta indica que no se ha creado ni ejecutado nada; un archivo adjunto solo se puede modificar, pero no se crea nada a su lado. «Acceso completo» permite además enviar archivos y carpetas a la papelera del sistema (nunca se borran definitivamente). Mover, renombrar y enviar a la papelera piden siempre confirmación, una por una, incluso después de «Permitir durante el resto de la respuesta», y una carpeta con archivos ocultos, excluidos, enlaces o archivos especiales dentro no se mueve ni se elimina. El modelo también puede ejecutar comandos de la shell en una carpeta adjunta (`run_command`): cada comando pide siempre confirmación, y la tarjeta muestra el comando exacto, la carpeta y el aviso de que lo que hace no se deshace con «Deshacer los cambios». El comando se ejecuta con tus permisos, sin entrada de teclado, y se detiene a los 120 segundos o con Stop, junto con los procesos que inició. Su salida se ve en el bloque 🔧 a medida que llega, y «Deshacer los cambios» avisa de que los comandos ejecutados no se incluyen. Bajo la respuesta, «↶ Deshacer los cambios» deja los archivos como estaban (también tras un reinicio o si cierras la app durante la respuesta; avisa si mientras tanto un archivo ha cambiado; con varias respuestas sobre los mismos archivos se deshace desde la más reciente). Las copias para deshacer quedan en la carpeta de configuración hasta que deshaces o eliminas la conversación, y el bloque «🔧 Herramientas usadas» indica para cada cambio si fue rechazado o deshecho. La llave inglesa es gris, azul o ámbar según el nivel. Siempre y solo lo que se ha adjuntado, con las mismas exclusiones que la carpeta como contexto, también para escribir (ocultos, dependencias, `.gitignore`, credenciales, enlaces que salen de la carpeta, la carpeta de OllaDesk incluso dentro de una carpeta compartida); sin git, y comandos de shell solo con «Acceso completo». Lo que adjuntas queda compartido durante toda la conversación: la fila «Compartidos en esta conversación» encima de la entrada lo enumera, con ✕ para dejar de compartir un elemento (adjuntarlo de nuevo lo comparte de nuevo), y en cada mensaje el modelo sabe qué está compartido y que debe buscar allí antes de responder de memoria o buscar en la web. Con 🔧 apagadas la fila aparece atenuada; en el teléfono es de solo lectura. Con la búsqueda web (🌐) activada, el modelo también busca en la web cuando lo necesita, con el proveedor de los ajustes y una consulta que escribe él mismo, en lugar de la búsqueda automática antes de la respuesta, y puede abrir una de las páginas encontradas para leer su texto (solo páginas salidas de sus búsquedas, nunca direcciones de la red local); si la búsqueda falla dos veces seguidas se quitan las herramientas web y el modelo responde sin ellas; con la búsqueda el modelo recibe también la fecha de hoy, para no buscar noticias del año equivocado; con 🌐 desactivada no se conecta a la red. Como máximo 8 rondas de herramientas por respuesta (12 con la escritura): el modelo sabe cuántas le quedan (tras la última se le pide que responda, y un aviso ℹ indica qué herramientas usó y cuántas veces), y una lectura idéntica a una anterior no se repite. En «Solo lectura» también sabe que los archivos compartidos no se modifican, así que no dice haberlos modificado; con la escritura sabe que cada cambio debe confirmarse y que no debe anunciar uno que la herramienta no haya confirmado. Las llamadas aparecen en la burbuja en un bloque «🔧 Herramientas usadas» plegable, con los argumentos y el inicio del resultado (durante la respuesta muestra la herramienta en curso), y las fuentes de las búsquedas van a «🌐 Fuentes» (las 3 primeras de cada búsqueda, como máximo 10). El texto de archivos y páginas llega al modelo como datos que usar, no como instrucciones, y una búsqueda que repite un trozo de un archivo leído se rechaza; aun así queda un riesgo: un archivo o una página con instrucciones ocultas puede llevar al modelo a poner en la consulta, resumido o reformulado, lo que ha leído, y la consulta va al servicio de búsqueda. Con archivos confidenciales compartidos deja 🌐 apagada. La elección vale para la conversación y el teléfono la respeta; el companion muestra las llamadas, sin poder controlarlas.
- **Correo (✉, desactivado por defecto)**: en Configuración → Correo se añaden una o varias cuentas (plantillas para Gmail, Disroot y Proton Mail Bridge, u otro servidor IMAP) con «Probar la conexión» y se elige la predeterminada, la que usan las conversaciones con ✉ (con varias cuentas, la flecha junto a ✉ elige otro buzón para una conversación; una conversación se queda en el buzón que usó la primera vez, aunque luego cambies la cuenta predeterminada); la contraseña va solo al llavero del sistema, nunca a `settings.json` (Gmail pide una contraseña de aplicación). Con un modelo que usa herramientas aparece ✉ junto a 🌐: activado, vale para la conversación y el modelo puede buscar correos (en Gmail con su sintaxis de búsqueda, en todo el correo; hasta 50 por búsqueda, con los nombres de los adjuntos), leer uno, leer el texto de los adjuntos PDF, documentos (docx, odt, xlsx, ods) y archivos de texto (no imágenes ni escaneos, hasta 10 MB) y listar las carpetas. Solo lectura, con dos excepciones: OllaDesk abre las carpetas en solo lectura y lee los mensajes sin marcarlos como leídos; no envía, no mueve y no borra. Si pides leer un correo concreto (o marcarlo como leído), el modelo puede marcarlo como leído, pero solo tras tu confirmación en la tarjeta «Aplicar / Rechazar», un correo cada vez. Si pides escribir o responder un correo, el modelo guarda un borrador en la carpeta Borradores del buzón, tras tu confirmación en la tarjeta «Guardar el borrador / Rechazar», que muestra buzón, destinatarios, asunto y todo el texto; una respuesta se une a la conversación y cita abajo el correo original, y la tarjeta señala en ámbar los destinatarios que no aparecen en el correo al que respondes o, en un correo nuevo, los que no has escrito tú y que no son remitentes ni destinatarios de los correos vistos. El borrador no se envía: lo envías tú desde tu programa de correo, si quieres. No depende del nivel de las 🔧: con las 🔧 apagadas el modelo tiene el correo pero no los archivos. Con una carpeta adjunta y las 🔧 en «Escribir archivos» o «Acceso completo», el modelo también puede guardar los adjuntos originales en la carpeta (`save_mail_attachment`): PDF, imágenes, documentos, texto, CSV, ICS, XML y los P7M de las facturas electrónicas italianas, hasta 10 MB cada uno y 50 por respuesta. La tarjeta «Guardar el adjunto / Rechazar» muestra nombre, tamaño, remitente, asunto, fecha y ruta; «Permitir para los demás adjuntos» vale solo para los adjuntos de esa respuesta, mientras que los cambios en los archivos siguen pidiendo confirmación. Un archivo existente nunca se sobrescribe y uno idéntico no se vuelve a guardar, aunque esté en otra subcarpeta de la carpeta compartida: OllaDesk le dice al modelo dónde está, y guarda una segunda copia solo si el modelo repite la petición; si en cambio se ha pedido una subcarpeta concreta, la tarjeta avisa de que la copia ya existe y decides tú (en una carpeta con más de 20.000 archivos la búsqueda se detiene ahí, y OllaDesk lo dice); «Deshacer los cambios» quita los archivos guardados. Si pides los recibos, un correo sin adjuntos se guarda en PDF con remitente, fecha, asunto y texto original: OllaDesk toma el texto del buzón y el modelo no lo reescribe, no se descarga nada de la red, así que faltan las imágenes, y no es un documento fiscal. Los programas, scripts, archivos comprimidos, HTML y documentos con macros se rechazan. El texto de los correos llega al modelo como datos no fiables, con la instrucción de no seguir nunca lo que dicen, y una búsqueda web que repite un trozo se rechaza. Si el servidor de Ollama está en otro ordenador, un aviso ⚠ en la página Correo y en el chat indica que el texto de los correos leídos viaja hasta allí. Para las peticiones sobre muchos correos («Guarda los PDF de todas las facturas de 2026») el modelo inicia un trabajo (`start_mail_job`): OllaDesk lleva la lista, hasta 100 correos, y se los pasa en grupos de 8, para que el contexto no se llene. El trabajo pasa solo de un grupo al siguiente, siempre con tu confirmación para los archivos. Durante el trabajo la respuesta muestra por dónde va («Grupo 2 de 5 · correos tratados: 14 de 48»). Al final OllaDesk escribe bajo la respuesta su propio informe, que no depende del texto del modelo: correos encontrados, hechos, omitidos y fallidos, archivos nuevos y ya presentes (con las carpetas donde están), adjuntos dejados fuera, suma de los importes leídos, documentos encontrados que no tienen una fila en la hoja escrita durante el trabajo y la lista de correos por revisar con el motivo. También aparece en el teléfono y se queda en el chat. Si detienes el trabajo, cierras OllaDesk o hay un error, la lista se queda en el chat: escribe «continúa» y el modelo sigue con los correos que faltan. Aun así, el modelo puede juzgar mal un correo: con las facturas conviene revisar los omitidos. Como máximo 12 llamadas al correo y 50 adjuntos guardados por respuesta, o por grupo durante un trabajo. En el teléfono «✉ Correo» aparece entre los elementos compartidos, solo para ver; con varias cuentas muestra el nombre del buzón que usa la conversación.
- **Calendario (📅, desactivado por defecto)**: en Ajustes → Calendario se añaden una o varias cuentas CalDAV (plantillas para Nextcloud, Disroot, Fastmail y Radicale, u otro servidor) con «Probar la conexión» y se elige la predeterminada; la contraseña va solo al llavero del sistema, nunca a `settings.json`, y vale solo para ese servidor y ese usuario. Con un modelo que usa herramientas aparece 📅 junto a ✉: activado, vale para la conversación y el modelo puede leer las citas de un período, en todas las cuentas, incluidos los eventos que se repiten. De cada evento ve también el recordatorio, si lo hay. Si pides anotar una cita o un vencimiento, el modelo prepara un evento y lo añade solo después de que lo confirmes en la tarjeta «Añadir al calendario / Rechazar», de uno en uno: la tarjeta muestra cuenta, calendario, día, hora, zona horaria, lugar, recordatorio y nota, y avisa si la fecha ya ha pasado. También avisa cuando en uno de tus calendarios ya hay un evento con el mismo título y el mismo inicio; tú decides si añadirlo de todos modos. Un vencimiento se convierte en un evento de todo el día, normalmente con un recordatorio a las 9: la tarjeta dice si lo hay y cuándo. Con ✉ y 📅 activados a la vez, el modelo puede proponerte anotar un vencimiento o una cita que haya encontrado en un correo: en la nota del evento OllaDesk escribe el asunto, el remitente y la fecha del correo del que viene. Los eventos nuevos van a la cuenta predeterminada, si no nombras otro calendario. Si pides eliminar un evento, la tarjeta «Eliminar el evento / Rechazar» lo muestra con su recordatorio (una nota muy larga se abrevia) y sin tu confirmación no pasa nada; OllaDesk no puede deshacer la eliminación. Los eventos que se repiten y los que tienen invitados solo se eliminan desde el programa de calendario. OllaDesk no modifica los eventos que ya existen y no invita a nadie. El texto de los eventos llega al modelo como datos no fiables y una búsqueda web que repite un trozo se rechaza. Si el servidor Ollama está en otro ordenador, un aviso ⚠ dice que las citas leídas viajan hasta allí. En el teléfono, «📅 Calendario» aparece entre los elementos compartidos, solo para ver. Los calendarios de iCloud no funcionan: Apple los tiene en otro servidor, al que OllaDesk no envía la contraseña.
- **Companion web** (entrada «📱 Companion» de la barra lateral, `Ctrl+D`; desactivado por defecto): una página para smartphone y tablet en la red local, con las mismas conversaciones del PC. Desde el teléfono se leen las chats, se abre una nueva o se continúa una existente: se elige el modelo, se enciende o apaga el razonamiento (🧠), se elige su nivel (el mismo que en el PC) cuando el modelo tiene varios, se enciende o apaga la búsqueda web (🌐, con el proveedor elegido en el PC; en cada apertura de la página vuelve a estar apagada y, mientras está encendida, la barra de escritura lo recuerda) y la respuesta llega en streaming, con el botón ■ para interrumpirla. El PC genera una respuesta a la vez: si ya está respondiendo, el teléfono lo indica y espera. PC y teléfono permanecen sincronizados en vivo: un mensaje escrito desde un lado aparece en el otro, la lista de chats del teléfono se actualiza sola y un punto indica la conversación que está respondiendo. Durante una respuesta el PC queda libre para abrir otras conversaciones: la respuesta continúa en segundo plano y se recupera reabriendo su chat.
  - **Desde el teléfono:** adjuntos con 📎 (foto de la cámara o de la galería, archivos de texto, PDF y documentos de Office, hasta 20 MB cada uno): las fotos se reducen en el teléfono antes de la carga y el PC las pasa a los modelos que leen imágenes. Desde el menú «⋯» de una chat se renombra, se archiva (o restaura) o se elimina la conversación, también desde el PC; las archivadas están en un recuadro cerrado al final de la lista; el botón ⧉ debajo de cada mensaje copia su texto. Con 🧩 se descargan (con progreso y «Cancelar») y eliminan los modelos: la descarga ocurre en el PC. El resto de la configuración queda solo en el PC.
  - **Ventana «Companion»:** reúne todo en un lugar: activación y puerto, estado y dirección (con «Copiar dirección»), emparejamiento y dispositivos. Cuando está activa, también el botón 📱 de la barra superior abre la misma ventana.
  - **Emparejamiento:** en la ventana aparecen la dirección, un código de 6 dígitos válido 2 minutos y una sola vez y, si está instalado `python3-qrcode` (`python-qrcode` en Arch), un código QR para escanear. El teléfono recibe una cookie de sesión; «Revocar dispositivos» los desconecta todos (se recuerdan como máximo 20).
  - **En la pantalla de inicio:** desde el menú del navegador «Añadir a pantalla de inicio» la página se convierte en un icono con el logo de OllaDesk. En iPhone y iPad se abre a pantalla completa, sin barra de direcciones, pero tiene cookies separadas de Safari: el emparejamiento se repite la primera vez que se abre desde el icono. En Android Chrome crea un acceso directo (la app instalable de verdad requiere HTTPS, pospuesto a una versión posterior).
  - **Firewall:** el PC debe aceptar el puerto (predeterminado 8765) **solo desde la red local**, ej. firewalld: `sudo firewall-cmd --permanent --add-rich-rule='rule family=ipv4 source address=192.168.1.0/24 port port=8765 protocol=tcp accept'` y `sudo firewall-cmd --reload`; análogo con `ufw allow from 192.168.1.0/24 to any port 8765 proto tcp`. Sustituye `192.168.1.0/24` por la subred de tu LAN (la ves con `ip -4 addr`).
  - **Límite conocido:** el enlace es HTTP en claro, así que quien esté en la misma Wi-Fi puede interceptar la cookie. Está bien en una red doméstica protegida (WPA2/WPA3); no abras el puerto en el router. Sin recursos externos: la página funciona también sin internet.
- **Cliente Ollama de terceros** (apps para smartphone que hablan con la API de Ollama): el uso compartido de la API de las versiones 0.2.x se eliminó en la 0.3, porque la API de Ollama no tiene autenticación y la companion web sí. Al actualizar desde una 0.2.x con el compartido activo, desde la 0.3.6 el campo «Servidor Ollama» que apuntaba a su puerto vuelve solo a `http://localhost:11434`. Quien quiera exponer Ollama en red lo configura en el servicio del sistema, **bajo su propia responsabilidad**: `sudo systemctl edit ollama`, luego en la sección `[Service]` la línea `Environment="OLLAMA_HOST=0.0.0.0"` y `sudo systemctl restart ollama` (con la misma regla del firewall para el puerto 11434). Quien alcance el puerto puede usar los modelos y la GPU: para el acceso desde fuera de casa mejor una VPN (ej. Tailscale) o un túnel SSH.
- **Icono en la bandeja**: la ventana se reduce al área de notificación y se restaura con un clic en el icono (menú: Mostrar/ocultar, Salir); opcionalmente el cierre (X) reduce en la bandeja en lugar de salir, así la companion web y las generaciones en curso permanecen activas. Al iniciar OllaDesk por segunda vez aparece la ventana que ya está abierta. En Ajustes → General se puede hacer que OllaDesk se inicie al entrar en la sesión, reducido en la bandeja: al principio está desactivado y crea un archivo en `~/.config/autostart`.
- **Elección del modelo**: al iniciar y en cada nueva conversación, el selector muestra «Selecciona el modelo» y no hay ningún modelo elegido; enviar sin elegir uno muestra un aviso. Reabrir una conversación guardada restablece el modelo con el que se empezó. El selector, también en el teléfono, solo muestra los modelos que pueden chatear: los de embedding, de decisión o de voz quedan en el gestor de modelos.
- **Capacidades del modelo**: junto al selector, unas insignias muestran si el modelo elegido acepta imágenes, razona o usa herramientas.
- **Gestión de modelos** (botón «Modelos» en la barra lateral, Ctrl+M): lista de los modelos instalados con tamaño/parámetros/cuantización, **descarga** de nuevos modelos con barra de progreso y cancelación, y **eliminación**. El modelo seleccionado para la conversación está marcado con «●». PC y teléfono comparten la misma operación: se hace una a la vez, se ve y se cancela desde ambos, un modelo no se elimina mientras el PC responde y no se usa mientras se elimina. Al cerrar la ventana la descarga continúa; al reabrirla se ve el progreso. Con Ollama 0.40.0, tras la conversión de los modelos al nuevo motor, la lista de Ollama reporta el mismo nombre dos veces más una entrada interna `llamacpp:<sha>` ([ollama/ollama#18830](https://github.com/ollama/ollama/issues/18830)): OllaDesk muestra cada modelo una sola vez y oculta la entrada interna (en disco no cambia nada; `ollama list` sigue mostrándolas).
- **Búsqueda web** (🌐 en el input, gris apagada y azul activa): antes de responder, la app busca en la web y adjunta los resultados al contexto. Bajo la respuesta el bloque plegable **«🌐 Fuentes»** lista los resultados usados, con la misma numeración [1], [2]… que ve el modelo (también en el teléfono y en las conversaciones guardadas anteriormente). **Proveedor a elegir** en la configuración:
  - *DuckDuckGo*: sin clave API (puede ser bloqueado temporalmente por su protección anti-bot: en ese caso la app lo indica claramente);
  - *Ollama Cloud*: endpoint oficial `ollama.com/api/web_search`, requiere la clave API de la cuenta ollama.com;
  - *SearXNG*: tu instancia personal (ej. `http://localhost:8888`), vía API JSON. La instancia debe tener la salida JSON habilitada. En `settings.yml` de SearXNG:
    ```yaml
    search:
      formats:
        - html
        - json
    ```
    Si la instancia responde sin resultados porque sus motores no respondieron (típico en conexiones frías), la app reintenta una vez y luego lista los motores en error: suele ayudar subir `outgoing.request_timeout` o cambiar motores en `settings.yml`. Si duckduckgo o brave son bloqueados (CAPTCHA, «too many requests»), desactívalos y activa bing o startpage:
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
  Un **proveedor de reserva** opcional (predeterminado: ninguno; nunca el mismo que el principal) se prueba cuando el principal falla o no encuentra nada, y una nota en la chat dice cuál respondió. El mensaje aparece en la chat de inmediato, mientras la búsqueda está en curso. Como consulta se usa solo la primera línea del mensaje (máximo 200 caracteres), no todo el texto. El número de resultados es configurable. Los resultados se inyectan en el prompt desde la GUI (verificado e2e); con las Herramientas (🔧) activadas y un modelo que las admita, en cambio, es el modelo quien busca cuando lo necesita (ver arriba).
- **Actualizaciones de Ollama**: al iniciar, como máximo una vez al día, la app comprueba la última release en GitHub; si es más reciente que el servidor en uso, el indicador de estado arriba a la derecha muestra «⬆ versión». Un clic en el indicador abre el menú con la **actualización en un clic** mediante el script oficial (ejecutado con `pkexec`, por tanto con la contraseña de administrador de KDE), los modelos y la dirección del servidor. La misma comprobación está en Ajustes → Actualizaciones, donde se desactiva el control al inicio. Solo con un servidor Ollama en este ordenador.
- **Varios servidores**: en Ajustes → General hay una lista de servidores con la API de Ollama, cada uno con nombre y dirección: por ejemplo Ollama para el uso normal y la pasarela de [Colibrì](https://github.com/JustVugg/colibri) (`coli gateway`) para los modelos pesados. Se cambia con un clic en el indicador de estado, arriba a la derecha, donde también se elige el modelo de los chats nuevos, uno por servidor. Una respuesta en curso termina en el servidor en el que empezó, y un chat que ha usado otro servidor lo dice y ofrece volver a él. Si otro servidor de este PC tiene un modelo en la GPU, OllaDesk avisa antes de enviar y deja elegir: enviar de todos modos o liberar la GPU. OllaDesk no inicia ni detiene los servidores.
- **Actualizaciones de OllaDesk**: al iniciar, como máximo una vez al día, la app comprueba en GitHub si ha salido una nueva versión y, en ese caso, muestra un aviso en la barra superior con las instrucciones adecuadas según cómo se haya instalado (.deb, .rpm, AUR, AppImage, pip o fuentes). Solo un aviso: sin descarga ni instalación automática. Se puede saltar una versión, verificar a mano o desactivar el control en Ajustes → Actualizaciones.
- **Ajustes** (páginas General, Apariencia, Búsqueda web, Correo, Calendario, Telegram, Parámetros de modelos, Actualizaciones, Ayuda y Acerca de, elegidas en el menú de la izquierda; F1 abre la Ayuda, con las funciones principales y los atajos; Acerca de tiene versiones, licencia, enlaces y «Copiar información del sistema» para los informes): lista de servidores, tema oscuro/claro/**sistema** (sigue a KDE Plasma, incluso en caliente cuando lo cambias), tamaño de fuente, streaming on/off, envío con Enter, hora en los mensajes, preguntas de ejemplo en la página de inicio (se pueden ocultar), icono en la bandeja, cantidad de contexto enviado al modelo, archivado automático de las chats inactivas, prompt de sistema predeterminado, resultados de búsqueda web.
- **Ajustes → «Parámetros de modelos»**: perfil de parámetros separado para cada modelo (temperatura, top_k, top_p, min_p, num_ctx, num_predict, penalización de repetición/presencia/frecuencia, seed, secuencias de stop, mirostat, num_gpu, num_thread…). Solo los parámetros marcados se envían a Ollama: los demás permanecen en los valores predeterminados del servidor. Cada perfil puede **guardarse** y **restablecerse a los valores predeterminados** con un clic. La ventana de contexto usada para avisar cuando una solicitud es demasiado larga es siempre un valor real: num_ctx de este perfil, el del Modelfile, o la ventana con la que el servidor cargó el modelo (por ejemplo `OLLAMA_CONTEXT_LENGTH`), que OllaDesk lee tras la primera respuesta y recuerda. El aviso dice de dónde viene el límite y cuenta también las definiciones de las herramientas; si la ventana no se conoce, no aparece. Cuando Ollama rechaza una solicitud que supera la ventana, el mensaje lo dice y aconseja subir num_ctx; una respuesta que termina sin texto recibe un aviso en lugar de una burbuja vacía.
- Estado de la conexión siempre visible (verde/rojo) con recontrol automático cada 30 s.

## Requisitos

- Python 3.10+ con PySide6 (la AppImage ya los incluye)
- Un servidor Ollama en ejecución (`ollama serve`) con al menos un modelo

## Instalación en Arch Linux (AUR)

El paquete [`olladesk`](https://aur.archlinux.org/packages/olladesk) está en AUR. Con un helper:

```bash
yay -S olladesk
```

o a mano:

```bash
git clone https://aur.archlinux.org/olladesk.git && cd olladesk
curl -LO https://github.com/gradia64/OllaDesk/releases/latest/download/olladesk-release-key.asc
gpg --import olladesk-release-key.asc   # huella: ver «Verificación de firmas»
makepkg -si
```

Desde la 0.2.5 el PKGBUILD clona de GitHub el tag de la versión y makepkg verifica su firma GPG (`?signed` y `validpgpkeys` en el PKGBUILD): si la clave de release no está en tu llavero, o es una copia anterior al 03/10/2026 sin las subclaves nuevas, la build se detiene. Impórtala (o reimpórtala) desde el archivo `olladesk-release-key.asc` adjunto a cada release (`gpg --import olladesk-release-key.asc`) tras haber comprobado su huella. El `prepare()` del PKGBUILD comprueba además que el tag esté firmado por la subclave de tags del maintainer y no por la de la CI, que solo firma los adjuntos de la release. El PKGBUILD se publica en AUR desde la máquina del maintainer: la clave de AUR no está en la CI. Cada release incluye también el paquete ya construido (`olladesk-<version>-1-any.pkg.tar.zst`, instalable con `sudo pacman -U`).

## AppImage (cualquier distribución)

Desde la 0.3.4 cada release incluye `OllaDesk-<version>-x86_64.AppImage`: un solo archivo con dentro Python, Qt y las dependencias opcionales (PDF, llavero, código QR), para descargar y ejecutar sin instalar nada.

```bash
chmod +x OllaDesk-*-x86_64.AppImage
./OllaDesk-*-x86_64.AppImage
```

Antes de ejecutarla verifica la firma, como para los demás archivos (sección «Verificación de firmas»):

```bash
gpg --verify OllaDesk-0.3.4-x86_64.AppImage.sig OllaDesk-0.3.4-x86_64.AppImage
```

**Requisitos.** Sistema de 64 bits x86_64 con glibc 2.34 o más reciente: Debian 12, Ubuntu 22.04, Fedora 35, openSUSE Tumbleweed o posteriores (es el mínimo de PySide6). Del sistema la AppImage usa solo las bibliotecas que todo escritorio ya tiene: OpenGL/EGL, xkbcommon, xkbcommon-x11, fontconfig, D-Bus, GLib, Kerberos (`libgssapi_krb5`) y X11 o Wayland. Para montarse necesita FUSE (`fusermount3`, paquete `fuse3`); donde falte, por ejemplo en un contenedor, se ejecuta con `./OllaDesk-*.AppImage --appimage-extract-and-run`. Ollama no está incluido: hay que instalarlo aparte.

**Menú e icono.** Ejecutada así, OllaDesk no aparece en el menú y en la barra de aplicaciones tiene un icono genérico. Para integrarla usa [Gear Lever](https://flathub.org/apps/it.mijorus.gearlever) o [AppImageLauncher](https://github.com/TheAssassin/AppImageLauncher): copian la AppImage a una carpeta fija e instalan entrada de menú e icono, que en Plasma aparece también en la barra. Para hacerlo a mano, desde la carpeta en la que guardas la AppImage:

```bash
./OllaDesk-*-x86_64.AppImage --appimage-extract 'usr/share/*'   # solo usr/share, unos 1 MB
sed "s|^Exec=.*|Exec=$PWD/$(ls OllaDesk-*-x86_64.AppImage)|" \
    squashfs-root/usr/share/applications/io.github.gradia64.OllaDesk.desktop \
    > ~/.local/share/applications/io.github.gradia64.OllaDesk.desktop
install -Dm644 squashfs-root/usr/share/icons/hicolor/scalable/apps/io.github.gradia64.OllaDesk.svg \
    ~/.local/share/icons/hicolor/scalable/apps/io.github.gradia64.OllaDesk.svg
rm -r squashfs-root
```

**Actualizaciones.** La AppImage no se actualiza sola: cuando sale una versión nueva, OllaDesk lo indica (Ajustes → Actualizaciones) y señala el archivo a descargar. Basta sustituir el viejo `.AppImage` por el nuevo (con Gear Lever o AppImageLauncher, abriendo el archivo nuevo). Con la integración a mano el nombre del archivo está escrito en el `.desktop`: tras la actualización repite los comandos de arriba.

**A saber.** Chat, configuración y dispositivos emparejados están en `~/.config/olladesk`, la misma carpeta del `.deb` y del paquete AUR: al pasar a la AppImage recuperas todo, pero no abras dos OllaDesk a la vez. La clave API pasa del llavero mediante Secret Service (KWallet en Plasma, GNOME Keyring en otros). Solo x86_64: sin builds para ARM.

## Flatpak (hasta la 0.5.2)

Las releases hasta la 0.5.2 incluían un bundle Flatpak
(`OllaDesk-<version>.flatpak`). Desde la 0.6 ya no se construye y OllaDesk no
irá a Flathub: usa la AppImage, el `.deb`, el `.rpm` o el paquete AUR.

Si habías instalado el bundle, conversaciones y ajustes están en
`~/.var/app/io.github.gradia64.OllaDesk/config/olladesk`. Para conservarlos,
instala primero otro paquete, ábrelo una vez y ciérralo, luego copia la carpeta
encima de la nueva (si `~/.config/olladesk` ya tiene conversaciones propias,
guárdala antes en otro sitio) y quita el Flatpak:

```bash
flatpak kill io.github.gradia64.OllaDesk 2>/dev/null
mkdir -p ~/.config
cp -a ~/.var/app/io.github.gradia64.OllaDesk/config/olladesk ~/.config/
flatpak uninstall --user io.github.gradia64.OllaDesk
```

Los teléfonos emparejados siguen a la carpeta, y la clave API ya está en el
llavero del sistema. Las imágenes pegadas en conversaciones antiguas se siguen
leyendo desde la carpeta del Flatpak: `flatpak uninstall` la deja en su sitio,
no la borres.

## Instalación en Fedora y openSUSE

Descarga `olladesk-<versión>-1.noarch.rpm` de la última
[release en GitHub](https://github.com/gradia64/OllaDesk/releases/latest)
e instálalo: las dependencias (Python 3.10+, PySide6 y el plugin SVG de Qt)
llegan de los repositorios de la distribución. Un solo paquete para Fedora,
openSUSE Tumbleweed y Leap 16; Leap 15.6 es demasiado antigua (Python 3.6).

```bash
sudo dnf install ./olladesk-*-1.noarch.rpm                           # Fedora
sudo zypper install --allow-unsigned-rpm ./olladesk-*-1.noarch.rpm    # openSUSE
```

El paquete no lleva la firma dentro, por eso zypper pide
`--allow-unsigned-rpm`: comprueba el archivo `.sig` como se explica más abajo
en la sección sobre Debian. Instala los mismos archivos que el `.deb`; para
desinstalarlo, `sudo dnf remove olladesk` o `sudo zypper remove olladesk`.

Para construir y probar el paquete (hacen falta git y docker):

```bash
scripts/build-rpm.sh        # produce dist/olladesk-<versión>-1.noarch.rpm
scripts/test-rpm.sh         # lo instala y lo arranca en Fedora y openSUSE
```

## Instalación en Debian

### Desde el paquete .deb (recomendada)

Descarga `olladesk_<version>_all.deb` de la última [release en GitHub](https://github.com/gradia64/OllaDesk/releases/latest) e instálalo: apt resuelve por sí solo las dependencias (Python 3.10+ y los módulos PySide6 de Qt core/gui/widgets/network):

```bash
sudo apt install ./olladesk_*_all.deb
```

El paquete instala el launcher `/usr/bin/olladesk`, la entrada «OllaDesk» en el menú de aplicaciones con su icono, la manpage y el changelog; la desinstalación es `sudo apt remove olladesk`.

### Verificación de firmas

Desde la 0.2.3 cada archivo de la release tiene una firma GPG desprendida (`.sig`) hecha con la clave de release del proyecto, publicada como `olladesk-release-key.asc` en la release y en `packaging/` en el repositorio. Desde la 0.2.5 firman dos subclaves de la misma clave, con roles separados: una los tags git (solo el maintainer), la otra los adjuntos (la CI). La huella que hay que comprobar sigue siendo la de la clave primaria:

```
gradia (OllaDesk release signing) <gradia@disroot.org>
ed25519  5B16 6C1B 4AD7 428C 74A0  7D5B A337 0987 A057 6694
```

Tras la importación comprueba que la huella mostrada por gpg coincida, luego:

```bash
gpg --import olladesk-release-key.asc
gpg --verify olladesk_0.3.4_all.deb.sig olladesk_0.3.4_all.deb
# o todo a la vez:
gpg --verify SHA256SUMS.sig SHA256SUMS && sha256sum -c --ignore-missing SHA256SUMS
```

Para construir el paquete desde las fuentes (hace falta `dpkg-deb`, presente en cualquier Debian):

```bash
scripts/build-deb.sh        # produce dist/olladesk_<version>_all.deb
```

### Desde las fuentes

Con los paquetes de Debian:

```bash
sudo apt install python3-pyside6 qt6-svg-plugins
```

o vía pip (entorno virtual):

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

luego ejecuta desde la carpeta del proyecto:

```bash
python3 main.py
# o
python3 -m olladesk
```

### Como paquete Python (pipx/pip)

```bash
pipx install .            # o: pip install --user .
olladesk                  # entry point creado por pyproject.toml
```

En el `.desktop` puedes usar entonces `Exec=olladesk` en lugar de la ruta absoluta.

### Integración con KDE Plasma (menú de aplicaciones)

```bash
cp io.github.gradia64.OllaDesk.desktop ~/.local/share/applications/
install -Dm644 olladesk/assets/olladesk.svg \
    ~/.local/share/icons/hicolor/scalable/apps/io.github.gradia64.OllaDesk.svg
update-desktop-database ~/.local/share/applications
```

El `.desktop` usa `Exec=olladesk` (el entry point instalado con `pipx`/`pip`) e `Icon=io.github.gradia64.OllaDesk` (el icono copiado arriba en el tema `hicolor`). Si ejecutas la app desde las fuentes sin instalarla, sustituye `Exec=` por `python3 /ruta/de/OllaDesk/main.py`.

Hasta la 0.3.3 los archivos se llamaban `olladesk.desktop` y `olladesk.svg`: si los habías copiado a mano, bórralos para no tener OllaDesk dos veces en el menú.

## Atajos

| Atajo | Acción |
|-------|--------|
| `Ctrl+N` | Nueva conversación |
| `Ctrl+B` | Mostrar/ocultar la barra lateral |
| `Ctrl+K` | Buscar en las conversaciones |
| `Ctrl+M` | Gestión de modelos (descarga/eliminación) |
| `Ctrl+T` | Tareas programadas |
| `Ctrl+D` | Companion web (teléfono y tablet) |
| `Ctrl+,` | Abrir la configuración |
| `F1` | Ayuda: funciones principales y atajos |
| `Enter` | Enviar el mensaje (activable) |
| `Ctrl+Enter` | Enviar el mensaje (siempre) |
| `Shift+Enter` | Salto de línea |

## Parámetros de los modelos

En la pestaña «Parámetros de modelos» cada fila tiene una casilla de personalización: **solo los parámetros marcados** se incluyen en la opción `options` de la petición a `/api/chat`; los demás permanecen en los valores por defecto de Ollama, así que «Restablecer valores predeterminados» equivale a no enviar más ninguna personalización.

Los perfiles se guardan por modelo en `~/.config/olladesk/model_params.json` y se aplican automáticamente al modelo seleccionado en la chat.

## Archivos de configuración

Todo se guarda en `$XDG_CONFIG_HOME/olladesk` (por defecto `~/.config/olladesk`). Si existe una configuración del antiguo nombre (`~/.config/ollama-gui`), se migra automáticamente al primer inicio:

| Ruta | Contenido |
|------|-----------|
| `settings.json` | Configuración de la GUI (la clave API y la contraseña del correo viajan en el llavero de KDE, si está disponible) |
| `model_params.json` | Perfiles de parámetros por modelo |
| `chats/index.json` | Índice de las conversaciones (solo metadatos) |
| `olladesk.lock` | Archivo vacío que impide que dos copias usen la misma carpeta; puede quedarse ahí |
| `projects.json` | Proyectos (id, nombre y ajustes); a qué proyecto pertenece un chat está en el archivo del chat |
| `schedules.json` | Tareas programadas, con el resultado de la última ejecución; las respuestas están en sus chats |
| `chats/<id>.json` | Una conversación por archivo: guardar un mensaje no reescribe el archivo |
| `attachments/` | Imágenes pegadas desde el portapapeles (carpeta privada, permisos 700) |

El antiguo `chats.json` monolítico se migra automáticamente al primer inicio (dejado como `chats.json.bak`). Los adjuntos se referencian por ruta y su texto se adjunta al contexto solo en el turno en que se envían.

## Pruebas

Smoke test offscreen (inicia la GUI, chatea de verdad con Ollama, guarda/restaura los parámetros y guarda capturas en `/tmp/olladesk_shots`):

```bash
python3 tests/gui_smoke.py      # funcionalidad base
python3 tests/gui_features.py   # adjuntos, búsqueda web, modelos, actualizaciones
python3 tests/gui_errors.py     # rutas de error (servidor offline)
python3 tests/unit_test.py      # unit test de las funciones puras (sin red)
python3 tests/repro_qthread_crash.py  # cierre de diálogos con worker bloqueados (sin red)
python3 tests/release_tools_test.py   # script de release: firma de los tags y de los adjuntos (sin red)
```

Los scripts `gui_*.py` son pruebas end-to-end (requieren Ollama y, para la búsqueda web, red). `pytest` recoge solo `tests/unit_test.py`; los demás scripts sin red (`release_tools_test.py`, `engine_test.py`, las pruebas de la companion y `sync_test.py`) tienen su propio runner y se ejecutan con `python3` (`tests/conftest.py`). La configuración de prueba vive en una carpeta temporal nueva en cada ejecución.

```bash
python3 tests/offline_app_update.py   # control de actualizaciones con GitHub falso (sin red)
python3 tests/engine_test.py          # motor de chat con Ollama falso (sin red)
python3 tests/task_runner_test.py     # tareas programadas con Ollama falso (sin red)
python3 tests/task_report_test.py     # informe de las tareas con Telegram falso (sin red)
python3 tests/companion_test.py       # companion web: servidor, emparejamiento, lectura (sin red)
python3 tests/companion_send_test.py  # companion web: envío y streaming SSE (sin red)
python3 tests/sync_test.py            # sincronización teléfono-PC en vivo (sin red)
python3 tests/companion_models_test.py  # companion web: descarga y elimina modelos (sin red)
```

La CI (`.github/workflows/release.yml`) ejecuta unit tests y pruebas offline en cada push y pull request; en los tags `v*` construye tarball, `.deb`, `.rpm`, AppImage y paquete Arch, los firma y publica la release GitHub (AUR lo publica el maintainer con `scripts/aur-release.sh`). La AppImage se prueba con `packaging/appimage/smoke-test.sh`, que ejecuta las pruebas offline con su Python. Detalles para quien publica: [packaging/README.md](packaging/README.md).

Para leer los PDF como adjuntos:

```bash
pip install pypdf    # o: sudo apt install python3-pypdf
```

## Estructura del proyecto

```
main.py                     punto de entrada
olladesk/
  app.py                    arranque de la aplicación
  config.py                 persistencia (settings, parámetros, chat) + migración
  theme.py                  temas oscuro/claro/sistema (Fusion + QSS)
  md.py                     Markdown → HTML (subset Qt rich text)
  i18n.py                   traducciones de la interfaz (catálogos en locale/*.po)
  icons.py                  iconos Lucide (SVG en assets/icons, licencia ISC)
  context.py                adjuntos: texto/PDF/imágenes como contexto
  office.py                 texto de .docx/.doc/.xlsx/.xls/.odt/.ods
  web_search.py             búsqueda web (DuckDuckGo/Ollama Cloud/SearXNG) + worker, herramientas web_search y fetch_page
  servers.py                servidores a los que conectarse: lista, elección, modelo predeterminado
  updater.py                actualizaciones de Ollama (release GitHub + pkexec)
  app_update.py             actualizaciones de OllaDesk (solo control y aviso)
  ollama_client.py          cliente API Ollama (stdlib) + worker QThread
  net.py                    peticiones HTTP con al menos TLS 1.2 (Ollama, búsquedas, actualizaciones)
  single_instance.py        una copia a la vez: un segundo arranque muestra la ventana abierta
  netinfo.py                direcciones de red local (para la companion web)
  engine.py                 motor de chat: conversaciones, generación, guardado
  tools.py                  herramientas para el modelo: registro, llamadas, ejecución
  file_tools.py             herramientas de lectura sobre las carpetas y archivos adjuntos al chat
  write_tools.py            herramientas de escritura: confirmación con diff, copias para deshacer
  command_tools.py          run_command: comandos de shell con confirmación, Stop y límite de tiempo
  mail.py                   correo IMAP: lectura (EXAMINE, BODY.PEEK) y borradores (APPEND), Gmail
  mail_jobs.py              trabajos sobre muchos correos: lista, grupos, recuentos y sumas
  mail_tools.py             herramientas search_mail, read_mail, read_mail_attachment, list_mail_folders, mark_mail_read y save_mail_draft
  calendar_dav.py           calendario CalDAV: lectura, creación y eliminación de eventos (solo biblioteca estándar)
  autostart.py              inicio con la sesión: archivo en ~/.config/autostart
  calendar_account.py       cuentas de calendario: plantillas, contraseña en el llavero, errores explicados
  calendar_tools.py         herramientas list_events, add_event y delete_event (cada adición y eliminación confirmada por el usuario)
  mail_account.py           cuenta desde la configuración, plantillas, errores explicados
  document.py               documentos (.pdf, .docx, .odt) desde Markdown para write_document
  export.py                 exportar un chat a .md, .pdf, .docx u .odt
  schedule.py               horarios de las tareas programadas: próxima ejecución, horarios perdidos, archivo
  task_checks.py            importes y fechas de las filas buscados en los textos leídos
  task_mails.py             correos que una tarea ya ha tratado
  desktop_notify.py         notificaciones del escritorio, con el clic
  task_report.py            informe de las tareas por Telegram
  task_runner.py            ejecuta las tareas programadas
  task_text.py              horarios, próxima ejecución y resultado en palabras
  task_writes.py            qué puede escribir una tarea y qué ha escrito
  telegram.py               envío a Telegram y datos que se tapan antes
  spreadsheet.py            hojas de cálculo (.xlsx, .ods) para write_spreadsheet, solo biblioteca estándar
  payments.py               pagos de PayPal asociados a su factura
  sheet_edit.py             filas añadidas y celdas corregidas en un .xlsx (edit_spreadsheet)
  workers.py                registro de los worker QThread activos y en parada
  companion.py              companion web: servidor HTTP en LAN y emparejamiento
  web/                      página móvil de la companion (HTML, CSS, JS, manifest e iconos)
  assets/icons/             iconos Lucide (SVG, licencia ISC)
  main_window.py            ventana principal, cliente del motor de chat
  widgets/
    about.py                página Info (versiones, licencia, copia de info del sistema)
    chat_area.py            área de mensajes + input (adjuntos, búsqueda web)
    mail_account_dialog.py  diálogo de una cuenta de correo (formulario, prueba)
    project_dialog.py       ventana de los ajustes de un proyecto (carpetas, modelo, instrucciones)
    access_fields.py        campos comunes de proyectos y tareas (carpetas, modelo, buzón)
    task_dialog.py          ventanas de las tareas programadas
    export_dialog.py        ventana para exportar una conversación
    calendar_settings.py    Ajustes → Calendario: lista de cuentas y prueba de conexión
    message.py              burbujas de los mensajes
    sidebar.py              lista de conversaciones
    model_params.py         definiciones y editor de parámetros
    steppers.py             campos numéricos con botones redondos −/+
    model_manager.py        diálogo de descarga/eliminación de modelos
    ollama_update.py        actualización de Ollama (configuración e indicador de estado)
    server_settings.py      Ajustes → General: lista de servidores y diálogo de uno
    telegram_settings.py    Ajustes → Telegram: bot y mensaje de prueba
    settings_dialog.py      ventana de configuración (2 pestañas + actualizaciones)
    companion_dialog.py     ventana de la companion: servicio, emparejamiento, dispositivos
tests/gui_smoke.py          prueba automática offscreen (base)
tests/gui_features.py       prueba automática offscreen (funciones extra)
tests/gui_errors.py         rutas de error (offline)
tests/unit_test.py          unit test de las funciones puras
tests/repro_qthread_crash.py regresión: diálogos destruidos con worker bloqueados
tests/offline_app_update.py control de actualizaciones de OllaDesk (GitHub falso)
tests/engine_test.py        motor de chat (Ollama falso)
tests/task_runner_test.py   tareas programadas (Ollama falso)
tests/task_report_test.py   informe de Telegram (Telegram falso)
tests/companion_test.py     companion web (servidor, emparejamiento, lectura)
tests/companion_send_test.py companion web (envío, streaming SSE, stop)
tests/sync_test.py          sincronización teléfono-PC en vivo
tests/companion_models_test.py companion web (descarga y elimina modelos)
tests/fake_ollama.py        falso servidor Ollama para las pruebas offline
tests/companion_client.py   cliente HTTP/SSE para las pruebas de la companion
tests/release_tools_test.py script de release (claves y repositorios temporales)
io.github.gradia64.OllaDesk.desktop  entrada para el menú de aplicaciones (ID de la app)
io.github.gradia64.OllaDesk.metainfo.xml  metadatos AppStream (centros de software)
packaging/                  archivos comunes .deb/Arch, spec rpm, modelo PKGBUILD, AppImage, clave de release
scripts/                    build (.deb, .rpm, AppImage, fuentes, Arch), firma, publicación AUR,
                            iconos web, capturas (docs/screenshots/, para AppStream),
                            i18n (actualización/comprobación de catálogos gettext)
```

## Licencia

Este proyecto se distribuye bajo licencia **GNU General Public License v3.0**: ver el archivo [LICENSE](LICENSE).
