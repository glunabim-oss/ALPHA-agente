# ALPHA

Un asistente personal para Windows: le hablas, te contesta en voz alta y actúa en tu PC.

Para usarla, descarga el ZIP y sigue `LEEME.txt`.

## Cómo está hecha

- **El cerebro** es Claude, por la API de mensajes (`nucleo/agente.py`). La conversación solo crece: nada de lo ya enviado se reescribe, así que cada turno paga de nuevo solo lo nuevo y el resto se lee de caché.
- **Las manos** son herramientas que corren en tu PC (`nucleo/herramientas.py`): abrir, teclas de medios, ver la pantalla, archivos, memoria, avisos y ejecutar una orden. Lo que no se deshace no se ejecuta sin un clic tuyo.
- **Internet** es la búsqueda web de la propia API.
- **El oído y la voz** corren en tu PC (`sentidos/`): faster-whisper y Chatterbox. La respuesta se dice frase a frase mientras el modelo todavía escribe.
- **La pantalla** es una página servida en local (`ui/`), abierta como ventana de aplicación.

## Pruebas

```bash
python -m pip install anthropic
```

```bash
python -E -s -B -m unittest discover -s tests -t .
```

```bash
node --test tests/*.test.js
```

Las pruebas del agente llaman al paquete real de Claude con la red sustituida, así que comprueban la petición tal como sale. Lo que solo se puede probar en un PC con Windows, una clave y una tarjeta gráfica lo prueba `COMPROBAR.cmd`.
