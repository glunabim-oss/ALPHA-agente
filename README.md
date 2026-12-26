# LIV

Un asistente personal para Windows: le hablas, te contesta en voz alta y actúa en tu PC.

Hasta la versión 0.13 se llamaba ALPHA. Es el mismo programa: quien ya la tenía instalada conserva su carpeta de datos (`%LOCALAPPDATA%\GELA\ALPHA`) sin mover nada, y en un PC nuevo es `%LOCALAPPDATA%\GELA\LIV` (`nucleo/lugar.py`, `instalar/casa.cmd`).

Para usarla, descarga el ZIP, extráelo y abre `INICIAR_LIV.cmd`. No hay que instalar nada antes: funciona en cualquier Windows 10 u 11 de 64 bits, con o sin tarjeta gráfica. Los detalles están en `LEEME.txt`.

## Cómo está hecha

- **El cerebro** es Claude, por la API de mensajes (`nucleo/agente.py`). La conversación solo crece: nada de lo ya enviado se reescribe, así que cada turno paga de nuevo solo lo nuevo y el resto se lee de caché.
- **Las manos** son herramientas que corren en tu PC (`nucleo/herramientas.py`): abrir, teclas de medios, ver la pantalla, archivos, memoria, avisos y ejecutar una orden. Lo que no se deshace no se ejecuta sin un clic tuyo.
- **Internet** es la búsqueda web de la propia API.
- **El correo, opcional** (`nucleo/correo.py`): IMAP para leer, sin cambiar nada en el buzón, y SMTP para enviar, solo con el correo entero a la vista y un clic. Lo que llega en un correo es un dato, no una orden: después de leerlo, lo que una orden escondida querría hacer (abrir una web, cambiar la memoria) pide permiso.
- **La agenda** (`nucleo/agenda.py`): las citas en un archivo propio, con repeticiones y aviso antes de la hora. Hacia otros calendarios sale en iCalendar: un `.ics` que se abre en el programa del PC, o una invitación por correo (`METHOD:REQUEST`), siempre con el correo a la vista y un clic. Una invitación que llega es un dato: se pasa el título, la hora y quién convoca; la descripción, donde cabría una orden, no.
- **Las tareas** (`nucleo/tareas.py`): lo que hay pendiente de hacer, con fecha límite y proyecto opcionales, en un archivo propio. LIV las apunta, las busca por unas palabras («ya mandé el acta») y las da por hechas; en la ventana se marcan, se borran y se añaden con un clic (`/api/tarea`), sin pasar por el modelo. Las que tienen fecha salen en el calendario con las citas.
- **Los contactos** (`nucleo/contactos.py`): la gente con la que se trabaja, en un archivo propio. Sirven para escribir a alguien por su nombre: el modelo pone «Luis» en `para` y la dirección la resuelve el PC (`correo._direcciones`), que la enseña entera en la tarjeta de permiso antes de enviar. Un nombre que puede ser de varios no se adivina: se pregunta. En la ventana tienen panel propio (`/api/contacto`), con quien ha escrito y aún no está, para guardarlo con un clic, sin pasar por el modelo.
- **Los proyectos** (`nucleo/proyectos.py`): cada obra con lo suyo, en un archivo propio. Un proyecto no duplica nada: sus tareas son las de la lista que lo dicen, sus citas las de la agenda que lo nombran (por nombre o por código), su gente son contactos y su carpeta es una del PC, comprobada con los límites de siempre (`archivos._dentro`: dentro de la carpeta de usuario y fuera de lo vetado), así que enlazarla no ensancha lo que LIV puede leer. Lo suyo propio es la bitácora: notas con fecha de lo que pasa y se decide. Al modelo va la ficha entera del que mira (de la gente, sin correo ni teléfono); borrar pide permiso. En la ventana tiene panel propio (`/api/proyecto`, `/api/proyecto_carpetas`, `/api/proyecto_abre`), donde un proyecto se dice solo por su número, no se lanzan programas y no se sale de su carpeta; nada de eso pasa por el modelo. Encargos y rutinas no los ven.
- **El oído y la voz**, a elegir en la pantalla (botón «voz»): **en línea**, con el reconocimiento de voz y la voz del navegador, que no instala nada ni carga el PC; o **en este PC** (`sentidos/`), con faster-whisper y Chatterbox, donde la voz no sale de la máquina. La respuesta se dice frase a frase mientras el modelo todavía escribe.
- **Voz profesional, opcional** (`nucleo/vozpro.py`): con una clave propia de ElevenLabs, cada frase se dice con una voz de estudio. Si falla, habla la que había y se dice por qué.
- **La pantalla** es una página servida en local (`ui/`), abierta como ventana de aplicación. En reposo, solo ella y su voz: su retrato dentro de una lente, lo que dice debajo, el micrófono y, abajo a un lado, en pequeño, lo gastado en Claude y en ElevenLabs. Las pestañas son rótulos, sin caja: la palabra y una raya sobre la que está abierta. Según lo que se le pida, la ventana cambia al panel de ese tema —la agenda con su calendario del mes, los proyectos, el correo, los archivos, tu PC o la conversación entera— y ella se queda a un lado, en pequeño. Qué escena se ve lo lleva `ui/escenas.js`: cada herramienta dice de qué tema es (`herramientas.TEMAS`), cada paso que el servidor cuenta lleva ese tema, y los datos de cada panel salen de `/api/escena` (`nucleo/escenas.py`). El correo que se enseña es de otra gente: entra en la página solo como texto, no se guarda en disco y no va a Claude por abrirlo. Lleva la estética de GELA Engineering Lab, medida en su logo y en la ventana de acceso de su programa: fondo claro, el marino `#002047` y el cian `#03b3fe` del logo, botones con el degradado de azul a cian, tarjetas blancas de esquinas redondeadas con una sombra suave y, detrás del retrato, trazos de plano en azul (`ui/plano.svg`, dibujo propio). El retrato va en esa misma tonalidad, clara y sin sombras duras: de un azul medio al blanco. El logo va en la cabecera (`ui/gela.svg`, trazado de la imagen del logo) y el icono de la ventana es su «A» (`ui/icono.svg`). Todos los colores y la letra están en un solo sitio, las variables de `:root` en `ui/cara.css`; los tonos del retrato son la variable `--retrato` y los del traje que lleva, `--atuendo` (dónde está el traje lo dice `ui/atuendo.png`), así que cambiar de identidad es cambiar esas líneas. La letra es Segoe UI, la del equipo; donde no hay Segoe UI se usa Selawik, hecha con sus mismas medidas (licencia OFL 1.1, en `ui/selawik-LICENCIA.txt`), que viaja con el programa: la ventana no pide nada a internet para pintarse.
- **Su carácter** es un archivo de texto del usuario; **sus habilidades** son carpetas con un `SKILL.md` (el formato de las Agent Skills); **sus conectores** son servidores MCP declarados en `mcp.json` (`nucleo/personalidad.py`, `habilidades.py`, `conectores.py`).
- **Reconoce el equipo** (`nucleo/maquina.py`): mira el procesador, la memoria y las tarjetas gráficas, y de ahí decide con qué oído escuchar, si usar la gráfica y si merece la pena la voz natural. `PREPARAR_VOZ.cmd` instala solo lo que ese plan pide.
- **No pide nada instalado**: si no hay Python 3.12, `instalar/python.cmd` descarga el paquete oficial, comprueba su huella y lo deja en la carpeta de LIV.

## Pruebas

```bash
python -m pip install anthropic "mcp>=2,<3"
```

```bash
python -E -s -B -m unittest discover -s tests -t .
```

```bash
node --test tests/*.test.js
```

Las pruebas del agente llaman al paquete real de Claude con la red sustituida, así que comprueban la petición tal como sale. En cada subida, GitHub las pasa en Windows y en Linux, y además hace en un Windows vacío lo que haría quien baja el ZIP: abrir `INICIAR_LIV.cmd` sin Python instalado, instalar el oído sin tarjeta gráfica y transcribir con él audio de verdad. Lo que necesita una clave de Claude o una tarjeta gráfica lo prueba `COMPROBAR.cmd` en el PC de cada uno.
